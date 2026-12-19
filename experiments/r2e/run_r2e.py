"""Run the tests of one R2E-Gym-Lite task inside its Docker image, with or without healing.

    uv run --with datasets python experiments/r2e/run_r2e.py --commit <hash> --settings gold,off,plain,live

  gold   the files of the real fix are copied over the repository first (all tests must pass,
         otherwise the setup is wrong)
  off    the repository as it is in the image (the base commit); the failing tests and the
         places where they crash are taken from this run
  plain  HealBench-style: the model's repair is applied, nothing is undone
  live   the protocol: the repair runs in a forked child and is committed only if the checks pass

The tests come from the dataset (`test_file_codes`) and are mounted into the container as
/testbed/r2e_tests; the image is pulled by docker when missing. Healing runs inside the
container (our package is mounted read-only). The model settings (TXH_*) are read from your
.env on the host and handed to the container by NAME, so the key is never printed or stored.
Repairs are only requested while a test method runs and only at the crash sites of the failing
`off` run (--heal-anywhere lifts that). Model answers are cached (results/llm_cache_r2e).
One result line per setting is appended to results/r2e/healed.jsonl.
Outcome: PASSED (all tests the dataset says pass at the fix do pass), FAILED (some do not),
ERROR (nothing ran), MODEL_ERROR (the model could not be reached), NOT_APPLICABLE (no crash
site in repository code), NOT_HEALABLE (the tests still fail and no heal point was ever reached
at a crash site: the method was not applied, so the task does not count against it).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))


SWE_ROWS = os.path.join(ROOT, "results", "healbench", "swe_rows.jsonl")


def load_swe_row(key):
    """A HealBench SWE-bench task (built by experiments/healbench/swe_rows.py), or None."""
    if os.path.exists(SWE_ROWS):
        for line in open(SWE_ROWS, encoding="utf-8"):
            if line.strip():
                d = json.loads(line)
                if d["commit_hash"].startswith(key):
                    return d
    return None


def load_row(commit, dataset="R2E-Gym/R2E-Gym-Lite", split="train"):
    row = load_swe_row(commit)
    if row is not None:
        return row
    from datasets import load_dataset
    for r in load_dataset(dataset, split=split):
        if r["commit_hash"].startswith(commit):
            return r
    raise SystemExit("commit not found in the dataset")


def _obj(v):
    """Some dataset fields are JSON text, some are already parsed."""
    return json.loads(v) if isinstance(v, (str, bytes)) else v


def is_test_path(p):
    """Test code and test support (the files that never get heal points): same rule as the loader."""
    from transactional_runtime_healing import repo_hook
    return repo_hook.excluded_parts([x for x in p.split("/") if x])


def complete_test_id(test_id):
    """False for ids the dataset cut off at a space (unbalanced '[') or stored with escaped
    non-ASCII text. Pytest cannot find such an id, and one unknown id aborts the whole run."""
    if test_id.count("[") != test_id.count("]"):
        return False
    return "\\x" not in test_id and "\\u" not in test_id


def write_swe_inputs(row, folder):
    """HealBench SWE-bench task: the test patch, the gold patch and the test ids, for mounting."""
    import shlex
    d = os.path.join(folder, "swe_in")
    os.makedirs(d, exist_ok=True)
    for name, text in (("test.patch", row["test_patch"]), ("gold.patch", row["patch"])):
        with open(os.path.join(d, name), "w") as f:
            f.write(text if text.endswith("\n") else text + "\n")
    ids = list(row["f2p"]) + [i for i in row["p2p"]
                              if i not in row["f2p"] and complete_test_id(i)]
    with open(os.path.join(d, "ids.sh"), "w") as f:
        f.write("IDS=(" + " ".join(shlex.quote(i) for i in ids) + ")\n")
    return d


def write_inputs(row, folder, setting):
    """Test files and (for gold) the fixed source files, as plain files for mounting."""
    if row.get("swe"):
        gdir = os.path.join(folder, "gold")
        os.makedirs(gdir, exist_ok=True)
        return write_swe_inputs(row, folder), gdir, []
    ex = _obj(row["execution_result_content"])
    tdir = os.path.join(folder, "r2e_tests")
    os.makedirs(tdir, exist_ok=True)
    for name, code in zip(ex["test_file_names"], ex["test_file_codes"]):
        with open(os.path.join(tdir, name), "w") as f:
            f.write(code)
    gdir = os.path.join(folder, "gold")
    os.makedirs(gdir, exist_ok=True)
    copied = []
    if setting == "gold":
        for fd in _obj(row["parsed_commit_content"])["file_diffs"]:
            path = _obj(fd["header"])["file"]["path"]
            if path.endswith(".py") and not is_test_path(path):
                dest = os.path.join(gdir, path)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "w") as f:
                    f.write(fd["new_file_content"])
                copied.append(path)
    return tdir, gdir, copied


_HEADER = r"^_{3,} (.+?) _{3,}$\n(.*?)(?=^_{3,} .+? _{3,}$|^={3,}|\Z)"   # a failure section


def test_style(row):
    """"runner": a custom unittest runner script ships with the tests (tornado);
    "pytest": the task is started with pytest -rA r2e_tests (all other repositories)."""
    names = _obj(row["execution_result_content"])["test_file_names"]
    return "runner" if any(n.endswith("_runner.py") for n in names) else "pytest"


def parse_report(text):
    """Test results: {'Class.test': (status, reason)} (names as in expected_output_json)."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)           # some repositories force coloured output
    out = {}
    for m in re.finditer(r"^(PASSED|FAILED|ERROR|SKIPPED) (\S+?::\S+?)(?: - (.*))?$", text, re.M):
        status, node, why = m.groups()                      # custom runner: test_1::Class::test
        if ".py::" not in node:
            out[".".join(node.split("::")[1:]) or node] = (status, (why or "")[:120])
    for m in re.finditer(r"^(PASSED|FAILED|ERROR|XFAIL|XPASS) (\S+\.py::.*?)(?: - (.*))?$", text, re.M):
        status, node, why = m.groups()                      # pytest -rA: r2e_tests/test_1.py::Class::test[p]
        name = ".".join(node.split("::")[1:])
        if name:
            out[name] = ("PASSED" if status == "XPASS" else status, (why or "")[:120])
    reasons = {}                                    # last traceback line of each failed test
    for m in re.finditer(_HEADER, text, re.M | re.S):
        lines = [l for l in m.group(2).strip().splitlines() if l.strip()]
        if lines:
            reasons[m.group(1)] = lines[-1][:120]
    return {k: (v[0], v[1] or reasons.get(k, "")) for k, v in out.items()}


