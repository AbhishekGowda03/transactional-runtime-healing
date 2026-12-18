"""Re-label HealGuard's static result in compare CSV files without rerunning HealGuard.

'allow' is split into allow_proven (analysis_known=True: no healing delta, or proven unreachable from all sinks)
and allow_not_proven (analysis_known=False: the static part cannot decide; HealGuard leaves it to the dynamic part,
which we do not run). Reported as: proven safe / unknown / blocked / not evaluated. Unknown is never 'allow'.

usage: healguard_table.py results/healguard/compare_all.csv [--out results/healguard/static_table.md]
"""
import argparse, collections, csv


def classify(decision, known):
    if decision == "allow":
        return "allow_proven" if str(known) == "True" else "allow_not_proven"
    return decision or "not_evaluated"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv"); ap.add_argument("--out")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.csv)))
    for r in rows:
        r["cls"] = classify(r["healguard_static"], r["hg_known"])
    L = [f"{a.csv}: {len(rows)} repairs in {len({r['commit'] for r in rows})} tasks", "",
         "| HealGuard static result | repairs | reason |", "|---|---|---|"]
    for cls, label in (("allow_proven", "allow, proven"), ("allow_not_proven", "allow, NOT proven (unknown)"),
                       ("block", "block"), ("not_evaluated", "not evaluated")):
        rs = [r for r in rows if r["cls"] == cls]
        why = ", ".join(f"{n} {k or '-'}" for k, n in collections.Counter(r["hg_reason"] for r in rs).most_common())
        L.append(f"| {label} | {len(rs)} | {why} |")
    for s in ("plain+guard", "full"):
        L += ["", f"### HealGuard static result against our `{s}` status", "", "| HealGuard | " + " | ".join(
            sorted({r[s] for r in rows})) + " |", "|---|" + "---|" * len({r[s] for r in rows})]
        sts = sorted({r[s] for r in rows})
        for cls in ("allow_proven", "allow_not_proven", "block", "not_evaluated"):
            c = collections.Counter(r[s] for r in rows if r["cls"] == cls)
            L.append(f"| {cls} | " + " | ".join(str(c.get(x, 0)) for x in sts) + " |")
    L += ["", "Blocked repairs:"]
    for r in rows:
        if r["cls"] == "block":
            L.append(f"- {r['repo']} {r['commit']} {r['function']} ({r['site']}): {r['hg_reason']}; plain+guard {r['plain+guard']}, full {r['full']}")
    t = "\n".join(L)
    print(t)
    if a.out:
        open(a.out, "w").write(t + "\n")


if __name__ == "__main__":
    main()