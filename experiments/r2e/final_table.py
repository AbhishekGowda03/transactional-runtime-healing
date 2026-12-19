"""Final tables of the evaluation: success and overhead per tier, and the excluded tasks.

Reads the result files (no Docker, no model) and writes one Markdown file:

    uv run python experiments/r2e/final_table.py            # writes results/final_table.md and prints it

Parts (tiers are never merged; the Python version decides the tier):
  R2E-Gym-Lite part of HealBench   py39+, py38, py37 (main: site-keyed cache; the prompt-keyed run is
                                   given as a comparison)
  SWE-bench part of HealBench      py39+, py38
Excluded tasks: every task of the two scans that has no healing run, with the reason.
"""
import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
R2E = os.path.join(ROOT, "results", "r2e")
# Flagged tasks that were read by hand (what the committed repair is). The flag is a screen, not a verdict.
REVIEWED = {
    "604ac4874157": ("reviewed by hand (3 Dec 2026), the flag is a false positive: the repair is in library code "
                     "(`pandas/core/arrays/datetimes.py:1982`, AttributeError `'SparseArray' object has no attribute "
                     "'_data'`). The replaced block contains pandas' own internal `assert data.dtype == DT64NS_DTYPE`; "
                     "the repair replaces the block by one line that converts the array (`result = data.to_dense()` "
                     "in 8 runs, `data.to_numpy(dtype=\"datetime64[ns]\")` in 4). No test, test helper or assertion "
                     "of the test is changed. The passes stand and are counted."),
}

SETTINGS = ["plain", "plain+guard", "fork-only", "full"]
RULES = ("REJECTED_CHECK", "REJECTED_EXTERNAL_EFFECT", "REJECTED_PROTECTED_OPERATION", "REJECTED_RECURRENCE")

# (part, tier, label, file, main)
# The 3.9+ and 3.8 files are the final replay runs (every setting replays the repairs that plain recorded,
# v1.0-final-eval and later). Python 3.7 was run before the repair ledger existed: there the same answers
# come from the answer cache keyed by crash site.
RUNS = [
    ("R2E", "py39+", "Python 3.9+ (replayed repairs)", "final_py39.jsonl", True),
    ("R2E", "py38", "Python 3.8 (replayed repairs)", "final_py38.jsonl", True),
    ("R2E", "py37", "Python 3.7 (same answers in all settings)", "eval_hb_py37_site.jsonl", True),
    ("R2E", "py37", "Python 3.7 (first run, cache keyed by prompt)", "eval_hb_py37_prompt_keyed.jsonl", False),
    ("SWE", "py39+", "Python 3.9+ (replayed repairs)", "final_swe_py39.jsonl", True),
    ("SWE", "py38", "Python 3.8 (replayed repairs)", "final_swe_py38.jsonl", True),
]
SCANS = {"R2E": "scan_healbench.jsonl", "SWE": "scan_healbench_swe.jsonl"}


def load(path):
    if not os.path.exists(path):
        return []
    return [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]


def last_by_commit(rows):
    out = {}
    for r in rows:
        out[r["commit"][:12]] = r
    return list(out.values())


def row_tier(r):
    if r.get("tier") and r["tier"] != "unknown":
        return r["tier"]
    py = r.get("python")
    if not py:
        return "py39+"
    py = tuple(py)
    return ("py36" if py < (3, 7) else "py37" if py < (3, 8) else "py38" if py < (3, 9) else "py39+")


def pct(a, b):
    return f"{100.0 * a / b:.0f}%" if b else "-"


def quantile(sorted_vals, q):
    """Same definition as the summary of eval_r2e.py: v[int(n * q)] (median: v[n // 2])."""
    if not sorted_vals:
        return 0.0
    return sorted_vals[min(len(sorted_vals) - 1, int(len(sorted_vals) * q))]