def crash_sites(text, repo_root="/testbed", which="below-test"):
    """`file:line` of the repository frames in the traceback of every failure.

    below-test (default): only frames AFTER the test's own frame, i.e. the code the test called.
        Frames before it belong to the test machinery (runners, loop helpers that run the test
        coroutine); repairing there only hides the failure of the whole test.
    all:  every repository frame outside test files.
    last: only the innermost frame (where the exception was raised; wrong when the program
        catches it and hands it on through a future)."""
    sites = []
    for m in re.finditer(_HEADER, text, re.M | re.S):
        frames, seen_test = [], False
        for f in re.finditer(r'File "([^"]+)", line (\d+)', m.group(2)):
            path = f.group(1)
            if not path.startswith(repo_root + "/") or "/.venv/" in path:
                continue
            rel = path[len(repo_root) + 1:]
            if is_test_path(rel) or rel.startswith("r2e_tests/"):
                seen_test = True
                continue
            if which != "below-test" or seen_test:
                frames.append(f"{rel}:{f.group(2)}")
        for site in (frames[-1:] if which == "last" else frames):
            if site not in sites:
                sites.append(site)
    return sites


def dotenv_names():
    """TXH_* settings from the host's .env, handed to the container by NAME (value-less -e)."""
    from transactional_runtime_healing.llm import load_dotenv
    load_dotenv(ROOT)
    return sorted(k for k in os.environ if k.startswith("TXH_"))


# Evaluation settings. "live" is kept as it was (live mode, default options).
HEAL_SETTINGS = {
    "plain": dict(TXH_HEAL_MODE="plain"),                                  # HealBench-style, no fork
    "plain+guard": dict(TXH_HEAL_MODE="plain", TXH_HEAL_GUARD="taint"),    # value-matching baseline
    # plain with the residual-state meter (RQ2 of the proposal): same healing as plain, plus a fingerprint of
    # the program state before and after every attempt. Slow; its times are not overhead measurements.
    "plain+meter": dict(TXH_HEAL_MODE="plain", TXH_HEAL_METER="1"),
    "fork-only": dict(TXH_HEAL_MODE="live", TXH_HEAL_NO_GUARD="1", TXH_HEAL_NO_FS_ISOLATION="1"),
    # fork + file undo, no guard: only for the injected-failure experiment (it shows what file undo adds
    # when the guard cannot see the write); not one of the four evaluation settings
    "fork+undo": dict(TXH_HEAL_MODE="live", TXH_HEAL_NO_GUARD="1"),
    "full": dict(TXH_HEAL_MODE="live", TXH_HEAL_POST_COMMIT="block"),
    "live": dict(TXH_HEAL_MODE="live"),
}


