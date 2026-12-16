"""Host side, no HealGuard code. For the chosen repos: find the tasks whose plain run has a
committed repair, copy each task's source out of OUR image, convert the repairs of the plain run.

usage: batch_prepare.py --work ~/hg_work --runs ~/r2e_work_final --group scrapy,tornado,aiohttp
Writes <work>/ids_<name>.txt (one HealGuard instance id per line), <work>/raw/<dir>/ (source),
<work>/converted/<instance id>/ (result folder). Uses the first plain run (<commit12>_plain) only.
"""
import argparse, json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from convert_run import convert


def sh(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr.strip()[-400:]}")
    return r.stdout.strip()


def prepare_source(work, task, commit12):
    d = os.path.join(work, "raw", f"{task['repo']}___base-{commit12}___src-hg{commit12[:6]}")
    meta = os.path.join(d, "metadata.json")
    if os.path.isfile(meta):
        return d, "reused"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "repo"))
    c = sh("docker", "create", task["image"], "true")
    try:
        sh("docker", "cp", f"{c}:/testbed/.", os.path.join(d, "repo"))
    finally:
        sh("docker", "rm", c)
    shutil.rmtree(os.path.join(d, "repo", ".venv"), ignore_errors=True)   # our test environment, not source
    n_py = sum(f.endswith(".py") for _, _, fs in os.walk(os.path.join(d, "repo")) for f in fs)
    if n_py < 10:                                     # an incomplete copy must not be analysed
        shutil.rmtree(d, ignore_errors=True)
        raise RuntimeError(f"copied source has only {n_py} python files")
    try:
        head = sh("git", "-C", os.path.join(d, "repo"), "rev-parse", "HEAD")
        status = "verified_modified" if head == task["base_commit"] else "commit_mismatch_modified"
    except RuntimeError:                              # image without a .git folder: source files are what matters
        head, status = "unknown", "no_git_modified"
    json.dump(dict(repository=task["repo"], expected_commit=task["base_commit"], verified_commit=head,
                   source_status=status, source_id=f"hg{commit12[:6]}", source_path="repo",
                   docker_image=task["image"], docker_workdir="/testbed"), open(meta, "w"))
    return d, status


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--group", required=True, help="comma-separated repo names")
    p.add_argument("--name", help="name of the ids file (default: the group)")
    p.add_argument("--max-tasks", type=int, default=0, help="0 = all (taken in sorted commit order)")
    a = p.parse_args()
    work, runs = os.path.expanduser(a.work), os.path.expanduser(a.runs)
    tasks = json.load(open(os.path.join(HERE, "tasks.json")))
    repos = set(a.group.split(","))
    chosen = []
    for commit12 in sorted(tasks):
        t = tasks[commit12]
        log = os.path.join(runs, f"{commit12}_plain", "out", "heal.jsonl")
        if t["repo"] not in repos or not os.path.isfile(log):
            continue
        recs = [json.loads(l) for l in open(log) if l.strip()]
        if any(r.get("status") == "COMMITTED" and r.get("code") for r in recs):
            chosen.append((commit12, t, log))
    if a.max_tasks:
        chosen = chosen[:a.max_tasks]
    ids = []
    skipped = []
    for commit12, t, log in chosen:
        try:
            d, st = prepare_source(work, t, commit12)
        except RuntimeError as e:          # one broken image must not stop the batch
            print(f"{t['repo']:8} {commit12} SKIPPED: {e}", flush=True)
            skipped.append(commit12)
            continue
        stats = convert(log, os.path.join(work, "converted", t["instance_id"]), t["instance_id"])
        ids.append(t["instance_id"])
        print(f"{t['repo']:8} {commit12} source {st:24} repairs {stats['committed']}/{stats['attempts']}", flush=True)
    name = a.name or a.group.replace(",", "_")
    open(os.path.join(work, f"ids_{name}.txt"), "w").write("\n".join(ids) + "\n")
    print(f"{len(ids)} tasks -> {work}/ids_{name}.txt; skipped {len(skipped)}: {skipped}")


if __name__ == "__main__":
    main()