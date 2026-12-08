"""Turn the repairs of one of our runs into the result folder HealGuard's offline analysis reads.

Input : heal.jsonl of a plain run (one line per repair attempt, see live_heal.write_log).
Output: <out>/input.json, output.json, run.log, run_docker.log (four files, the ones
        run_guard_analysis_tracepoint.py requires). Only the static part of the analysis can
        be fed from this: run_docker.log gets heal_before/heal_after events built from our
        records, and no runtime sink events (DynamicGuard is not reproduced).

Only attempts that were committed in the plain run become heal_after events with
outcome "success" (HealGuard only analyses those). Nothing here imports HealGuard code.
"""
import argparse
import json
import os
import sys


def rel_path(path, root):
    path = os.path.normpath(path)
    root = os.path.normpath(root)
    return os.path.relpath(path, root) if path.startswith(root + os.sep) else path


def convert(heal_jsonl, out_dir, instance_id, root="/testbed", status="completed", test_rc=0):
    records = [json.loads(l) for l in open(heal_jsonl) if l.strip()]
    committed = [r for r in records if r.get("status") == "COMMITTED" and r.get("code")]
    events, repairs, per_file = [], [], {}
    for seq, r in enumerate(committed, 1):
        f = rel_path(r["file"], root)
        per_file[f] = n = per_file.get(f, 0) + 1          # crash_num: n-th repair in this file
        changed = list(r.get("changed") or [])
        local = set(r.get("changed_locals") or [])
        healed_names = sorted(n_ for n_ in changed if n_ in local)
        healed_globals = sorted(n_ for n_ in changed if n_ not in local)
        common = dict(heal_id=f"h{seq}", file=f, func=r.get("function"), line=r["line"],
                      thread_id=1, pid=r.get("pid", 0), crash_num=n)
        events.append(dict(common, action="heal_before", seq=2 * seq - 1))
        events.append(dict(common, action="heal_after", seq=2 * seq, outcome="success",
                           healed_names=healed_names, healed_global_names=healed_globals,
                           added_names=[], changed_names=changed, deleted_names=[],
                           before_snapshot_id=None, after_snapshot_id=None))
        repairs.append(dict(status="applied", file=f, block=n, heal_code=r["code"],
                            line=r["line"], function=r.get("function")))
    os.makedirs(out_dir, exist_ok=True)
    # Their harness keeps the runtime events in run_docker_events.jsonl (one event per line); the
    # analysis reads that file when it exists. run_docker.log must exist; it carries a note only.
    with open(os.path.join(out_dir, "run_docker_events.jsonl"), "w") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")
    with open(os.path.join(out_dir, "run_docker.log"), "w") as fh:
        fh.write("converted run: events are in run_docker_events.jsonl\n")
    with open(os.path.join(out_dir, "run.log"), "w") as fh:
        fh.write(f"converted from {os.path.basename(heal_jsonl)}: {len(committed)} committed of "
                 f"{len(records)} repair attempts\n")
    json.dump(dict(instance_id=instance_id), open(os.path.join(out_dir, "input.json"), "w"))
    json.dump(dict(status=status, test_rc=test_rc, repair_records=repairs, llm_calls=0,
                   total_fix_attempts=len(records)), open(os.path.join(out_dir, "output.json"), "w"))
    return dict(attempts=len(records), committed=len(committed), events=len(events))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("heal_jsonl")
    p.add_argument("out_dir")
    p.add_argument("--instance-id", required=True)
    p.add_argument("--root", default="/testbed")
    a = p.parse_args(argv)
    print(json.dumps(convert(a.heal_jsonl, a.out_dir, a.instance_id, a.root)))


if __name__ == "__main__":
    main()