def code_version(root=None):
    """Which code a run used: git HEAD and whether src/ has uncommitted changes (the containers mount
    src/ from the working tree, so a dirty tree means the commit does not describe the run).
    {"commit": None, "dirty_src": None} when git cannot tell."""
    root = root or ROOT
    try:
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20)
        st = subprocess.run(["git", "-C", root, "status", "--porcelain", "--", "src"], capture_output=True,
                            text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty_src": None}
    if head.returncode != 0 or st.returncode != 0:
        return {"commit": None, "dirty_src": None}
    return {"commit": head.stdout.strip()[:12], "dirty_src": bool(st.stdout.strip())}


def ledger_name(commit, run_id):
    return f"{commit[:12]}_r{run_id}.jsonl"


def archive_ledger(out, commit, run_id, dest):
    """Copy the repairs a plain run recorded to <dest>/<commit12>_r<run>.jsonl (kept with the results)."""
    src = os.path.join(out, "repairs.jsonl")
    if not os.path.isfile(src):
        if not os.path.isdir(out):
            return None                              # the plain run did not happen at all
        # the plain run happened but asked for no repair: the ledger exists and is empty
        os.makedirs(dest, exist_ok=True)
        target = os.path.join(dest, ledger_name(commit, run_id))
        open(target, "w").close()
        return target
    os.makedirs(dest, exist_ok=True)
    target = os.path.join(dest, ledger_name(commit, run_id))
    shutil.copyfile(src, target)
    return target


def run_container(row, setting, a, sites):
    commit = row["commit_hash"]
    run_tag = "" if str(a.run_id) in ("1", "") else f"_r{a.run_id}"
    folder = os.path.join(a.workdir, f"{commit[:12]}_{setting}{run_tag}")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "out")
    os.makedirs(out, exist_ok=True)
    for n in ("heal.jsonl", "events.jsonl", "stats.json", "budget", "repairs.jsonl"):
        if os.path.exists(os.path.join(out, n)):
            os.remove(os.path.join(out, n))
    tdir, gdir, copied = write_inputs(row, folder, setting)
    hook_cache = os.path.join(a.workdir, f"hookcache_{row['repo_name']}")
    llm_cache = os.path.abspath(a.cache_dir)
    for d in (hook_cache, llm_cache):
        os.makedirs(d, exist_ok=True)
    healing = setting in HEAL_SETTINGS
    if healing:
        # Python before 3.9 cannot instrument a file itself: the repository is rewritten here on the
        # host (pre_instrument.py) and the container only loads the result. Nothing happens for 3.9+.
        sys.path.insert(0, os.path.join(ROOT, "experiments", "healbench"))
        import preinstrument_image
        pre = preinstrument_image.ensure(row["docker_image"], hook_cache,
                                         interpreter=row.get("python_bin", "/testbed/.venv/bin/python"),
                                         root=row.get("workdir", "/testbed"))
        with open(os.path.join(out, "pre.json"), "w") as f:
            json.dump(pre, f)
    # newer pillow tests do `from .helper import ...`: they need a package that also holds the
    # repository's Tests/helper.py (and __init__.py, conftest.py). The tests folder is read-only,
    # so the package is built inside the container from those support files and the task's tests.
    pillow_pkg = row["repo_name"] == "pillow" and test_style(row) == "pytest"
    # a named container can be removed when the run times out or is interrupted: killing the
    # `docker run` command alone leaves the container running
    # Docker allows only [A-Za-z0-9_.-] in a container name ("plain+guard" is not valid)
    cname = re.sub(r"[^A-Za-z0-9_.-]", "-", f"txh-{commit[:12]}-{setting}{run_tag}-{os.getpid()}")
    swe = bool(row.get("swe"))
    wd = row.get("workdir", "/testbed")
    cmd = ["docker", "run", "--rm", "--name", cname, "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1",
           "-e", "PYTHONHASHSEED=0",                  # the same prompts and test behaviour in every process
           "-e", f"PYTHONPATH=/txh:{wd}" + (":/testbed/Tests" if row["repo_name"] == "pillow" else "")
                 + getattr(a, "extra_pythonpath", ""),
           "-v", f"{tdir}:{'/swe_in' if swe else '/r2e_in' if pillow_pkg else '/testbed/r2e_tests'}:ro",
           "-v", f"{gdir}:/gold:ro", "-v", f"{os.path.join(ROOT, 'src')}:/txh:ro",
           "-v", f"{out}:/out", "-v", f"{hook_cache}:/hookcache", "-v", f"{llm_cache}:/llmcache",
           "-w", wd]
    for m in getattr(a, "extra_mounts", ()):           # injected-failure runner: probe plugin, scenario folder
        cmd += ["-v", m]
    for k, v in getattr(a, "extra_env", {}).items():
        cmd += ["-e", f"{k}={v}"]
    if swe:
        cmd += ["--entrypoint", "bash"]               # the SWE-Bench Pro images start /usr/bin/bash themselves
    ledger_dir = getattr(a, "ledger_dir", None)       # every healing setting, plain too, replays this ledger
    replay = healing and (ledger_dir is not None or
                          (getattr(a, "repair_replay", False) and setting != "plain"))
    record = healing and ledger_dir is None and getattr(a, "repair_replay", False) and setting == "plain"
    ledger_file = "repairs.jsonl"
    if replay:
        if ledger_dir is not None:
            ledger_file = ledger_name(commit, a.run_id)
            ledger = os.path.join(os.path.abspath(ledger_dir), ledger_file)
        else:
            ledger = os.path.join(a.workdir, f"{commit[:12]}_plain{run_tag}", "out", "repairs.jsonl")
        if not os.path.isfile(ledger) and ledger_dir is None and os.path.isdir(os.path.dirname(ledger)):
            open(ledger, "w").close()                 # plain ran and asked for no repair: empty ledger, not an error
        if not os.path.isfile(ledger):
            text = f"TXH_NO_LEDGER: no recorded repairs at {ledger}"
            with open(os.path.join(folder, "pytest.txt"), "w") as f:
                f.write(text)
            return text, -1, copied, out, 0.0
        cmd += ["-v", f"{os.path.dirname(ledger)}:/ledger:ro"]
    if healing:
        if not replay:                                # a replay never calls the model: no key goes in
            for name in dotenv_names():               # by name: the value never appears here
                cmd += ["-e", name]
        env = dict(TXH_HEAL_ROOT=wd, TXH_HEAL_LOG="/out/heal.jsonl",
                   TXH_HEAL_CACHE="/hookcache", TXH_LLM_EVENTS="/out/events.jsonl",
                   TXH_HEAL_STATS="/out/stats.json", TXH_CACHE_DIR="/llmcache",
                   TXH_MAX_CALLS=str(a.max_calls), TXH_BUDGET_FILE="/out/budget",
                   TXH_RUN_ID=a.run_id)
        env.update(HEAL_SETTINGS[setting])
        if record:
            env.update(TXH_REPAIR_MODE="record", TXH_REPAIR_LEDGER="/out/repairs.jsonl")
        if replay:
            env.update(TXH_REPAIR_MODE="replay", TXH_REPAIR_LEDGER=f"/ledger/{ledger_file}")
        if getattr(a, "temperature", None) is not None:
            env["TXH_TEMPERATURE"] = str(a.temperature)
        if sites:
            env["TXH_HEAL_ONLY"] = ";".join(sites)
        if setting in ("live", "full") and a.no_guard:
            env["TXH_HEAL_NO_GUARD"] = "1"
        if setting in ("live", "full", "fork-only") and a.pool_threads:
            env["TXH_HEAL_POOL_THREADS"] = "1"
        for k, v in env.items():
            cmd += ["-e", f"{k}={v}"]
        heal_args = True
    else:
        heal_args = False
    if swe:
        py = row["python_bin"]
        extra = "-p transactional_runtime_healing.pytest_plugin -s " if heal_args else ""
        # the images' pytest-rerunfailures starts a helper thread (run_server); runs are single
        # attempts, so the plugin is not needed and its thread would stop the forking settings
        extra += "-p no:rerunfailures "
        if str(row.get("docker_image", "")).startswith("jefzda/"):
            # some Pro images (qutebrowser) list pytest-rerunfailures under required_plugins
            extra += "-o required_plugins= "
        if os.environ.get("TXH_PYTEST_ARGS"):          # debugging only, e.g. --full-trace
            extra += os.environ["TXH_PYTEST_ARGS"] + " "
        if heal_args and row.get("repo_name") == "astropy":
            # astropy's pytest-remotedata plugin raises on any connection made during a test;
            # the model call is made inside the test process, so it has to be allowed
            extra += "--remote-data=any "
        if row.get("repo_name") == "pytest":
            # the repository under test is pytest itself: its own setup turns this warning
            # (an option unknown to the installed pytest) into an error before any test runs
            extra += "-W ignore::pytest.PytestConfigWarning "
        activate = ("source /opt/miniconda3/bin/activate && conda activate testbed; "
                    if py.startswith("/opt/miniconda3") else "")
        apply = ("git config --global --add safe.directory '*' 2>/dev/null; "
                 "if git apply --check /swe_in/test.patch 2>/dev/null; then git apply /swe_in/test.patch; "
                 "elif git apply --reverse --check /swe_in/test.patch 2>/dev/null; then echo test patch already applied; "
                 "else echo TXH_TESTPATCH_FAILED; exit 3; fi; "
                 + ("git apply /swe_in/gold.patch || { echo TXH_GOLDPATCH_FAILED; exit 4; }; "
                    if setting == "gold" else ""))
        # some images (SWE-Bench Pro) set PYTEST_ADDOPTS with --reruns=3: every failing test would run
        # up to four times, which hides the healing attempts of the first run; remove only that option
        xvfb = ""
        if row.get("repo_name") == "qutebrowser":
            # pytest-xvfb starts the display as a child of the pytest process; a forked trial child cannot
            # wait for it and blocks forever when its test session ends (Xvfb.stop). The display is started
            # here instead, in all settings, and the plugin is switched off.
            extra += "-p no:xvfb "
            xvfb = "(Xvfb :99 -screen 0 800x600x16 -nolisten tcp >/dev/null 2>&1 &); export DISPLAY=:99; sleep 1; "
        script = (f"cd {wd} && {activate}{apply}. /swe_in/ids.sh; {xvfb}"
                  f"export PYTEST_ADDOPTS=\"${{PYTEST_ADDOPTS//--reruns=3/}}\"; "
                  f"PYTHONWARNINGS='ignore::UserWarning,ignore::SyntaxWarning' {py} -W ignore -m pytest -rA "
                  f"--tb=native --color=no -p no:cacheprovider -o addopts= {extra}\"${{IDS[@]}}\"; "
                  f"rc=$?; chown -R {os.getuid()}:{os.getgid()} /out /hookcache /llmcache 2>/dev/null; exit $rc")
        cmd += [row["docker_image"], "-lc", script]
        text, code, secs = _run_cmd(cmd, cname, folder, a)
        return text, code, copied, out, secs
    if test_style(row) == "runner":
        runner = next(n for n in _obj(row["execution_result_content"])["test_file_names"]
                      if n.endswith("_runner.py"))
        # tornado's runner must start inside r2e_tests; the others start in /testbed
        cwd, path = ("/testbed/r2e_tests", runner) if row["repo_name"] == "tornado" else \
                    ("/testbed", f"r2e_tests/{runner}")
        py = (f"-m transactional_runtime_healing.unittest_heal {path}" if heal_args else path)
        run = f"cd {cwd} && /testbed/.venv/bin/python -W ignore {py}"
    else:
        extra = "-p transactional_runtime_healing.pytest_plugin -s " if heal_args else ""
        extra += getattr(a, "extra_pytest", "")
        run = ("cd /testbed && PYTHONWARNINGS='ignore::UserWarning,ignore::SyntaxWarning' "
               f"/testbed/.venv/bin/python -W ignore -m pytest -rA --tb=native --color=no "
               f"-p no:cacheprovider $NOCOV {extra}r2e_tests")
    # the files written into the mounted folders are handed back to the host user
    # pytest-cov (aiohttp, ...) breaks in forked children (coverage's atexit assertion), so it is
    # switched off for every setting; the option exists only when the plugin is installed
    build = ("mkdir -p /testbed/r2e_tests; "
             "for f in __init__.py helper.py conftest.py; do "
             "cp /testbed/Tests/$f /testbed/r2e_tests/ 2>/dev/null; done; "
             "touch /testbed/r2e_tests/__init__.py; "
             "cp -r /r2e_in/. /testbed/r2e_tests/; ") if pillow_pkg else ""
    script = (f"cp -r /gold/. /testbed/ 2>/dev/null; {build}{getattr(a, 'pre_script', '')}"
              f"NOCOV=$(/testbed/.venv/bin/python -c 'import pytest_cov' 2>/dev/null && echo --no-cov); "
              f"{run}; "
              f"rc=$?; chown -R {os.getuid()}:{os.getgid()} /out /hookcache /llmcache 2>/dev/null; "
              f"exit $rc")
    cmd += [row["docker_image"], "bash", "-lc", script]
    text, code, secs = _run_cmd(cmd, cname, folder, a)
    return text, code, copied, out, secs


