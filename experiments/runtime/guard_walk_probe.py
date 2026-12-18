"""How long does the guard's state walk take, and does it hit its node limit?

The value-matching guard (src/transactional_runtime_healing/taint.py) collects the strings reachable from the
crash frame's globals and the locals of the instrumented callers (`leaves`, breadth first, depth limit 8,
node limit 200,000), once before and once after a repair. This probe times exactly that function on the
namespaces of real library modules plus a few typical local objects, in the Python of this environment. It does
not run a repair and does not touch src/. It checks the explanation for the guard's share of the overhead:
the walk grows with the size of the program state and is bounded by the node limit.

usage: uv run python experiments/runtime/guard_walk_probe.py [--repeat 5]
"""
import argparse, importlib, statistics as st, sys, time

from transactional_runtime_healing import taint

CASES = [
    ("module globals: json", ["json"], None),
    ("module globals: scrapy-like small (http.client)", ["http.client"], None),
    ("module globals: numpy.core.numeric", ["numpy._core.numeric", "numpy.core.numeric"], None),
    ("module globals: pandas.core.generic", ["pandas.core.generic"], None),
    ("module globals: pandas.core.frame", ["pandas.core.frame"], None),
    ("module globals: matplotlib.pyplot", ["matplotlib.pyplot"], None),
    ("module globals: astropy.table.table", ["astropy.table.table"], None),
    ("pandas generic + a 1,000-row DataFrame local", ["pandas.core.generic"], "df1000"),
    ("pandas generic + a 100,000-row DataFrame local", ["pandas.core.generic"], "df100000"),
    ("pandas generic + object-dtype DataFrame (10,000 strings)", ["pandas.core.generic"], "dfstr"),
]


def locals_for(kind):
    if not kind:
        return []
    import pandas as pd
    if kind.startswith("df") and kind[2:].isdigit():
        n = int(kind[2:])
        return [{"self": pd.DataFrame({"a": range(n), "b": [float(i) for i in range(n)]})}]
    if kind == "dfstr":
        return [{"self": pd.DataFrame({"s": [f"value-{i}" for i in range(10000)]})}]
    return []


def run(roots, repeat):
    times, truncated = [], False
    for _ in range(repeat):
        stats = {}
        t0 = time.perf_counter()
        out = taint.leaves(roots, 4, stats)
        times.append(time.perf_counter() - t0)
        truncated = bool(stats.get("truncated"))
    return st.median(times), len(out), truncated


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=5)
    a = ap.parse_args()
    print(f"python {sys.version.split()[0]}; node limit {taint._MAX_NODES}, depth limit {taint._MAX_DEPTH}\n")
    print(f"{'case':58s} {'walk ms (median)':>17s} {'strings found':>14s} {'hit limit':>10s}")
    for name, mods, local in CASES:
        mod = None
        for m in mods:
            try:
                mod = importlib.import_module(m); break
            except Exception:
                continue
        if mod is None:
            print(f"{name:58s} {'(module not installed)':>43s}")
            continue
        roots = [vars(mod)] + locals_for(local)
        t, n, trunc = run(roots, a.repeat)
        print(f"{name:58s} {t * 1000:17.1f} {n:14d} {str(trunc):>10s}")


if __name__ == "__main__":
    main()