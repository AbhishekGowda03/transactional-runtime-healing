"""Where the time of a repair attempt goes (replay runs: every setting executes the same repair attempts).

attempt_seconds[i] of a run is the time from the start of attempt i to its verdict (the model's response
time is not included). The settings replay the same recorded repairs, so attempt i of plain, plain+guard,
fork-only and full is the same repair at the same crash, and the differences are paired:
  fork + trial + validation (+ effect blocking)  = fork-only - plain
  guard (value matching, no fork)                = plain+guard - plain
  rest of full (file journal, rule evaluation,
  post-commit watch, interaction)                = full - plain - (fork-only - plain) - (plain+guard - plain)
The means of these differences add up exactly; medians and tails do not, so tails are reported per setting
and per repository. Runs whose attempt counts differ between settings are skipped and counted.

usage: timing_breakdown.py --file results/r2e/final_py39.jsonl [--file ...] [--out report.md]
"""
import argparse, collections, json, statistics as st

S = ("plain", "plain+guard", "fork-only", "full")


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def dist(xs):
    return dict(n=len(xs), median=st.median(xs), mean=st.mean(xs), p90=pct(xs, .9), p99=pct(xs, .99), max=max(xs))


def collect(paths):
    by = collections.defaultdict(dict)
    for p in paths:
        for l in open(p):
            if l.strip():
                r = json.loads(l)
                if r["setting"] in S:
                    by[(p, r["commit"], r["run"])][r["setting"]] = r
    runs, skipped = [], 0
    for k, v in by.items():
        if not all(s in v for s in S):
            skipped += 1; continue
        L = {s: v[s].get("attempt_seconds") or [] for s in S}
        if len({len(x) for x in L.values()}) != 1:
            skipped += 1; continue
        if L["plain"]:
            runs.append((k[1], v["full"]["repo"], L))
    return runs, skipped


def analyse(runs):
    att = []                                   # one dict per attempt: repo, task, per-setting seconds
    for commit, repo, L in runs:
        for i in range(len(L["plain"])):
            att.append(dict(repo=repo, task=commit, **{s: L[s][i] for s in S}))
    out = {"attempts": len(att), "dist": {s: dist([a[s] for a in att]) for s in S}}
    comp = lambda a: dict(fork=a["fork-only"] - a["plain"], guard=a["plain+guard"] - a["plain"],
                          total=a["full"] - a["plain"])
    for a in att:
        c = comp(a); a.update(c, rest=c["total"] - c["fork"] - c["guard"])
    out["mean"] = {k: st.mean(a[k] for a in att) for k in ("fork", "guard", "rest", "total")}
    out["median"] = {k: st.median(a[k] for a in att) for k in ("fork", "guard", "rest", "total")}
    cut = pct([a["full"] for a in att], .9)
    tail = [a for a in att if a["full"] >= cut]
    out["tail"] = dict(n=len(tail), cut=cut, share={k: sum(a[k] for a in tail) / sum(a["total"] for a in tail)
                                                    for k in ("fork", "guard", "rest")},
                       repos=collections.Counter(a["repo"] for a in tail).most_common())
    per = collections.defaultdict(list)
    for a in att:
        per[a["repo"]].append(a)
    out["repos"] = {r: dict(n=len(x), full_median=st.median(a["full"] for a in x), full_mean=st.mean(a["full"] for a in x),
                            full_max=max(a["full"] for a in x), fork=st.mean(a["fork"] for a in x),
                            guard=st.mean(a["guard"] for a in x), rest=st.mean(a["rest"] for a in x),
                            tasks=len({a["task"] for a in x})) for r, x in sorted(per.items())}
    return out


def ms(x):
    return f"{x * 1000:.1f}"


def render(o, skipped):
    L = [f"{o['attempts']} paired repair attempts ({skipped} runs skipped: attempt counts differ between settings). Times in ms.", "",
         "### time per attempt, by setting", "", "| setting | attempts | median | mean | p90 | p99 | max |", "|---|---|---|---|---|---|---|"]
    for s, d in o["dist"].items():
        L.append(f"| {s} | {d['n']} | {ms(d['median'])} | {ms(d['mean'])} | {ms(d['p90'])} | {ms(d['p99'])} | {ms(d['max'])} |")
    m, md = o["mean"], o["median"]
    L += ["", "### what full adds over plain (paired differences, same attempts)", "", "| part | mean | median | share of the mean |", "|---|---|---|---|"]
    for k, name in (("fork", "fork + trial + validation + effect blocking (fork-only - plain)"),
                    ("guard", "value-matching guard (plain+guard - plain)"),
                    ("rest", "rest: file journal, rules, post-commit watch, interaction"), ("total", "full - plain")):
        L.append(f"| {name} | {ms(m[k])} | {ms(md[k])} | {m[k] / m['total']:.0%} |")
    t = o["tail"]
    L += ["", f"### slowest 10% of full attempts (>= {ms(t['cut'])} ms, {t['n']} attempts)", "",
          "share of their added time: " + ", ".join(f"{k} {v:.0%}" for k, v in t["share"].items()),
          "repositories: " + ", ".join(f"{r} {n}" for r, n in t["repos"]), "",
          "### by repository", "", "| repository | tasks | attempts | full median | full mean | full max | fork (mean) | guard (mean) | rest (mean) |", "|---|---|---|---|---|---|---|---|---|"]
    for r, d in o["repos"].items():
        L.append(f"| {r} | {d['tasks']} | {d['n']} | {ms(d['full_median'])} | {ms(d['full_mean'])} | {ms(d['full_max'])} | {ms(d['fork'])} | {ms(d['guard'])} | {ms(d['rest'])} |")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    runs, skipped = collect(a.file)
    text = render(analyse(runs), skipped)
    print(text)
    if a.out:
        open(a.out, "w").write(text + "\n")


if __name__ == "__main__":
    main()