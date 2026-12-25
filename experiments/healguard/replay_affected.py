"""Rebuild the natural run-1 logs of the 12 injected-failure tasks for the HealGuard comparison.

Why: the injected-failure runs (experiments/injected/run_injected.py) wrote into <workdir>/<commit12>_<setting>/,
the same folders as run 1 of the natural final runs, and the HealGuard batch later read those folders. For the 10
tasks whose last scenario raises, no committed repair was left, so they are missing from the comparison; for
numpy a87031f25e4f and tornado 13c02a3629a7 HealGuard analysed the injected repair code.

What this does: run 1 of plain, plain+guard and full for those 12 tasks, every setting REPLAYING the repairs that
plain recorded in the final runs (results/r2e/ledgers/<commit12>_r1.jsonl). No model is asked. The logs go to a
fresh work folder, never the final one. Each run is checked against the run-1 row of the same setting in
results/r2e/final_py39.jsonl (statuses and outcome must be identical); a difference is reported, not hidden.

usage:
  uv run --with datasets python experiments/healguard/replay_affected.py [--workdir ~/r2e_work_hg_replay]
  uv run python experiments/healguard/replay_affected.py --check     # only print the comparison
Then: batch_prepare.py --runs <workdir>, the HealGuard container, compare.py --runs <workdir> (see README).
"""
import argparse, collections, json, os, sys, time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
R2E = os.path.join(ROOT, "results", "r2e")
OUT = os.path.join(ROOT, "results", "healguard", "replay_affected.jsonl")
SETTINGS = ("plain", "plain+guard", "full")


def load(path):
    return [json.loads(x) for x in open(path) if x.strip()] if os.path.exists(path) else []


def affected():
    sys.path.insert(0, os.path.join(ROOT, "experiments", "injected"))
    import scenarios
    return [c for _, c in scenarios.TASKS]


def final_rows():
    return {(r["commit"][:12], r["setting"]): r for r in load(os.path.join(R2E, "final_py39.jsonl"))
            if str(r["run"]) == "1"}


def check():
    rows = load(OUT)
    same = sum(r["same_as_final"] for r in rows)
    print(f"{len(rows)} runs, {same} identical to the final run-1 row")
    for r in rows:
        if not r["same_as_final"]:
            print(f"  DIFFERS {r['commit']} {r['setting']}: now {r['outcome']} {r['statuses']}, "
                  f"final {r['final_outcome']} {r['final_statuses']}; replay {r['replay']}")
    return same == len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=os.path.expanduser("~/r2e_work_hg_replay"))
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--only", help="only commits starting with this prefix")
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        sys.exit(0 if check() else 1)
    workdir = os.path.abspath(os.path.expanduser(a.workdir))
    if os.path.basename(workdir.rstrip("/")) == "r2e_work_final":
        raise SystemExit("use a fresh work folder, not the final one")
    sys.path.insert(0, os.path.join(ROOT, "experiments", "r2e"))
    import run_r2e as R
    cv = R.code_version()
    if cv["dirty_src"] and not a.allow_dirty:
        raise SystemExit("src/ has uncommitted changes; commit first or pass --allow-dirty")
    scan = {d["commit"][:12]: d for d in load(os.path.join(R2E, "scan_healbench.jsonl"))}
    final = final_rows()
    done = {(r["commit"], r["setting"]) for r in load(OUT)}
    print("code version:", cv, flush=True)
    for commit in affected():
        if a.only and not commit.startswith(a.only):
            continue
        row = R.load_row(commit)
        for setting in SETTINGS:
            if (commit, setting) in done:
                continue
            args = SimpleNamespace(workdir=workdir, cache_dir=os.path.join(R2E, "..", "llm_cache_r2e"),
                                   run_id="1", max_calls=60, timeout=a.timeout, no_guard=False,
                                   pool_threads=False, temperature=None, repair_replay=False,
                                   ledger_dir=os.path.join(R2E, "ledgers"))
            text, code, _, out, secs = R.run_container(row, setting, args, scan[commit]["sites"])
            outcome, counts, _ = R.judge(row, text, code)
            heal = load(os.path.join(out, "heal.jsonl"))
            statuses = dict(collections.Counter(d["status"] for d in heal
                                                if d.get("status") not in ("SKIPPED", "NO_PROPOSAL")))
            stats = json.load(open(os.path.join(out, "stats.json"))) if os.path.exists(
                os.path.join(out, "stats.json")) else {}
            f = final.get((commit, setting), {})
            final_statuses = {k: v for k, v in (f.get("statuses") or {}).items()
                              if k not in ("SKIPPED", "NO_PROPOSAL")}
            rec = dict(commit=commit, repo=row["repo_name"], setting=setting, run=1,
                       time=time.strftime("%Y-%m-%d %H:%M:%S"), code=cv, outcome=outcome, seconds=secs,
                       statuses=statuses, replay=dict(requests=stats.get("ledger_requests"),
                                                      hits=stats.get("replay_hits"),
                                                      misses=stats.get("replay_misses")),
                       committed_with_code=sum(1 for d in heal if d.get("status") == "COMMITTED" and d.get("code")),
                       final_outcome=f.get("outcome"), final_statuses=final_statuses,
                       same_as_final=(outcome == f.get("outcome") and statuses == final_statuses))
            if outcome == "ERROR":
                rec["detail"] = text.strip()[-300:].replace("\n", " | ")
            with open(OUT, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
            print(f"{row['repo_name']:8s} {commit} {setting:12s} {outcome:8s} {statuses} "
                  f"replay {rec['replay']} same as final={rec['same_as_final']}", flush=True)
    check()


if __name__ == "__main__":
    main()