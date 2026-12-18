"""Paired comparison of the settings on one R2E/SWE result file (replay runs: identical repairs in every setting).

Unit of analysis = the task, not the run: the 3 runs of a task are not independent samples.
Per task and setting the pass rate is PASSED runs / runs. Settings are compared with the baseline
(plain) on the same tasks: exact two-sided sign test over the tasks whose pass rate differs, and the
mean difference of the per-task pass rates with a bootstrap 95% interval over tasks (fixed seed).
Pass-to-pass regressions: a run regresses when it fails more pass_to_pass tests than the gold run.

Refuses a file with ERROR rows. Tasks where a replaying setting had a replay miss (it asked for a repair
that plain did not record) are not paired: they are listed and left out unless --include-unpaired.

usage: paired_stats.py --file results/r2e/final_swe_py39.jsonl [--file ...] [--baseline plain] [--out report.md]
"""
import argparse, collections, json, math, random, sys

SETTINGS = ("plain", "plain+guard", "fork-only", "full", "fork+undo")


def load(paths):
    rows = []
    for p in paths:
        rows += [json.loads(x) for x in open(p) if x.strip()]
    return rows


def sign_test(better, worse):
    n = better + worse
    if n == 0:
        return 1.0
    k = min(better, worse)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def bootstrap_ci(diffs, reps=10000, seed=1):
    if not diffs:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def analyse(rows, baseline="plain", include_unpaired=False):
    errors = collections.Counter(r["commit"] for r in rows if r["outcome"] == "ERROR")
    if errors:
        raise SystemExit(f"refused: {sum(errors.values())} ERROR rows in {len(errors)} tasks "
                         f"(rerun them first): {sorted(errors)[:8]}")
    gold = {r["commit"]: r for r in rows if r["setting"] == "gold"}
    healing = [r for r in rows if r["setting"] != "gold"]
    settings = [s for s in SETTINGS if any(r["setting"] == s for r in healing)]
    if baseline not in settings:
        raise SystemExit(f"baseline {baseline!r} not in the file")
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in healing:
        by[r["commit"]][r["setting"]].append(r)
    tasks = sorted(t for t in by if t in gold and gold[t]["outcome"] == "PASSED" and all(s in by[t] for s in settings))
    unpaired = sorted(t for t in tasks if any(x.get("ledger", {}).get("replay_misses", 0)
                                              for s in settings if s != baseline for x in by[t][s]))
    used = tasks if include_unpaired else [t for t in tasks if t not in unpaired]
    rate = lambda t, s: sum(x["outcome"] == "PASSED" for x in by[t][s]) / len(by[t][s])
    requested = [t for t in used if any(x.get("ledger", {}).get("ledger_requests", 0) for x in by[t][baseline])]
    out = {"tasks_total": len(tasks), "tasks_used": len(used), "unpaired": unpaired, "settings": settings,
           "baseline": baseline, "subsets": {}, "p2p": {}}
    for name, subset in (("all tasks", used), ("tasks with a repair request", requested)):
        res = {}
        for s in settings:
            diffs = [rate(t, s) - rate(t, baseline) for t in subset]
            better, worse = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
            lo, hi = bootstrap_ci(diffs)
            res[s] = dict(tasks=len(subset), mean_rate=(sum(rate(t, s) for t in subset) / len(subset)) if subset else float("nan"),
                          passed_runs=sum(x["outcome"] == "PASSED" for t in subset for x in by[t][s]),
                          runs=sum(len(by[t][s]) for t in subset), better=better, worse=worse,
                          p=sign_test(better, worse), diff=(sum(diffs) / len(diffs)) if diffs else float("nan"), lo=lo, hi=hi)
        out["subsets"][name] = res
    p2p = lambda x: x["counts"].get("P2P_FAILED", 0)
    # strict pass: the target tests pass AND the run fails no more pass_to_pass tests than the gold run
    strict_ok = lambda t, x: x["outcome"] == "PASSED" and p2p(x) <= p2p(gold[t])
    srate = lambda t, s: sum(strict_ok(t, x) for x in by[t][s]) / len(by[t][s])
    out["strict"] = {}
    for s in settings:
        diffs = [srate(t, s) - srate(t, baseline) for t in used]
        better, worse = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
        lo, hi = bootstrap_ci(diffs)
        out["strict"][s] = dict(tasks=len(used), passed_runs=sum(strict_ok(t, x) for t in used for x in by[t][s]),
                                runs=sum(len(by[t][s]) for t in used), better=better, worse=worse,
                                p=sign_test(better, worse), diff=(sum(diffs) / len(diffs)) if diffs else float("nan"), lo=lo, hi=hi)
    for s in settings:
        regress = [(t, x["run"]) for t in used for x in by[t][s] if p2p(x) > p2p(gold[t])]
        out["p2p"][s] = dict(runs=len(regress), tasks=len({t for t, _ in regress}), which=regress)
    return out


def render(o):
    L = [f"Paired comparison against {o['baseline']}: {o['tasks_used']} of {o['tasks_total']} tasks used "
         f"(unit = task; 3 runs per task are not independent)."]
    if o["unpaired"]:
        L.append(f"Not paired (replay misses in a replaying setting), left out unless --include-unpaired: {', '.join(o['unpaired'])}")
    for name, res in o["subsets"].items():
        L += ["", f"### {name}", "", "| setting | tasks | passed runs | mean task pass rate | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |", "|---|---|---|---|---|---|---|"]
        for s, r in res.items():
            L.append(f"| {s} | {r['tasks']} | {r['passed_runs']}/{r['runs']} | {r['mean_rate']:.3f} | {r['better']} / {r['worse']} | "
                     f"{r['p']:.3f} | {r['diff']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}] |")
    L += ["", "### pass_to_pass regressions (runs failing more pass_to_pass tests than the gold run)", "", "| setting | runs | tasks |", "|---|---|---|"]
    for s, r in o["p2p"].items():
        L.append(f"| {s} | {r['runs']} | {r['tasks']} |")
    L += ["", "### strict pass rate (target tests pass AND no more pass_to_pass failures than the gold run)", "",
          "| setting | tasks | strictly passed runs | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |", "|---|---|---|---|---|---|"]
    for s, r in o["strict"].items():
        L.append(f"| {s} | {r['tasks']} | {r['passed_runs']}/{r['runs']} | {r['better']} / {r['worse']} | "
                 f"{r['p']:.3f} | {r['diff']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}] |")
    L += ["", "Reading: 0 tasks better and 0 worse means no difference was observed in these tasks. The interval says how large a "
              "difference the data cannot exclude; it is not a proof that the settings are equivalent."]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", required=True)
    ap.add_argument("--baseline", default="plain")
    ap.add_argument("--include-unpaired", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    text = render(analyse(load(a.file), a.baseline, a.include_unpaired))
    print(text)
    if a.out:
        open(a.out, "w").write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())