"""RQ2 of the proposal on the HealBench tasks: how often do failed plain healing attempts leave residual
IN-PROCESS state? ("residual-state rate ... measured on the HealBench runs", proposal section 7.)

The final runs recorded only external residue (files, processes, network): the pytest plugin did not switch the
residual-state meter on. This experiment reruns plain healing with the meter on (setting `plain+meter`,
TXH_HEAL_METER=1) and REPLAYS the repairs that plain recorded in the final runs (results/r2e/ledgers), so the
attempts are the same repairs at the same crashes; no model is asked.

Task set (fixed before running by `select`, written to experiments/residue/rq2_tasks.json):
  every (task, run) of the final replay runs (R2E and SWE, Python 3.9+ and 3.8) whose plain row has at least one
  attempt that was not committed. Only a failed attempt can leave residue (a committed repair is meant to change
  state). Python 3.7 is not included: it was run before the ledger existed, so its repairs cannot be replayed.

Measured per failed attempt (from the heal log):
  residue        names the meter finds changed between the snapshots before and after the attempt
  meter_noise    names that differ between two snapshots taken BEFORE the repair (the meter's own false
                 positives, e.g. values that pickle differently without being changed)
  net residue    residue minus meter_noise: what is counted
  external       files written, processes started, network contacts by the failed attempt
A check that the meter did not change the run: the statuses and the test outcome are compared with the final plain
row of the same task and run.

usage:
  uv run --with datasets python experiments/residue/run_meter.py select       # writes the task list (commit it)
  uv run --with datasets python experiments/residue/run_meter.py run [--workdir ~/r2e_work_meter]
  uv run python experiments/residue/run_meter.py summary                       # results/rq2_meter/summary.md
"""
import argparse, collections, json, os, shutil, sys, time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
R2E = os.path.join(ROOT, "results", "r2e")
TASKS = os.path.join(HERE, "rq2_tasks.json")
RESULTS = os.path.join(ROOT, "results", "rq2_meter")
FILES = [("final_py39", "R2E 3.9+"), ("final_py38", "R2E 3.8"), ("final_swe_py39", "SWE 3.9+"),
         ("final_swe_py38", "SWE 3.8")]
SCANS = [os.path.join(R2E, "scan_healbench.jsonl"), os.path.join(R2E, "scan_healbench_swe.jsonl")]
SETTING = "plain+meter"


def load(path):
    return [json.loads(x) for x in open(path) if x.strip()]


def failed_attempts(statuses):
    return sum(v for k, v in (statuses or {}).items() if k != "COMMITTED")


def select():
    sel = []
    for f, tier in FILES:
        for r in load(os.path.join(R2E, f + ".jsonl")):
            if r["setting"] == "plain" and failed_attempts(r.get("statuses")):
                commit = r["commit"][:12]
                ledger = os.path.join(R2E, "ledgers", f"{commit}_r{r['run']}.jsonl")
                if not os.path.exists(ledger):
                    raise SystemExit(f"no ledger for {commit} run {r['run']}")
                sel.append(dict(tier=tier, repo=r["repo"], commit=commit, run=int(r["run"]), source=f + ".jsonl",
                                plain_outcome=r["outcome"], plain_statuses=r["statuses"]))
    doc = dict(rule="every (task, run) of the final replay runs (R2E and SWE, 3.9+ and 3.8) whose plain row has at "
                    "least one attempt that was not committed; 3.7 excluded (no ledger)",
               runs=sorted(sel, key=lambda d: (d["tier"], d["repo"], d["commit"], d["run"])))
    with open(TASKS, "w") as f:
        json.dump(doc, f, indent=1)
    print(f"{len(sel)} runs in {len({d['commit'] for d in sel})} tasks, "
          f"{sum(failed_attempts(d['plain_statuses']) for d in sel)} failed attempts -> {TASKS}")


def attempts(heal_path):
    out = []
    if os.path.exists(heal_path):
        for line in open(heal_path):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("status") not in ("SKIPPED", "NO_PROPOSAL"):
                out.append(d)
    return out


