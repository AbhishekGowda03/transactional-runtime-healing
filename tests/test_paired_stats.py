import importlib.util, os, pytest

_p = os.path.join(os.path.dirname(__file__), "..", "experiments", "r2e", "paired_stats.py")
_s = importlib.util.spec_from_file_location("paired_stats", _p)
PS = importlib.util.module_from_spec(_s); _s.loader.exec_module(PS)


def row(commit, setting, run, outcome, p2p_failed=0, misses=0, requests=1):
    r = {"commit": commit, "setting": setting, "run": run, "outcome": outcome, "counts": {"P2P_FAILED": p2p_failed}}
    if setting != "gold":
        r["ledger"] = {"ledger_requests": requests, "replay_misses": misses}
    return r


def task(c, outcomes, p2p=None, misses=0):
    rows = [row(c, "gold", 1, "PASSED")]
    for s, outs in outcomes.items():
        for i, o in enumerate(outs, 1):
            rows.append(row(c, s, i, o, (p2p or {}).get(s, 0), misses if s != "plain" else 0))
    return rows


P, F = "PASSED", "FAILED"


def test_sign_test_exact():
    assert PS.sign_test(0, 0) == 1.0
    assert PS.sign_test(5, 0) == pytest.approx(0.0625)
    assert PS.sign_test(3, 3) == 1.0


def test_identical_settings_give_zero_difference():
    rows = task("a", {"plain": [P, P, F], "full": [P, P, F]}) + task("b", {"plain": [F] * 3, "full": [F] * 3})
    o = PS.analyse(rows)
    r = o["subsets"]["all tasks"]["full"]
    assert (r["better"], r["worse"], r["p"], r["diff"]) == (0, 0, 1.0, 0.0)
    assert r["passed_runs"] == 2 and r["runs"] == 6


def test_worse_task_is_counted_per_task_not_per_run():
    rows = task("a", {"plain": [P, P, P], "full": [F, F, F]}) + task("b", {"plain": [P, P, P], "full": [P, P, P]})
    r = PS.analyse(rows)["subsets"]["all tasks"]["full"]
    assert (r["better"], r["worse"]) == (0, 1) and r["diff"] == pytest.approx(-0.5)


def test_error_rows_are_refused():
    rows = task("a", {"plain": [P, P, P], "full": ["ERROR", P, P]})
    with pytest.raises(SystemExit):
        PS.analyse(rows)


def test_replay_misses_make_a_task_unpaired():
    rows = task("a", {"plain": [P] * 3, "full": [F] * 3}, misses=2) + task("b", {"plain": [P] * 3, "full": [P] * 3})
    o = PS.analyse(rows)
    assert o["unpaired"] == ["a"] and o["tasks_used"] == 1
    assert PS.analyse(rows, include_unpaired=True)["tasks_used"] == 2


def test_p2p_regression_counted_against_gold():
    rows = task("a", {"plain": [P] * 3, "full": [P] * 3}, p2p={"plain": 2, "full": 2})
    o = PS.analyse(rows)
    assert o["p2p"]["plain"]["runs"] == 3 and o["p2p"]["full"]["tasks"] == 1


def test_subset_of_tasks_with_a_repair_request():
    rows = task("a", {"plain": [F] * 3, "full": [F] * 3}) + [r for r in task("b", {"plain": [P] * 3, "full": [P] * 3})]
    for r in rows:
        if r["commit"] == "a" and "ledger" in r:
            r["ledger"]["ledger_requests"] = 0
    o = PS.analyse(rows)
    assert o["subsets"]["all tasks"]["full"]["tasks"] == 2
    assert o["subsets"]["tasks with a repair request"]["full"]["tasks"] == 1


def test_strict_pass_rate_counts_a_run_that_breaks_other_tests_as_not_passed():
    # target passes in every run, but plain and full both fail 4 pass_to_pass tests (gold: 0) in task a
    rows = task("a", {"plain": [P] * 3, "full": [P] * 3}, p2p={"plain": 4, "full": 4}) + task("b", {"plain": [P] * 3, "full": [P] * 3})
    o = PS.analyse(rows)
    assert o["subsets"]["all tasks"]["plain"]["passed_runs"] == 6          # the plain count still includes task a
    st = o["strict"]["plain"]
    assert (st["passed_runs"], st["runs"]) == (3, 6)                        # strict: only task b
    f = o["strict"]["full"]
    assert (f["better"], f["worse"], f["diff"]) == (0, 0, 0.0)              # identical in both settings
    assert "strict pass rate" in PS.render(o)