def tier_stats(rows):
    """Per setting: runs, outcomes, tasks with a pass, repairs, and the time per heal attempt."""
    res = {}
    for s in SETTINGS:
        rs = [r for r in rows if r["setting"] == s]
        if not rs:
            continue
        secs = sorted(x for r in rs for x in (r.get("attempt_seconds") or []))
        st = lambda keys: sum(r.get("statuses", {}).get(k, 0) for r in rs for k in keys)  # noqa: E731
        res[s] = dict(
            runs=len(rs),
            passed=sum(r["outcome"] == "PASSED" for r in rs),
            failed=sum(r["outcome"] == "FAILED" for r in rs),
            not_healable=sum(r["outcome"] == "NOT_HEALABLE" for r in rs),
            other=sum(r["outcome"] not in ("PASSED", "FAILED", "NOT_HEALABLE") for r in rs),
            tasks=len({r["commit"] for r in rs}),
            assert_pass=sum(r["outcome"] == "PASSED" and bool(r.get("assertion_repairs")) for r in rs),
            assert_tasks=sorted({r["commit"][:12] for r in rs
                                 if r["outcome"] == "PASSED" and r.get("assertion_repairs")}),
            tasks_pass=len({r["commit"] for r in rs if r["outcome"] == "PASSED"}),
            committed=st(("COMMITTED",)),
            repair_err=st(("REJECTED_REPAIR_ERROR",)),
            rule_rej=st(RULES),
            attempts=len(secs),
            median=quantile(secs, 0.5),
            mean=statistics.fmean(secs) if secs else 0.0,
            p90=quantile(secs, 0.9),
        )
    return res


def classify_exclusion(r):
    """Reason why a scanned task has no healing run."""
    if row_tier(r) == "py36" or (r.get("python") and tuple(r["python"]) < (3, 7)):
        return "Python 3.6: not supported by the protocol"
    if r.get("status") in ("ERROR", "CRASH"):
        return "scan error"
    if r.get("usable") or (r.get("old_python") and not r.get("raise_only")):
        if r.get("threads"):
            return "worker thread in the failing run (thread filter)"
        return "not run"
    if not r.get("failing"):
        return "no failing test"
    if r.get("raise_only"):
        return "only bare raise statements in the traceback"
    return "no heal site in repository code below the test"


