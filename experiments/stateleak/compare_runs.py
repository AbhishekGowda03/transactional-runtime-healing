"""Compare two StateLeak result files case by case (same setting, same case: status and verdict).

    uv run python experiments/stateleak/compare_runs.py results/stateleak_312_container.json \
        results/stateleak_py37.json [results/stateleak_undetected_py37.json ...]

The second file may be given several times: its rows are merged (a case appears in only one file).
Pairs that exist in both are compared; cases that are only in one side are listed, not counted.
"""
import collections
import json
import sys


def load(paths):
    out = {}
    for p in paths:
        for r in json.load(open(p)):
            out[(r["setting"], r["case"])] = r
    return out


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    a, b = load([argv[1]]), load(argv[2:])
    both = sorted(set(a) & set(b))
    diff = [k for k in both if (a[k]["status"], a[k]["verdict"]) != (b[k]["status"], b[k]["verdict"])]
    print(f"{len(both)} (setting, case) pairs in both files; identical status and verdict: "
          f"{len(both) - len(diff)}; different: {len(diff)}")
    for k in diff:
        print(f"  {k[0]:18s} {k[1]:34s} A: {a[k]['status']} / {a[k]['verdict']}   B: {b[k]['status']} / {b[k]['verdict']}")
    only_a = collections.Counter(c for (_, c) in set(a) - set(b))
    only_b = collections.Counter(c for (_, c) in set(b) - set(a))
    if only_a:
        print("only in A:", sorted(only_a))
    if only_b:
        print("only in B:", sorted(only_b))


if __name__ == "__main__":
    main(sys.argv)