"""Overhead probe: where does the guard's time go, and how much memory do the settings use?

Runs the slowest tasks of a finished results file once per setting (replaying the recorded repairs, as in the
final runs) with experiments/runtime/txh_guardtime.py loaded in the container. The plugin times the guard's
phases and records peak memory; nothing in src/ changes. One row per run goes to results/runtime/probe_rows.jsonl,
the plugin's raw lines to results/runtime/probe/<commit12>_<setting>/guard_probe.jsonl.

  uv run python experiments/runtime/run_overhead_probe.py --file results/r2e/final_py38.jsonl --top 3
  uv run python experiments/runtime/run_overhead_probe.py --summary

Tasks: the --top slowest by mean `full` attempt time in --file (or --commits a,b). Settings: plain,
plain+guard, fork-only, full. Peak memory of the test process comes from the plugin; in the fork settings the
forked trial is a separate process, reported as 'children'.
"""
import argparse, collections, json, os, shutil, statistics as st, sys, time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "experiments", "r2e"))
RES = os.path.join(ROOT, "results", "runtime")
SETTINGS = ("plain", "plain+guard", "fork-only", "full")


def slowest(path, n):
    t = collections.defaultdict(list)
    for l in open(path):
        if l.strip():
            r = json.loads(l)
            if r["setting"] == "full":
                t[r["commit"]] += r.get("attempt_seconds") or []
    rank = sorted(((st.mean(v), c) for c, v in t.items() if v), reverse=True)
    return [c for _, c in rank[:n]]


def summary():
    rows = [json.loads(x) for x in open(os.path.join(RES, "probe_rows.jsonl")) if x.strip()]
    print(f"{'task':14s} {'setting':12s} {'attempt ms':>10s} | {'start ms':>8s} {'finish ms':>9s} {'leaves ms (max)':>15s} "
          f"{'strings':>8s} {'trunc':>5s} {'checks':>6s} {'check ms':>8s} | {'rss self':>8s} {'rss child':>9s} | {'child private +MiB max/mean (n)':>31s} {'after 1st walk':>14s}")
    for r in rows:
        g = r["guard"]
        print(f"{r['commit'][:12]:14s} {r['setting']:12s} {r['attempt_ms']:10.1f} | {g['start_ms']:8.1f} {g['finish_ms']:9.1f} "
              f"{g['leaves_max_ms']:15.1f} {g['strings_max']:8d} {str(g['truncated']):>5s} {g['checks']:6d} "
              f"{g['check_ms']:8.1f} | {r['rss_self_mib']:8.0f} {r['rss_children_mib']:9.0f} | "
              f"{g.get('child_growth_max_mib', 0):12.1f}/{g.get('child_growth_mean_mib', 0):.1f} ({g.get('children_measured', 0)}) {g.get('child_after_first_walk_mean_mib', 0):14.1f}")


