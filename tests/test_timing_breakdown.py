import importlib.util, os, pytest

_p = os.path.join(os.path.dirname(__file__), "..", "experiments", "r2e", "timing_breakdown.py")
_s = importlib.util.spec_from_file_location("timing_breakdown", _p)
TB = importlib.util.module_from_spec(_s); _s.loader.exec_module(TB)


def runs_of(times):
    return [("t1", "pandas", {s: times[s] for s in TB.S})]


def test_components_add_up_exactly():
    t = {"plain": [0.001, 0.001], "plain+guard": [0.011, 0.021], "fork-only": [0.006, 0.006], "full": [0.016, 0.031]}
    o = TB.analyse(runs_of(t))
    m = o["mean"]
    assert m["fork"] == pytest.approx(0.005) and m["guard"] == pytest.approx(0.015)
    assert m["fork"] + m["guard"] + m["rest"] == pytest.approx(m["total"])
    assert m["total"] == pytest.approx(0.0225 + 0.0)  # mean of (0.015, 0.030)


def test_runs_with_different_attempt_counts_are_skipped(tmp_path):
    import json
    f = tmp_path / "r.jsonl"
    rows = []
    for s, a in (("plain", [0.1]), ("plain+guard", [0.1, 0.2]), ("fork-only", [0.1]), ("full", [0.1])):
        rows.append({"commit": "t", "repo": "x", "setting": s, "run": 1, "attempt_seconds": a})
    f.write_text("\n".join(json.dumps(r) for r in rows))
    runs, skipped = TB.collect([str(f)])
    assert runs == [] and skipped == 1