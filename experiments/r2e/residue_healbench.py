"""RQ2 on the HealBench tasks: how often failed plain healing attempts left residual state (final replay runs).

Reads the heal logs of the final runs (<work>/<commit12>_<setting>[_r<k>]/out/heal.jsonl, not in git) and counts,
per tier and setting, the repair attempts that were not committed and what they left behind:
  external residue   files written, processes started, network contacts carried out by the failed attempt
                     (`external_residue` in the plain log; the live settings block or undo them)
  in-process residue `residue` in the log. It is only filled when the residual-state meter is switched on, and
                     the pytest plugin never switches it on in repository runs, so on HealBench it is NOT MEASURED;
                     the column is printed to make that visible, not as a result.
Also counted for the fork settings: rejected attempts whose file changes the journal undid, and failed undos.

Writes of the tool's own log (paths under /out/) are not effects of a repair and are ignored. The 12 tasks of the
injected-failure experiment are left out: those runs reused the same work folders, so their logs are not the
natural repairs.

usage: residue_healbench.py [--work ~/r2e_work_final] [--out results/r2e/residue_healbench.md]
"""
import argparse, collections, glob, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FILES = [("final_py39", "R2E 3.9+"), ("final_py38", "R2E 3.8"), ("final_swe_py39", "SWE 3.9+"),
         ("final_swe_py38", "SWE 3.8")]
SETTINGS = ("plain", "plain+guard", "fork-only", "full")
INJECTED = {"a87031f25e4f", "0511c494a2d8", "2451b420d7bd", "a317995665c5", "c7325d7e7e77", "d6aea32f27df",
            "1809f46e0b44", "304cf484aaba", "b8ec793898c9", "3daf473686aa", "ff3aec661355", "13c02a3629a7"}


def own_log(e):
    return "/out/" in str(e)


def parse_dir(name):
    commit, rest = name.split("_", 1)
    head, _, tail = rest.rpartition("_r")
    return commit, (head if head and tail.isdigit() else rest)


def count(work, tier_of):
    agg = collections.defaultdict(collections.Counter)
    for path in sorted(glob.glob(os.path.join(work, "*", "out", "heal.jsonl"))):
        commit, setting = parse_dir(path.split(os.sep)[-3])
        if commit in INJECTED or setting not in SETTINGS or commit not in tier_of:
            continue
        a = agg[(tier_of[commit], setting)]
        a["runs"] += 1
        a["tasks:" + commit] = 1
        with open(path) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r["status"] in ("SKIPPED", "NO_PROPOSAL"):
                    continue
                a["attempts"] += 1
                if r["status"] == "COMMITTED":
                    continue
                a["failed"] += 1
                if [e for e in r.get("external_residue") or [] if not own_log(e)]:
                    a["external"] += 1
                if r.get("residue"):
                    a["inprocess"] += 1
                if r.get("fs_undone"):
                    a["undone"] += 1
                if r.get("fs_undo_failed"):
                    a["undo_failed"] += 1
    return agg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=os.path.expanduser("~/r2e_work_final"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "r2e", "residue_healbench.md"))
    a = ap.parse_args()
    tier_of = {}
    for f, t in FILES:
        for line in open(os.path.join(ROOT, "results", "r2e", f + ".jsonl")):
            if line.strip():
                tier_of[json.loads(line)["commit"][:12]] = t
    agg = count(os.path.expanduser(a.work), tier_of)
    L = ["Residual state of failed repair attempts, HealBench final replay runs (natural repairs; the 12 "
         "injected-failure tasks are left out). In-process residue is not measured in repository runs "
         "(the meter is off), so that column is n/a.", "",
         "| tier | setting | tasks | runs | attempts | failed or rejected | left external residue | "
         "in-process residue | file changes undone | undo failed |", "|---|---|---|---|---|---|---|---|---|---|"]
    tot = collections.Counter()
    for _, t in FILES:
        for s in SETTINGS:
            c = agg.get((t, s))
            if not c:
                continue
            tasks = sum(1 for k in c if k.startswith("tasks:"))
            L.append(f"| {t} | {s} | {tasks} | {c['runs']} | {c['attempts']} | {c['failed']} | {c['external']} | "
                     f"n/a | {c['undone']} | {c['undo_failed']} |")
            if s == "plain":
                tot.update(failed=c["failed"], external=c["external"])
    L += ["", f"Plain, all tiers: {tot['failed']} failed attempts, {tot['external']} left external residue."]
    text = "\n".join(L)
    print(text)
    with open(a.out, "w") as f:
        f.write(text + "\n")


if __name__ == "__main__":
    main()