def digest(path):
    ev = [json.loads(x) for x in open(path) if x.strip()] if os.path.exists(path) else []
    pick = lambda e, k: [x[k] for x in ev if x["event"] == e]                              # noqa: E731
    leaves = [x for x in ev if x["event"] == "leaves"]
    end = [x for x in ev if x["event"] == "session_end"]
    mem = {}                                                   # per forked trial child: Private_Dirty growth (kB)
    for x in ev:
        if x["event"] == "mem":
            m = mem.setdefault(x["pid"], {})
            w = x["where"]
            m[{"child_start": "start", "after_guard_start": "g1", "after_guard_finish": "g2"}.get(w, "end")] = x.get("Private_Dirty", 0)
    grow = [(m["end"] - m["start"]) / 1024.0 for m in mem.values() if "start" in m and "end" in m]
    g1 = [(m["g1"] - m["start"]) / 1024.0 for m in mem.values() if "start" in m and "g1" in m]
    return dict(child_after_first_walk_mean_mib=(sum(g1) / len(g1)) if g1 else 0.0, child_growth_max_mib=max(grow, default=0.0), child_growth_mean_mib=(sum(grow) / len(grow)) if grow else 0.0,
                children_measured=len(grow), start_ms=sum(pick("start", "ms")), finish_ms=sum(pick("finish", "ms")),
                leaves_max_ms=max([x["ms"] for x in leaves], default=0.0),
                strings_max=max([x["strings"] for x in leaves], default=0),
                truncated=any(x["truncated"] for x in leaves),
                checks=len(pick("check", "ms")), check_ms=sum(pick("check", "ms")),
                rss_self_mib=end[-1]["rss_self_mib"] if end else 0.0,
                rss_children_mib=end[-1]["rss_children_mib"] if end else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=os.path.join(ROOT, "results", "r2e", "final_py38.jsonl"))
    ap.add_argument("--scan", default=os.path.join(ROOT, "results", "r2e", "scan_healbench.jsonl"))
    ap.add_argument("--ledgers", default=os.path.join(ROOT, "results", "r2e", "ledgers"))
    ap.add_argument("--workdir", default=os.path.expanduser("~/r2e_work"))
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--commits")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--settings", default=",".join(SETTINGS), help="comma-separated; fork-only,full is enough for memory")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    if a.summary:
        return summary()
    import run_r2e as R
    a.workdir = os.path.abspath(os.path.expanduser(a.workdir))
    if os.path.basename(a.workdir.rstrip("/")) == "r2e_work_final":   # would overwrite run 1 of the final runs
        raise SystemExit("use a separate work folder, not the final runs' folder")
    commits = a.commits.split(",") if a.commits else slowest(a.file, a.top)
    scan = {}
    for x in open(a.scan):
        if x.strip():
            d = json.loads(x)
            scan[d["commit"][:12]] = d
    os.makedirs(RES, exist_ok=True)
    print("tasks:", [c[:12] for c in commits], flush=True)
    for commit in commits:
        if commit[:12] not in scan:
            print(commit[:12], "not in the scan file, skipped"); continue
        row = R.load_row(scan[commit[:12]]["commit"])
        sites = scan[commit[:12]]["sites"]
        for setting in [x for x in a.settings.split(',') if x]:
            args = SimpleNamespace(
                workdir=a.workdir, cache_dir=os.path.join(ROOT, "results", "llm_cache_r2e"), run_id="1", max_calls=5,
                timeout=a.timeout, no_guard=False, pool_threads=False, temperature=None, repair_replay=False,
                ledger_dir=a.ledgers, extra_pythonpath=":/probe", extra_mounts=[f"{HERE}:/probe:ro"],
                extra_env={}, extra_pytest="-p txh_guardtime ")
            text, code, _, out, secs = R.run_container(row, setting, args, sites)
            outcome, counts, bad = R.judge(row, text, code)
            keep = os.path.join(RES, "probe", f"{commit[:12]}_{setting}")
            shutil.rmtree(keep, ignore_errors=True); os.makedirs(keep)
            for n in ("heal.jsonl", "stats.json", "guard_probe.jsonl"):
                if os.path.exists(os.path.join(out, n)):
                    shutil.copy(os.path.join(out, n), keep)
            heals = []
            if os.path.exists(os.path.join(keep, "heal.jsonl")):
                heals = [json.loads(x) for x in open(os.path.join(keep, "heal.jsonl")) if x.strip()]
            att = [h["attempt_seconds"] for h in heals if isinstance(h.get("attempt_seconds"), (int, float))]
            rec = dict(commit=commit, setting=setting, outcome=outcome, seconds=secs, attempts=len(att),
                       attempt_ms=sum(att) * 1000, guard=digest(os.path.join(keep, "guard_probe.jsonl")),
                       rss_self_mib=0.0, rss_children_mib=0.0, time=time.strftime("%Y-%m-%d %H:%M:%S"),
                       code=R.code_version())
            rec["rss_self_mib"], rec["rss_children_mib"] = rec["guard"]["rss_self_mib"], rec["guard"]["rss_children_mib"]
            with open(os.path.join(RES, "probe_rows.jsonl"), "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(f"{commit[:12]} {setting:12s} {outcome:8s} attempts={len(att)} attempt_ms={rec['attempt_ms']:.0f} "
                  f"guard={rec['guard']}", flush=True)
    summary()


if __name__ == "__main__":
    sys.exit(main())