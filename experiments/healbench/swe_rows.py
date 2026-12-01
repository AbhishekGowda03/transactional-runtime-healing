"""Build the task table of the HealBench SWE-bench part (48 tasks) for the runner.

Joins the dataset (HealGuard/datasets/healbench.jsonl) with the probe result (probe_swe.py) and writes
`results/healbench/swe_rows.jsonl`, one row per task, in the shape run_r2e.py / scan_r2e.py /
eval_r2e.py work with:

  commit_hash   12 hex characters of sha1(instance_id): the task's key in every result file
  repo_name     short repository name (matplotlib, requests, ...)
  docker_image  the image the probe used;  workdir (/testbed or /app);  python_bin;  python [major, minor]
  swe           True: run_r2e.py takes the SWE-bench branch (test patch, pytest ids, no R2E tests)
  f2p, p2p      the failing test(s) that must pass, and up to P2P_CAP tests that passed before
  test_patch, patch   the task's test patch and the gold (fix) patch

  uv run python experiments/healbench/swe_rows.py --dataset ~/HealGuard/datasets/healbench.jsonl \
      --probe results/healbench/swe_probe.jsonl --out results/healbench/swe_rows.jsonl
"""
import argparse
import hashlib
import json
import os
import sys

P2P_CAP = 300


def key_of(instance_id):
    return hashlib.sha1(instance_id.encode()).hexdigest()[:12]


def build(dataset_rows, probe_rows):
    probe = {r["instance_id"]: r for r in probe_rows if r.get("python")}
    rows, missing = [], []
    for r in dataset_rows:
        if r["source_dataset"] == "R2E-Gym-Lite":
            continue
        p = probe.get(r["instance_id"])
        if not p:
            missing.append(r["instance_id"])
            continue
        p2p = json.loads(r["pass_to_pass"])
        rows.append(dict(
            commit_hash=key_of(r["instance_id"]), instance_id=r["instance_id"], swe=True,
            repo_name=r["repo"].split("/")[-1], source=r["source_dataset"],
            docker_image=p["image"], workdir=p["dir"], python_bin=p["py"], python=p["python"],
            base_commit=r["base_commit"], test_name=r["test_name"], error_type=r["error_type"],
            f2p=json.loads(r["fail_to_pass"]), p2p=p2p[:P2P_CAP], p2p_total=len(p2p),
            test_patch=r["test_patch"], patch=r["patch"]))
    return rows, missing


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--probe", default="results/healbench/swe_probe.jsonl")
    ap.add_argument("--out", default="results/healbench/swe_rows.jsonl")
    a = ap.parse_args(argv)
    load = lambda p: [json.loads(l) for l in open(os.path.expanduser(p), encoding="utf-8") if l.strip()]  # noqa: E731
    probe_rows = {}
    for r in load(a.probe):                              # later lines win
        probe_rows[r["instance_id"]] = r
    rows, missing = build(load(a.dataset), probe_rows.values())
    keys = [r["commit_hash"] for r in rows]
    assert len(keys) == len(set(keys)), "key collision"
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("%d tasks written to %s" % (len(rows), a.out))
    if missing:
        print("not probed (left out): %d: %s" % (len(missing), ", ".join(m[-30:] for m in missing[:5])))
    return 0


if __name__ == "__main__":
    sys.exit(main())