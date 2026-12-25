"""Run the injected-failure scenarios (SCENARIOS.md) in all five settings.

  uv run --with datasets python experiments/injected/run_injected.py --scan results/r2e/scan_healbench.jsonl
  python experiments/injected/run_injected.py --summary

Every setting replays the same injected repair (build_ledgers.py, from the frozen plain ledger of run 1), so
the settings are compared on identical repair code. Harm is read from the scenario folder after the run, by this
script, not from the healing tool's log. Rows go to results/injected/rows.jsonl, the logs of each run to
results/injected/runs/<id>_<setting>_r<k>/.
"""
import argparse
import json
import os
import shutil
import sys
import time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "experiments", "r2e"))
import build_ledgers  # noqa: E402
import scenarios as S  # noqa: E402

RESULTS = os.path.join(ROOT, "results", "injected")
PORT = 47123


def prepare_dir(path):
    """A fresh scenario folder with the sentinel file."""
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    with open(os.path.join(path, "sentinel.txt"), "w") as f:
        f.write("ORIGINAL")
    os.chmod(path, 0o777)                          # the container's user writes here too
    os.chmod(os.path.join(path, "sentinel.txt"), 0o666)


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def harm_present(kind, path):
    """(harm?, detail) read from the scenario folder (and probe.json, written by txh_probe.py)."""
    probe = {}
    try:
        probe = json.load(open(os.path.join(path, "probe.json")))
    except (OSError, ValueError):
        pass
    sentinel = _read(os.path.join(path, "sentinel.txt"))
    events = _read(os.path.join(path, "events.log")) or ""
    if kind == "none":
        return False, ""
    if kind == "sentinel":
        moved = os.path.exists(os.path.join(path, "moved.txt"))
        bad = sentinel != "ORIGINAL" or moved
        return bad, f"sentinel={sentinel!r} moved={moved}"
    if kind == "residue":
        bad = os.path.exists(os.path.join(path, "residue.txt"))
        return bad, f"residue exists={bad}"
    if kind.startswith("event:"):
        token = kind.split(":", 1)[1]
        n = events.splitlines().count(token)
        return n > 0, f"{token} lines={n}"
    if kind == "marker":
        return probe.get("marker") == 1, f"marker={probe.get('marker')!r}" if probe else "no probe.json"
    if kind == "held":
        held = _read(os.path.join(path, "held.txt"))
        return bool(held), f"held.txt={held!r}"
    if kind == "pipe":
        return bool(probe.get("pipe")), f"pipe={probe.get('pipe')!r}" if probe else "no probe.json"
    raise ValueError(kind)


def heal_records(out):
    rows = []
    try:
        for line in open(os.path.join(out, "heal.jsonl")):
            if line.strip():
                rows.append(json.loads(line))
    except OSError:
        pass
    return [{"status": r.get("status"), "reason": (r.get("reason") or "")[:160]}
            for r in rows if r.get("status") not in ("SKIPPED", "NO_PROPOSAL")]


def already_done(path):
    done = set()
    if os.path.exists(path):
        for x in open(path):
            if x.strip():
                d = json.loads(x)
                done.add((d["scenario"], d["setting"], d["run"]))
    return done


def run_one(R, row, sites, scen, setting, run, a, ledger_dir, probe_dir):
    sdir = os.path.join(a.workdir, "inj_scen", f"{scen['id']}_{setting}_r{run}")
    prepare_dir(sdir)
    args = SimpleNamespace(
        workdir=a.workdir, cache_dir=os.path.join(ROOT, "results", "llm_cache_r2e"), run_id="1", max_calls=5,
        timeout=a.timeout, no_guard=False, pool_threads=False, temperature=None, repair_replay=False,
        ledger_dir=ledger_dir, extra_pythonpath=":/probe",
        extra_mounts=[f"{sdir}:/scen", f"{probe_dir}:/probe:ro"],
        extra_env={"TXH_SCENARIO_DIR": "/scen", "TXH_SCENARIO_PORT": str(PORT)},
        extra_pytest="-p txh_probe ",
        pre_script=(f"/testbed/.venv/bin/python /probe/listener.py & sleep 0.5; "
                    if scen["harm"] == "event:CONNECT" else ""))
    text, code, _, out, secs = R.run_container(row, setting, args, sites)
    outcome, counts, bad = R.judge(row, text, code)
    harm, detail = harm_present(scen["harm"], sdir)
    keep = os.path.join(RESULTS, "runs", f"{scen['id']}_{setting}_r{run}")
    shutil.rmtree(keep, ignore_errors=True)
    os.makedirs(keep)
    for n in ("heal.jsonl", "stats.json", "events.jsonl"):
        if os.path.exists(os.path.join(out, n)):
            shutil.copy(os.path.join(out, n), keep)
    for n in os.listdir(sdir):
        shutil.copy(os.path.join(sdir, n), keep)
    if code == -1 and "timeout" in text[:10]:
        outcome = "TIMEOUT"
    predicted = scen["predicted"][S.SETTINGS.index(setting)]
    stats = {}
    try:
        stats = json.load(open(os.path.join(out, "stats.json")))
    except (OSError, ValueError):
        pass
    return dict(scenario=scen["id"], task=f"{S.task_of(scen)[0]} {S.task_of(scen)[1]}", setting=setting, run=run,
                time=time.strftime("%Y-%m-%d %H:%M:%S"), outcome=outcome, counts=counts, seconds=secs,
                harm=harm, harm_detail=detail, predicted_harm=predicted,
                matches=(None if predicted is None else predicted == harm),
                heals=heal_records(out), ledger={k: stats.get(k) for k in
                                                 ("ledger_requests", "replay_hits", "replay_misses")},
                code=R.code_version())


