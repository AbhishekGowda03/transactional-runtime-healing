import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "final_table", os.path.join(HERE, "..", "experiments", "r2e", "final_table.py"))
ft = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ft)


def write(path, rows):
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def heal(commit, setting, run, outcome, secs=(0.01,), statuses=None):
    return dict(commit=commit, setting=setting, run=run, outcome=outcome, attempt_seconds=list(secs),
                statuses=statuses or {"COMMITTED": 1})


def test_tables_and_exclusions(tmp_path):
    d = str(tmp_path)
    rows = []
    for s in ft.SETTINGS:
        for run in (1, 2):
            rows.append(heal("aaaaaaaaaaaa", s, run, "PASSED" if run == 1 else "FAILED"))
            rows.append(heal("bbbbbbbbbbbb", s, run, "NOT_HEALABLE", secs=(), statuses={}))
    rows.append(dict(commit="aaaaaaaaaaaa", setting="gold", run=1, outcome="PASSED"))
    write(os.path.join(d, "final_py39.jsonl"), rows)
    write(os.path.join(d, "scan_healbench.jsonl"), [
        dict(commit="aaaaaaaaaaaa", repo="x", tier="py39+", usable=True, status="FAILED", failing={"t": 1}, sites=["a:1"]),
        dict(commit="bbbbbbbbbbbb", repo="x", tier="py39+", usable=True, status="FAILED", failing={"t": 1}, sites=["a:2"]),
        dict(commit="cccccccccccc", repo="y", tier="py37", usable=False, status="FAILED", failing={"t": 1}, sites=[]),
        dict(commit="dddddddddddd", repo="y", tier="py38", usable=True, threads=True, status="FAILED", failing={"t": 1}, sites=["a:3"]),
    ])
    write(os.path.join(d, "scan_healbench_swe.jsonl"), [
        dict(commit="eeeeeeeeeeee", repo="sklearn", tier="py36", python=[3, 6], usable=False, status="FAILED"),
    ])
    text, excluded, evaluated, totals = ft.build(d, os.path.join(d, "out.md"))
    assert evaluated["R2E"] == {"aaaaaaaaaaaa", "bbbbbbbbbbbb"}
    assert totals == {"R2E": 4, "SWE": 1}
    reasons = {key: reason for _, key, _, _, reason in excluded}
    assert reasons["cccccccccccc"] == "no heal site in repository code below the test"
    assert reasons["dddddddddddd"].startswith("worker thread")
    assert reasons["eeeeeeeeeeee"].startswith("Python 3.6")
    assert len(excluded) == 3
    assert "| R2E | Python 3.9+ (replayed repairs) | 2 | 4 | 1 (25%)" in text
    assert os.path.exists(os.path.join(d, "out.md"))
    stats = ft.tier_stats([r for r in rows if r["setting"] in ft.SETTINGS])
    assert stats["full"]["tasks_pass"] == 1 and stats["full"]["not_healable"] == 2
    assert stats["full"]["assert_pass"] == 0


def test_passes_with_an_assertion_repair_are_listed(tmp_path):
    d = str(tmp_path)
    rows = []
    for s in ft.SETTINGS:
        r = heal("aaaaaaaaaaaa", s, 1, "PASSED")
        r["assertion_repairs"] = 1
        rows += [r, heal("bbbbbbbbbbbb", s, 1, "PASSED")]
    write(os.path.join(d, "final_py39.jsonl"), rows)
    text = ft.build(d)[0]
    assert "| R2E | Python 3.9+ (replayed repairs) | full | 2 | 1 | 1 | `aaaaaaaaaaaa` |" in text


def test_quantile_and_missing_files(tmp_path):
    assert ft.quantile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.9) == 10
    text, excluded, _, totals = ft.build(str(tmp_path))
    assert totals == {"R2E": 0, "SWE": 0} and excluded == []


def test_flagged_task_gets_its_review_note():
    assert "604ac4874157" in ft.REVIEWED and "false positive" in ft.REVIEWED["604ac4874157"]