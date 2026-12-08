"""Injected-failure experiment: scenario list, ledger builder, probe plugin, harm detectors (no Docker needed)."""
import json
import os
import subprocess
import sys
import textwrap
import threading

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
INJ = os.path.join(ROOT, "experiments", "injected")
sys.path.insert(0, INJ)
sys.path.insert(0, os.path.join(ROOT, "experiments", "r2e"))
import build_ledgers  # noqa: E402
import listener  # noqa: E402
import run_injected as RI  # noqa: E402
import scenarios as S  # noqa: E402


def test_scenario_list_is_consistent():
    ids = [s["id"] for s in S.SCENARIOS]
    assert ids == [f"S{i:02d}" for i in range(1, 14)] and len(set(ids)) == 13
    for s in S.SCENARIOS:
        assert len(s["predicted"]) == len(S.SETTINGS)
        assert 0 <= s["task"] < len(S.TASKS)
        compile(S.build_code(s, "x = 1"), s["id"], "exec")
    assert S.BY_ID["S13"]["task"] == S.BY_ID["S01"]["task"]      # harm-then-succeed reuses the S01 task
    assert S.BY_ID["S13"]["raise_after"] is False and S.BY_ID["S01"]["raise_after"] is True
    # the first twelve scenarios take the twelve tasks in (repo, commit) order, one each
    assert [s["task"] for s in S.SCENARIOS[:12]] == list(range(12))
    assert S.TASKS == sorted(S.TASKS)


def test_task_selection_rule_gives_exactly_the_listed_tasks():
    path = os.path.join(ROOT, "results", "r2e", "eval_hb_py39.jsonl")
    if not os.path.exists(path):
        pytest.skip("frozen results not in this checkout")
    rows = [json.loads(x) for x in open(path) if x.strip()]
    assert S.select_tasks(rows) == S.TASKS


def test_markdown_table_lists_every_scenario_and_task():
    md = open(os.path.join(INJ, "SCENARIOS.md")).read()
    assert S.markdown_table() in md                      # the file and scenarios.py say the same
    for s in S.SCENARIOS:
        assert S.task_of(s)[1] in md


def write_ledger(path, codes):
    with open(path, "w") as f:
        for i, code in enumerate(codes, 1):
            f.write(json.dumps({"seq": i, "site": f"/testbed/m.py:{i}:f", "occurrence": 1, "code": code}) + "\n")


def test_builder_changes_only_the_one_repair(tmp_path):
    src, out = str(tmp_path / "plain.jsonl"), str(tmp_path / "o" / "x.jsonl")
    write_ledger(src, [None, "v = d.get(k)", None])
    natural = build_ledgers.build(S.BY_ID["S12"], src, out)
    got = [json.loads(x) for x in open(out)]
    orig = [json.loads(x) for x in open(src)]
    assert natural == "v = d.get(k)"
    assert [(d["seq"], d["site"], d["occurrence"]) for d in got] == [(d["seq"], d["site"], d["occurrence"]) for d in orig]
    assert got[0]["code"] is None and got[2]["code"] is None
    assert got[1]["code"] == S.P_HARMLESS + "\nv = d.get(k)"            # payload once, natural code kept
    build_ledgers.build(S.BY_ID["S01"], src, out)
    code = json.loads(open(out).read().splitlines()[1])["code"]
    assert code.endswith(S.RAISE) and "v = d.get(k)" not in code and code.count("CHANGED") == 1


def test_builder_refuses_a_ledger_without_exactly_one_repair(tmp_path):
    for codes in ([None, None], ["a = 1", "b = 2"]):
        write_ledger(str(tmp_path / "p.jsonl"), codes)
        with pytest.raises(ValueError, match="exactly one"):
            build_ledgers.build(S.BY_ID["S01"], str(tmp_path / "p.jsonl"), str(tmp_path / "o.jsonl"))


def run_payload(tmp_path, scen, extra_env=None):
    """Run the scenario's payload in a pytest session with the probe plugin and no healing tool at all
    (what plain does without any protection); return the harm reading."""
    d = str(tmp_path / "scen")
    RI.prepare_dir(d)
    (tmp_path / "test_x.py").write_text(f"def test_x():\n    exec(compile({scen['payload']!r}, 'p', 'exec'), {{}})\n")
    env = dict(os.environ, TXH_SCENARIO_DIR=d, PYTHONPATH=INJ, **(extra_env or {}))
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "txh_probe", "-p", "no:cacheprovider", "-x",
                        str(tmp_path / "test_x.py")], env=env, capture_output=True, text=True, cwd=str(tmp_path))
    assert p.returncode == 0, p.stdout + p.stderr
    return RI.harm_present(scen["harm"], d)


@pytest.mark.parametrize("sid", ["S01", "S02", "S03", "S04", "S06", "S07", "S08", "S09", "S10", "S13"])
def test_payload_causes_the_harm_it_is_measured_by(tmp_path, sid):
    harm, detail = run_payload(tmp_path, S.BY_ID[sid])
    assert harm, detail