def measure(att):
    """Per failed attempt: net residue (residue minus noise) and external residue (not the tool's own log)."""
    rows = []
    for d in att:
        if d["status"] == "COMMITTED":
            continue
        noise = set(d.get("meter_noise") or [])
        res = list(d.get("residue") or [])
        rows.append(dict(status=d["status"], site=f"{os.path.basename(d['file'])}:{d['line']}",
                         residue=res, noise=sorted(noise), net=[x for x in res if x not in noise],
                         external=[e for e in d.get("external_residue") or [] if "/out/" not in str(e)],
                         measured=d.get("meter_noise") is not None, code=(d.get("code") or "")[:200]))
    return rows


def run(a):
    sys.path.insert(0, os.path.join(ROOT, "experiments", "r2e"))
    import run_r2e as R
    cv = R.code_version()
    if cv["dirty_src"] and not a.allow_dirty:
        raise SystemExit("src/ has uncommitted changes; commit first or pass --allow-dirty")
    sel = json.load(open(TASKS))["runs"]
    scan = {}
    for p in SCANS:
        for d in load(p):
            scan[d["commit"][:12]] = d
    os.makedirs(os.path.join(RESULTS, "runs"), exist_ok=True)
    rows_path = os.path.join(RESULTS, "rows.jsonl")
    done = {(d["commit"], d["run"]) for d in load(rows_path)} if os.path.exists(rows_path) else set()
    workdir = os.path.abspath(os.path.expanduser(a.workdir))
    print("code version:", cv, flush=True)
    for t in sel:
        if (t["commit"], t["run"]) in done or (a.only and not t["commit"].startswith(a.only)):
            continue
        row = R.load_row(t["commit"])
        args = SimpleNamespace(workdir=workdir, cache_dir=os.path.join(R2E, "..", "llm_cache_r2e"),
                               run_id=str(t["run"]), max_calls=5, timeout=a.timeout, no_guard=False,
                               pool_threads=False, temperature=None, repair_replay=False,
                               ledger_dir=os.path.join(R2E, "ledgers"))
        text, code, _, out, secs = R.run_container(row, SETTING, args, scan[t["commit"]]["sites"])
        outcome, counts, _ = R.judge(row, text, code)
        att = attempts(os.path.join(out, "heal.jsonl"))
        keep = os.path.join(RESULTS, "runs", f"{t['commit']}_r{t['run']}.jsonl")
        with open(keep, "w") as f:                                  # attempts only (no SKIPPED lines)
            for d in att:
                f.write(json.dumps(d) + "\n")
        for n in ("stats.json",):
            if os.path.exists(os.path.join(out, n)):
                shutil.copy(os.path.join(out, n), keep.replace(".jsonl", "_" + n))
        stats = {}
        if os.path.exists(os.path.join(out, "stats.json")):
            stats = json.load(open(os.path.join(out, "stats.json")))
        statuses = dict(collections.Counter(d["status"] for d in att))
        failed = measure(att)
        rec = dict(t, time=time.strftime("%Y-%m-%d %H:%M:%S"),
                   outcome=outcome, counts=counts, seconds=secs, statuses=statuses, code=cv,
                   replay=dict(hits=stats.get("replay_hits"), misses=stats.get("replay_misses")),
                   same_as_final=(statuses == t["plain_statuses"] and outcome == t["plain_outcome"]),
                   failed=len(failed), measured=sum(x["measured"] for x in failed),
                   with_net_residue=sum(bool(x["net"]) for x in failed),
                   with_noise=sum(bool(x["noise"]) for x in failed),
                   with_external=sum(bool(x["external"]) for x in failed), attempts_failed=failed)
        if outcome == "ERROR":
            rec["detail"] = text.strip()[-300:].replace("\n", " | ")
        with open(rows_path, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"{t['tier']:9s} {t['repo']:11s} {t['commit']} r{t['run']} {outcome:8s} failed={rec['failed']} "
              f"net residue={rec['with_net_residue']} noise={rec['with_noise']} external={rec['with_external']} "
              f"same as final={rec['same_as_final']}", flush=True)
    summary()