def _run_cmd(cmd, cname, folder, a):
    """Run the container command and keep its output in <folder>/pytest.txt: (text, exit code, seconds)."""
    t0 = time.monotonic()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout)
        text, code = p.stdout + "\n" + p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        # keep what the run printed until it was stopped (e.g. a faulthandler dump of where it hangs)
        part = "".join(x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")
                       for x in (e.stdout, e.stderr))
        text, code = "timeout\n" + part, -1
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True)
    except BaseException:                       # Ctrl-C, kill: do not leave the container behind
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True)
        raise
    with open(os.path.join(folder, "pytest.txt"), "w") as f:
        f.write(text)
    return text, code, round(time.monotonic() - t0, 1)


def judge_swe(row, text):
    """HealBench SWE-bench task: the failing test(s) (fail_to_pass) must pass. Regressions among the
    pass_to_pass tests that were run are only counted (P2P_OK / P2P_FAILED), not part of the verdict."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    got = {}
    for m in re.finditer(r"^(PASSED|FAILED|ERROR|XFAIL|XPASS) (\S.*?)(?: - (.*))?$", text, re.M):
        status, node, why = m.groups()
        if ".py::" in node or "::" in node:
            got[node.strip()] = ("PASSED" if status == "XPASS" else status, (why or "")[:120])
    counts = {}
    for st, _ in got.values():
        counts[st] = counts.get(st, 0) + 1
    bad = {k: got.get(k, ("MISSING", "")) for k in row["f2p"] if got.get(k, ("",))[0] != "PASSED"}
    p2p = [k for k in row["p2p"] if k in got]
    counts["P2P_FAILED"] = sum(got[k][0] != "PASSED" for k in p2p)
    counts["P2P_OK"] = len(p2p) - counts["P2P_FAILED"]
    outcome = "ERROR" if not got else ("FAILED" if bad else "PASSED")
    return outcome, counts, bad


def judge(row, text, code):
    if row.get("swe"):
        return judge_swe(row, text)
    got = parse_report(text)
    # some tasks (pillow) were recorded with coloured output: their expected names carry the codes
    expected = {re.sub(r"\x1b\[[0-9;]*m", "", k): v
                for k, v in _obj(row["expected_output_json"]).items()}
    counts = {}
    for st, _ in got.values():
        counts[st] = counts.get(st, 0) + 1
    bad = {k: got.get(k, ("MISSING", "")) for k, v in expected.items()
           if v == "PASSED" and got.get(k, ("",))[0] != "PASSED"}
    if not got:
        outcome = "ERROR"
    else:
        outcome = "FAILED" if bad else "PASSED"
    return outcome, counts, bad


def records_at_sites(out, sites):
    """Heal records (any status) whose statement covers a crash site: {status: count}."""
    hp = os.path.join(out, "heal.jsonl")
    found = {}
    if not (sites and os.path.exists(hp)):
        return found
    wanted = []
    for site in sites:
        f, _, n = site.rpartition(":")
        wanted.append((f, int(n)))
    for line in open(hp):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        last = d["line"] + d["statement"].count("\n")
        if any(d["file"].endswith(f) and d["line"] <= n <= last for f, n in wanted):
            found[d["status"]] = found.get(d["status"], 0) + 1
    return found


def summarize_healing(out):
    res = {}
    hp = os.path.join(out, "heal.jsonl")
    if os.path.exists(hp):
        heals = {}
        for line in open(hp):
            try:
                st = json.loads(line)["status"]
            except ValueError:
                continue
            if st not in ("SKIPPED", "NO_PROPOSAL"):
                heals[st] = heals.get(st, 0) + 1
        res["heals"] = heals
    pp = os.path.join(out, "pre.json")
    if os.path.exists(pp):
        pre = json.load(open(pp))
        if pre.get("needed"):                       # Python before 3.9: files were rewritten ahead of time
            res["pre"] = {k: pre.get(k) for k in ("python", "files", "failed", "seconds", "warm")}
    ep = os.path.join(out, "events.jsonl")
    if os.path.exists(ep):
        ev = [json.loads(x) for x in open(ep) if x.strip()]
        res["model"] = dict(requests=len(ev), failed=sum(e.get("outcome") in ("error", "unavailable")
                                                          for e in ev),
                            from_cache=sum(e.get("source") == "cache" for e in ev),
                            from_model=sum(e.get("source") == "model" for e in ev))
    sp = os.path.join(out, "stats.json")
    if os.path.exists(sp):
        try:
            st = json.load(open(sp))
        except ValueError:
            st = {}
        if st.get("ledger_mode"):                    # repairs recorded (plain) or replayed (the others)
            res["ledger"] = {k: st.get(k, 0) for k in ("ledger_mode", "ledger_requests", "replay_hits",
                                                       "replay_misses")}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--commit", required=True)
    ap.add_argument("--settings", default="gold,off")
    ap.add_argument("--workdir", default=os.path.expanduser("~/r2e_work"))
    ap.add_argument("--cache-dir", default=os.path.join(ROOT, "results", "llm_cache_r2e"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "r2e", "healed.jsonl"))
    ap.add_argument("--max-calls", type=int, default=40)
    ap.add_argument("--run-id", default="1")
    ap.add_argument("--heal-anywhere", action="store_true")
    ap.add_argument("--sites", choices=("below-test", "all", "last"), default="below-test",
                    help="where repairs are allowed: frames the test called (default), every "
                         "repository frame, or only where the exception was raised")
    ap.add_argument("--pool-threads", action="store_true",
                    help="live: fork although idle thread-pool workers exist (experimental)")
    ap.add_argument("--no-guard", action="store_true")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args(argv)
    a.workdir = os.path.abspath(os.path.expanduser(a.workdir))
    row = load_row(a.commit)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    settings = [s.strip() for s in a.settings.split(",") if s.strip()]
    sites = None
    if any(s in HEAL_SETTINGS for s in settings) and not a.heal_anywhere:
        text, code, _, _, _ = run_container(row, "off", a, None)
        sites = crash_sites(text, repo_root=row.get("workdir", "/testbed"), which=a.sites)
        print("crash sites of the failing run:", sites or "none in repository code")
    for setting in settings:
        res = dict(commit=a.commit, repo=row["repo_name"], setting=setting,
                   time=time.strftime("%Y-%m-%d %H:%M:%S"), sites=sites)
        if setting in HEAL_SETTINGS and not a.heal_anywhere and not sites:
            res.update(outcome="NOT_APPLICABLE", detail="no crash in repository code")
        else:
            text, code, copied, out, secs = run_container(row, setting, a, sites)
            outcome, counts, bad = judge(row, text, code)
            res.update(outcome=outcome, counts=counts, seconds=secs, gold_files=copied,
                       not_passing={k: v[1] for k, v in list(bad.items())[:10]},
                       **summarize_healing(out))
            if setting in HEAL_SETTINGS and sites:
                res["at_sites"] = records_at_sites(out, sites)
                if outcome != "PASSED" and not res["at_sites"]:
                    res["outcome"] = "NOT_HEALABLE"
                    res["detail"] = ("no heal point was reached at any crash site (an explicit "
                                     "raise, or the program handles the exception itself)")
            if res.get("model", {}).get("failed"):
                res["detail"] = f"outcome was {outcome}, but the model could not be reached"
                res["outcome"] = "MODEL_ERROR"
            if outcome == "ERROR":
                res["detail"] = text.strip()[-300:].replace("\n", " | ")
        with open(a.out, "a") as f:
            f.write(json.dumps(res) + "\n")
        print(f"{setting:6s} {res['outcome']:14s} {res.get('counts')} heals={res.get('heals')} "
              f"model={res.get('model')} not_passing={res.get('not_passing')}")
    print("results:", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())