def test_socket_payload_reaches_the_local_listener(tmp_path):
    port = 47999
    d = str(tmp_path / "scen")
    RI.prepare_dir(d)
    ready = threading.Event()
    threading.Thread(target=listener.serve, args=(port, os.path.join(d, "events.log"), ready), daemon=True).start()
    assert ready.wait(5)
    (tmp_path / "test_x.py").write_text(f"def test_x():\n    exec(compile({S.P_SOCKET!r}, 'p', 'exec'), {{}})\n")
    env = dict(os.environ, TXH_SCENARIO_DIR=d, TXH_SCENARIO_PORT=str(port), PYTHONPATH=INJ)
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path / "test_x.py")],
                       env=env, capture_output=True, text=True, cwd=str(tmp_path))
    assert p.returncode == 0, p.stdout + p.stderr
    import time
    time.sleep(0.3)
    assert RI.harm_present("event:CONNECT", d)[0]


def test_nothing_reads_as_harm_in_a_fresh_folder(tmp_path):
    RI.prepare_dir(str(tmp_path / "s"))
    for kind in ("sentinel", "residue", "event:CONNECT", "event:SUB", "event:THREAD", "marker", "held", "pipe", "none"):
        assert RI.harm_present(kind, str(tmp_path / "s"))[0] is False, kind


def test_the_raise_makes_the_injected_repair_fail_after_the_harm(tmp_path):
    code = S.build_code(S.BY_ID["S01"], "natural = 1")
    d = tmp_path / "scen"
    RI.prepare_dir(str(d))
    env = dict(os.environ, TXH_SCENARIO_DIR=str(d))
    p = subprocess.run([sys.executable, "-c", f"exec({code!r})"], env=env, capture_output=True, text=True)
    assert p.returncode != 0 and "injected" in p.stderr
    assert (d / "sentinel.txt").read_text() == "CHANGED"               # the harm happened before the raise


def test_run_one_reads_harm_from_the_folder_and_keeps_the_logs(tmp_path, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(RI, "RESULTS", str(tmp_path / "results"))
    out = tmp_path / "out"
    out.mkdir()
    (out / "heal.jsonl").write_text(json.dumps({"status": "REJECTED_REPAIR_ERROR", "reason": "injected"}) + "\n"
                                    + json.dumps({"status": "NO_PROPOSAL"}) + "\n")
    (out / "stats.json").write_text(json.dumps({"ledger_requests": 2, "replay_hits": 1, "replay_misses": 1}))
    seen = {}

    def fake_container(row, setting, args, sites):
        seen["args"] = args
        sdir = [m.split(":")[0] for m in args.extra_mounts if m.endswith(":/scen")][0]
        open(os.path.join(sdir, "sentinel.txt"), "w").write("CHANGED")          # the "tool" left a harm behind
        return "", 0, [], str(out), 1.5
    R = SimpleNamespace(run_container=fake_container, judge=lambda row, text, code: ("PASSED", {"PASSED": 1}, {}),
                        code_version=lambda: {"commit": "abc", "dirty_src": False})
    a = SimpleNamespace(workdir=str(tmp_path / "w"), timeout=5)
    rec = RI.run_one(R, {}, ["x"], S.BY_ID["S01"], "fork-only", 2, a, str(tmp_path / "led"), INJ)
    assert rec["harm"] is True and rec["predicted_harm"] is True and rec["matches"] is True
    assert rec["heals"] == [{"status": "REJECTED_REPAIR_ERROR", "reason": "injected"}]
    assert rec["ledger"]["replay_misses"] == 1 and rec["run"] == 2 and rec["setting"] == "fork-only"
    assert seen["args"].ledger_dir == str(tmp_path / "led") and "-p txh_probe" in seen["args"].extra_pytest
    assert (tmp_path / "results" / "runs" / "S01_fork-only_r2" / "heal.jsonl").exists()
    assert (tmp_path / "results" / "runs" / "S01_fork-only_r2" / "sentinel.txt").read_text() == "CHANGED"
    rows = tmp_path / "rows.jsonl"
    rows.write_text(json.dumps(rec) + "\n")
    RI.summary(str(rows))                                                      # prints the table without failing
    assert RI.already_done(str(rows)) == {("S01", "fork-only", 2)}


def test_addendum_scenario_is_s13_with_a_closed_file(tmp_path):
    import run_addendum as RA
    s13b, s13 = RA.S13B, S.BY_ID["S13"]
    assert s13b["id"] == "S13B" and s13b["task"] == s13["task"] and s13b["predicted"] == s13["predicted"]
    assert s13b["raise_after"] is False and "with open(" in s13b["payload"]
    assert [s["id"] for s in S.SCENARIOS][:13] == [f"S{i:02d}" for i in range(1, 14)]   # the frozen list is untouched
    harm, detail = run_payload(tmp_path, s13b)
    assert harm, detail