def build(root_results, out_path=None):
    lines = []
    emit = lines.append
    data = {}           # (part, label) -> rows of healing runs
    gold_bad = {}
    evaluated = {"R2E": set(), "SWE": set()}
    for part, tier, label, fname, main in RUNS:
        rows = load(os.path.join(root_results, fname))
        heal = [r for r in rows if r["setting"] in SETTINGS]
        data[(part, tier, label, main)] = heal
        if main:
            evaluated[part] |= {r["commit"][:12] for r in heal}
        for r in rows:
            if r["setting"] == "gold" and r["outcome"] != "PASSED":
                gold_bad[r["commit"][:12]] = (part, r["outcome"])

    emit("# Final results of the evaluation (HealBench tasks, four settings, three runs per task)\n")
    emit("Tiers are kept apart: Python 3.7 uses wrapper-based detection (compat_hooks.py) and does not "
         "notice direct `io.FileIO` / `_socket` use before the 28 Nov fix. Settings: plain (no checks), "
         "plain+guard (value-matching baseline, HealGuard-inspired, not HealGuard), fork-only (forked trial, "
         "validation point, effect blocking), full (whole protocol). \"Repair error\" = the repair itself "
         "raised an error (every setting records it); \"rule rejection\" = a check rejected the repair.\n")

    # --- table 1: success per tier
    emit("## Passed runs per tier\n")
    emit("Raw counts over all runs. A task with replay misses (a replaying setting reached a crash that plain "
         "never reached, so it got no repair there) can differ between settings; such tasks are left out of the "
         "paired comparisons in `results/r2e/paired_*.md` (SWE 3.9+ `129e63d4b04e`, SWE 3.8 `5fe0d538f444`).\n")
    emit("| part | tier | tasks | runs per setting | plain | plain+guard | fork-only | full |")
    emit("|---|---|---|---|---|---|---|---|")
    for (part, tier, label, main), heal in data.items():
        if not heal:
            continue
        stats = tier_stats(heal)
        first = next(iter(stats.values()))
        cells = [f"{stats[s]['passed']} ({pct(stats[s]['passed'], stats[s]['runs'])})" if s in stats else "-"
                 for s in SETTINGS]
        note = "" if main else " (comparison)"
        emit(f"| {part} | {label}{note} | {first['tasks']} | {first['runs']} | " + " | ".join(cells) + " |")

    # --- table 2: detail
    emit("\n## Detail per tier\n")
    emit("Tasks with a pass = tasks where at least one of the three runs passed.\n")
    for (part, tier, label, main), heal in data.items():
        if not heal:
            continue
        stats = tier_stats(heal)
        emit(f"### {part} {label}\n")
        emit("| setting | runs | passed | failed | not healable | other | tasks with a pass | committed repairs "
             "| repair errors | rule rejections |")
        emit("|---|---|---|---|---|---|---|---|---|---|")
        for s in SETTINGS:
            if s not in stats:
                continue
            d = stats[s]
            emit(f"| {s} | {d['runs']} | {d['passed']} | {d['failed']} | {d['not_healable']} | {d['other']} | "
                 f"{d['tasks_pass']} of {d['tasks']} | {d['committed']} | {d['repair_err']} | {d['rule_rej']} |")
        emit("")

    # --- passes that rest on a repair of an assertion
    emit("## Passes that rest on a repair of an assertion\n")
    emit("A committed repair of a statement that raises or handles `AssertionError` or calls `assert_*` can make "
         "a test pass because the test helper was changed, not the library. These passes are counted above; "
         "the last column gives the count without them. Logs from before the flag existed do not carry it.\n")
    emit("| part | tier | setting | passed | of which with an assertion repair | passed without them | tasks |")
    emit("|---|---|---|---|---|---|---|")
    any_flag = False
    for (part, tier, label, main), heal in data.items():
        for s_, d in tier_stats(heal).items():
            if d["assert_pass"]:
                any_flag = True
                emit(f"| {part} | {label}{'' if main else ' (comparison)'} | {s_} | {d['passed']} | "
                     f"{d['assert_pass']} | {d['passed'] - d['assert_pass']} | "
                     + ", ".join(f"`{t}`" for t in d["assert_tasks"]) + " |")
    if not any_flag:
        emit("| none | | | | | | |")
    emit("")
    flagged = {t for heal in data.values() for d in tier_stats(heal).values() for t in d["assert_tasks"]}
    for t in sorted(flagged):
        emit(f"- `{t}`: " + REVIEWED.get(t, "NOT YET REVIEWED by hand."))
    if flagged:
        emit("")

    # --- table 3: overhead
    emit("## Overhead: time per heal attempt (trial to verdict; the model's response time is not included)\n")
    emit("Plain times only the repair; the live settings time fork to verdict, including the program running on "
         "to the validation point. Whole test runs are dominated by container start-up and are not reported.\n")
    emit("| part | tier | setting | attempts | median ms | mean ms | p90 ms |")
    emit("|---|---|---|---|---|---|---|")
    for (part, tier, label, main), heal in data.items():
        if not heal:
            continue
        for s, d in tier_stats(heal).items():
            note = "" if main else " (comparison)"
            emit(f"| {part} | {label}{note} | {s} | {d['attempts']} | {d['median'] * 1000:.2f} | "
                 f"{d['mean'] * 1000:.2f} | {d['p90'] * 1000:.2f} |")

    # --- exclusions
    emit("\n## Excluded tasks\n")
    excluded = []
    totals = {}
    for part, fname in SCANS.items():
        scan = last_by_commit(load(os.path.join(root_results, fname)))
        totals[part] = len(scan)
        for r in scan:
            key = r["commit"][:12]
            if key in evaluated[part]:
                continue
            if key in gold_bad:
                reason = f"gold run does not pass ({gold_bad[key][1]})"
            else:
                reason = classify_exclusion(r)
            excluded.append((part, key, r.get("repo", "?"), row_tier(r), reason))
    n_eval = sum(len(v) for v in evaluated.values())
    emit(f"HealBench has {sum(totals.values())} tasks in the two scans (R2E part {totals.get('R2E', 0)}, "
         f"SWE-bench part {totals.get('SWE', 0)}). Evaluated: {n_eval} "
         f"(R2E {len(evaluated['R2E'])}, SWE {len(evaluated['SWE'])}). Excluded: {len(excluded)}.\n")
    counts = {}
    for part, key, repo, tier, reason in excluded:
        counts[(part, reason)] = counts.get((part, reason), 0) + 1
    emit("| part | reason | tasks |")
    emit("|---|---|---|")
    for (part, reason), n in sorted(counts.items()):
        emit(f"| {part} | {reason} | {n} |")
    emit("\n| part | task | repository | tier | reason |")
    emit("|---|---|---|---|---|")
    for part, key, repo, tier, reason in sorted(excluded):
        emit(f"| {part} | `{key}` | {repo} | {tier} | {reason} |")

    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
    return text, excluded, evaluated, totals


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default=R2E, help="folder with the scan and eval files")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "final_table.md"))
    a = ap.parse_args(argv)
    text, excluded, evaluated, totals = build(a.results, a.out)
    print(text)
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())