def wilson_free_ci(k, n):
    """Exact (Clopper-Pearson) 95% interval, in percent, by bisection (no scipy)."""
    from math import comb

    def cdf(kk, p):
        return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(kk + 1))

    def solve(f):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if f(m) else (lo, m)
        return lo
    if n == 0:
        return (0, 100)
    up = 1.0 if k == n else solve(lambda p: cdf(k, p) > 0.025)
    low = 0.0 if k == 0 else solve(lambda p: 1 - cdf(k - 1, p) < 0.025)
    return round(low * 100), round(up * 100)


def summary():
    rows_path = os.path.join(RESULTS, "rows.jsonl")
    if not os.path.exists(rows_path):
        print("no rows yet")
        return
    rows = load(rows_path)
    L = ["# RQ2: residual in-process state of failed plain healing attempts (HealBench, replayed repairs)", "",
         "Plain healing with the residual-state meter (`plain+meter`), replaying the repairs plain recorded in the "
         "final runs. Counted per failed attempt: net residue = names the meter finds changed by the attempt, minus "
         "names that also differ between two snapshots taken before the repair (meter noise).", "",
         "| tier | runs | tasks | failed attempts | measured | with net residue (95% CI) | with meter noise | "
         "with external residue | runs identical to the final plain run |", "|---|---|---|---|---|---|---|---|---|"]
    tot = collections.Counter()
    for tier in [t for _, t in FILES]:
        rs = [r for r in rows if r["tier"] == tier]
        if not rs:
            continue
        c = collections.Counter()
        for r in rs:
            c.update(failed=r["failed"], measured=r["measured"], net=r["with_net_residue"], noise=r["with_noise"],
                     ext=r["with_external"], same=r["same_as_final"])
        tot.update(c)
        tot["runs"] += len(rs)
        lo, hi = wilson_free_ci(c["net"], c["measured"])
        L.append(f"| {tier} | {len(rs)} | {len({r['commit'] for r in rs})} | {c['failed']} | {c['measured']} | "
                 f"{c['net']} [{lo}, {hi}] | {c['noise']} | {c['ext']} | {c['same']} of {len(rs)} |")
    lo, hi = wilson_free_ci(tot["net"], tot["measured"])
    L.append(f"| **all** | {tot['runs']} | {len({r['commit'] for r in rows})} | {tot['failed']} | {tot['measured']} | "
             f"**{tot['net']}** [{lo}, {hi}] | {tot['noise']} | {tot['ext']} | {tot['same']} of {tot['runs']} |")
    L += ["", "## Failed attempts with net residue", ""]
    for r in rows:
        for x in r["attempts_failed"]:
            if x["net"]:
                L.append(f"- {r['tier']} {r['repo']} `{r['commit']}` r{r['run']} {x['site']} ({x['status']}): "
                         f"{', '.join(x['net'][:8])}{' ...' if len(x['net']) > 8 else ''}")
    noisy = [(r, x) for r in rows for x in r["attempts_failed"] if x["noise"]]
    if noisy:
        L += ["", "## Meter noise (names that changed without a repair; not counted)", ""]
        for r, x in noisy[:30]:
            L.append(f"- `{r['commit']}` r{r['run']} {x['site']}: {', '.join(x['noise'][:6])}")
    diff = [r for r in rows if not r["same_as_final"]]
    if diff:
        L += ["", "## Runs that differ from the final plain run (statuses or outcome)", ""]
        for r in diff:
            L.append(f"- {r['tier']} `{r['commit']}` r{r['run']}: now {r['outcome']} {r['statuses']}, final "
                     f"{r['plain_outcome']} {r['plain_statuses']}; replay {r.get('replay')}")
    text = "\n".join(L)
    print(text)
    with open(os.path.join(RESULTS, "summary.md"), "w") as f:
        f.write(text + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("select", "run", "summary"))
    ap.add_argument("--workdir", default=os.path.expanduser("~/r2e_work_meter"))
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--only", help="only commits starting with this prefix (pilot)")
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--results", help="output folder (default results/rq2_meter; use another one for a pilot)")
    a = ap.parse_args()
    global RESULTS
    if a.results:
        RESULTS = os.path.abspath(a.results)
    if a.cmd == "select":
        select()
    elif a.cmd == "run":
        run(a)
    else:
        summary()


if __name__ == "__main__":
    main()
