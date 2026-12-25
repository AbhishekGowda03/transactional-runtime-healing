"""Replace the rows of the 12 injected-failure tasks in compare_all.csv with the rows from the replayed logs.

usage: merge_compare.py results/healguard/compare_all.csv results/healguard/compare_affected.csv
The old file is kept as compare_all_before_replay.csv. Rows of other tasks are copied unchanged.
"""
import csv, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "injected"))
import scenarios

AFFECTED = {c for _, c in scenarios.TASKS}


def main():
    old_path, new_path = sys.argv[1], sys.argv[2]
    old = list(csv.DictReader(open(old_path)))
    new = list(csv.DictReader(open(new_path)))
    stray = {r["commit"][:12] for r in new} - AFFECTED
    if stray:
        raise SystemExit(f"{new_path} has rows of tasks that are not affected: {sorted(stray)}")
    keep = [r for r in old if r["commit"][:12] not in AFFECTED]
    dropped = len(old) - len(keep)
    backup = os.path.join(os.path.dirname(old_path), "compare_all_before_replay.csv")
    if not os.path.exists(backup):
        shutil.copy(old_path, backup)
    rows = keep + new
    fields = list(old[0].keys())
    with open(old_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in fields} for r in rows)
    print(f"dropped {dropped} rows of affected tasks, added {len(new)} rows in "
          f"{len({r['commit'][:12] for r in new})} tasks -> {old_path}: {len(rows)} repairs in "
          f"{len({r['commit'][:12] for r in rows})} tasks (old file: {backup})")


if __name__ == "__main__":
    main()