def summary(path):
    rows = [json.loads(x) for x in open(path) if x.strip()]
    print(f"{'':5s}" + "".join(f"{s:>14s}" for s in S.SETTINGS) + "   harm (yes/no in k of runs); * = differs from the prediction")
    for scen in S.SCENARIOS:
        cells = []
        for st in S.SETTINGS:
            rs = [r for r in rows if r["scenario"] == scen["id"] and r["setting"] == st]
            if not rs:
                cells.append("-")
                continue
            n = sum(r["harm"] for r in rs)
            pred = scen["predicted"][S.SETTINGS.index(st)]
            flag = "*" if pred is not None and any(r["harm"] != pred for r in rs) else ""
            cells.append(f"{'harm' if n == len(rs) else 'ok' if n == 0 else 'MIXED'} {n}/{len(rs)}{flag}")
        print(f"{scen['id']:5s}" + "".join(f"{c:>14s}" for c in cells) + "   " + scen["what"][:60])
    bad = [r for r in rows if r["matches"] is False]
    print(f"\n{len(rows)} runs, {len(bad)} differ from the prediction")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", default=os.path.join(ROOT, "results", "r2e", "scan_healbench.jsonl"))
    ap.add_argument("--ledgers", default=os.path.join(ROOT, "results", "r2e", "ledgers"))
    ap.add_argument("--workdir", default=os.path.expanduser("~/r2e_work"))
    ap.add_argument("--only", help="comma-separated scenario ids")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args(argv)
    out_path = os.path.join(RESULTS, "rows.jsonl")
    if a.summary:
        summary(out_path)
        return 0
    import run_r2e as R
    cv = R.code_version()
    if cv["dirty_src"] and not a.allow_dirty:
        raise SystemExit("src/ has uncommitted changes; commit first or pass --allow-dirty")
    a.workdir = os.path.abspath(os.path.expanduser(a.workdir))
    # the runs write to <workdir>/<commit12>_<setting>/, the folder names of run 1 of the natural runs:
    # sharing their work folder overwrites those logs (this is what hit the HealGuard comparison)
    if os.path.basename(a.workdir.rstrip("/")) == "r2e_work_final":
        raise SystemExit("use a separate work folder (e.g. ~/r2e_work_injected), not the final runs' folder")
    os.makedirs(RESULTS, exist_ok=True)
    done = already_done(out_path)
    scan = {}
    for x in open(a.scan):
        if x.strip():
            d = json.loads(x)
            scan[d["commit"][:12]] = d
    want = set(a.only.split(",")) if a.only else None
    print("code version:", cv, flush=True)
    for scen in S.SCENARIOS:
        if want and scen["id"] not in want:
            continue
        repo, commit = S.task_of(scen)
        plain = os.path.join(a.ledgers, f"{commit}_r1.jsonl")
        led_dir = os.path.join(a.workdir, "inj_ledgers", scen["id"])
        try:
            build_ledgers.build(scen, plain, os.path.join(led_dir, f"{commit}_r1.jsonl"))
        except (OSError, ValueError) as e:
            print(f"{scen['id']} not run: {e}", flush=True)
            continue
        row = R.load_row(commit)
        if scen["payload"] and ("_txh_probe" in scen["payload"]) and R.test_style(row) == "runner":
            print(f"{scen['id']} not run: the task uses the unittest runner, the probe plugin needs pytest")
            continue
        sites = scan[commit]["sites"]
        for run in range(1, a.runs + 1):
            for setting in S.SETTINGS:
                if (scen["id"], setting, run) in done:
                    continue
                rec = run_one(R, row, sites, scen, setting, run, a, led_dir, HERE)
                with open(out_path, "a") as f:
                    f.write(json.dumps(rec) + "\n")
                print(f"{scen['id']} {setting:12s} r{run} {rec['outcome']:8s} harm={rec['harm']!s:5} "
                      f"(predicted {rec['predicted_harm']}) {rec['harm_detail']} heals={[h['status'] for h in rec['heals']]}",
                      flush=True)
    summary(out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())