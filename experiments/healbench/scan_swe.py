"""Scan the 48 HealBench SWE-bench tasks like scan_r2e.py scans the R2E ones.

For every task of `results/healbench/swe_rows.jsonl` (swe_rows.py) the failing test is run once
WITHOUT healing (test patch applied, no fix) and the scan record has the same fields as for R2E tasks
(failing, sites, code, raise_only, threads, usable, tier). Tier py36 (Python 3.6) is never usable.
Resumable; a task's image is removed afterwards (--keep-images keeps it).

  uv run python experiments/healbench/scan_swe.py --out results/r2e/scan_healbench_swe.jsonl
  uv run python experiments/r2e/scan_r2e.py --summary results/r2e/scan_healbench_swe.jsonl
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r2e"))
import run_r2e as R  # noqa: E402
import scan_r2e as S  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(R.ROOT, "results", "r2e", "scan_healbench_swe.jsonl"))
    ap.add_argument("--rows", default=R.SWE_ROWS)
    ap.add_argument("--workdir", default=os.path.expanduser("~/r2e_work"))
    ap.add_argument("--timeout", type=int, default=1500)
    ap.add_argument("--only", help="only tasks whose key or repository starts with this")
    ap.add_argument("--keep-images", action="store_true")
    ap.add_argument("--redo-errors", action="store_true",
                    help="scan again the tasks recorded as ERROR (Python 3.7 and newer)")
    a = ap.parse_args(argv)
    a.workdir = os.path.abspath(os.path.expanduser(a.workdir))
    a.cache_dir = os.path.join(R.ROOT, "results", "llm_cache_r2e")
    a.max_calls, a.run_id, a.pool_threads, a.no_guard, a.allow_old = 40, "scan", False, False, True
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    done = set()
    if a.redo_errors and os.path.exists(a.out):
        # forget the records of tasks whose unhealed run gave no test result (status ERROR), so
        # they are scanned again; Python 3.6 tasks stay as they are (never usable)
        recs = [json.loads(x) for x in open(a.out) if x.strip()]
        keep = [r for r in recs if r.get("status") != "ERROR" or (r.get("python") or [9])[:2] < [3, 7]]
        with open(a.out, "w") as f:
            for r in keep:
                f.write(json.dumps(r) + "\n")
        print("dropped %d ERROR records, kept %d" % (len(recs) - len(keep), len(keep)), flush=True)
    if os.path.exists(a.out):
        done = {json.loads(x)["commit"] for x in open(a.out) if x.strip()}
    rows = [json.loads(x) for x in open(a.rows, encoding="utf-8") if x.strip()]
    if a.only:
        rows = [r for r in rows if r["commit_hash"].startswith(a.only) or r["repo_name"].startswith(a.only)]
    todo = [r for r in rows if r["commit_hash"][:12] not in done]
    print("%d tasks, scanning %d" % (len(rows), len(todo)), flush=True)
    for row in todo:
        rec = S.scan_one(row, a)
        rec["instance_id"] = row["instance_id"]
        rec["test"] = row["test_name"]
        why = "%s %s" % (rec.get("detail", ""), rec.get("status", ""))
        if rec.get("status") in ("ERROR", "CRASH", "TIMEOUT") and any(m in why for m in S.NETWORK_ERRORS):
            sys.exit("\nSTOPPED: the network failed while pulling %s:\n  %s\nNothing was recorded for this task; "
                     "start the scan again, finished tasks are kept." % (row["docker_image"], why[-250:]))
        with open(a.out, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print("  %s %-12s %-8s usable=%s py=%s sites=%s" % (rec["commit"], row["repo_name"], rec["status"],
                                                           rec.get("usable"), rec.get("python"),
                                                           rec.get("sites", [])[:2]), flush=True)
        if not a.keep_images:
            subprocess.run(["docker", "rmi", "-f", row["docker_image"]], capture_output=True)
    S.summary(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())