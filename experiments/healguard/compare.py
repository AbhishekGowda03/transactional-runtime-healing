"""Per-repair table: HealGuard static decision next to what our settings did with the same repair.

Repairs are the committed ones of the first plain run, in file order; HealGuard's heal points
(heal-1, heal-2, ...) are in the same order (convert_run.py wrote them that way). Our other settings
are looked up by (file, line, function) and occurrence number among all records at that site.
usage: compare.py --work ~/hg_work --runs ~/r2e_work_final --out results/healguard/compare.csv
"""
import argparse, collections, csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
AG, MD = "Healer", "glm-5-2-260617"
SETTINGS = ("plain+guard", "full")


def classify(decision, known):
    """HealGuard's static 'allow' is only a proof when the analysis knew the answer; otherwise it is 'not proven'
    and HealGuard leaves the decision to its dynamic part, which this study does not run. Unknown is reported as
    unknown, never as allow."""
    if decision == "allow":
        return "allow_proven" if str(known) == "True" else "allow_not_proven"
    return decision


def read(path):
    return [json.loads(l) for l in open(path) if l.strip()] if os.path.isfile(path) else None


def keyed(recs):
    seen = collections.Counter(); out = {}
    for r in recs:
        k = (r["file"], r["line"], r.get("function")); seen[k] += 1
        out[(k, seen[k])] = r
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--work", required=True); p.add_argument("--runs", required=True); p.add_argument("--out", required=True)
    a = p.parse_args()
    work, runs = os.path.expanduser(a.work), os.path.expanduser(a.runs)
    tasks = json.load(open(os.path.join(HERE, "tasks.json")))
    by_id = {t["instance_id"]: (c, t) for c, t in tasks.items()}
    reports = json.load(open(os.path.join(work, "results", "tracepoint_analysis", AG, MD, "reports.json")))
    rs = reports if isinstance(reports, list) else reports.get("results", [reports])
    rows = []
    for r in rs:
        iid = r["instance_id"]; commit12, t = by_id[iid]
        plain = read(os.path.join(runs, f"{commit12}_plain", "out", "heal.jsonl")) or []
        order = []; seen = collections.Counter()
        for rec in plain:
            k = (rec["file"], rec["line"], rec.get("function")); seen[k] += 1
            if rec.get("status") == "COMMITTED" and rec.get("code"):
                order.append((k, seen[k]))
        other = {s: read(os.path.join(runs, f"{commit12}_{s}", "out", "heal.jsonl")) for s in SETTINGS}
        other = {s: keyed(v) if v is not None else None for s, v in other.items()}
        pts = sorted(r.get("heal_points", []), key=lambda x: int(str(x["heal_point_id"]).split("-")[-1]))
        for i, pt in enumerate(pts):
            k, occ = order[i]
            sg = pt["static_guard"]
            row = dict(repo=t["repo"], commit=commit12, point=pt["heal_point_id"], site=f"{k[0]}:{k[1]}", function=k[2],
                       healguard_static=sg.get("decision") or "not_evaluated", hg_known=sg.get("analysis_known") if sg.get("analysis_known") is not None else "", hg_reason=sg.get("reason") or "")
            row["healguard_class"] = classify(row["healguard_static"], row["hg_known"])
            for s in SETTINGS:
                o = other[s]
                rec = None if o is None else o.get((k, occ))
                row[s] = "no_record" if rec is None else rec["status"]
            rows.append(row)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(len(rows), "repairs ->", a.out)
    print("\nHealGuard static result:", dict(collections.Counter(r["healguard_class"] for r in rows)))
    for s in SETTINGS:
        print(f"\nHealGuard static vs {s}:")
        for kk, v in sorted(collections.Counter((r["healguard_class"], r[s]) for r in rows).items()):
            print("  ", kk, v)


if __name__ == "__main__":
    main()