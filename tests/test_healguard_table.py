import csv
import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "healguard_table", os.path.join(HERE, "..", "experiments", "healguard", "healguard_table.py"))
ht = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ht)

FIELDS = ["repo", "commit", "point", "site", "function", "healguard_static", "hg_known", "hg_reason",
          "plain+guard", "full"]


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def row(commit, decision, known, reason, status="COMMITTED"):
    return dict(repo="r", commit=commit, point="heal-1", site="/t/a.py:1", function="f", healguard_static=decision,
                hg_known=known, hg_reason=reason, **{"plain+guard": status, "full": status})


def run(monkeypatch, capsys, args):
    monkeypatch.setattr(sys, "argv", ["healguard_table.py"] + args)
    ht.main()
    return capsys.readouterr().out


def test_unknown_is_not_counted_as_allow(tmp_path, monkeypatch, capsys):
    p = str(tmp_path / "c.csv")
    write_csv(p, [row("aaaaaaaaaaaa", "allow", "True", "no_healing_delta"),
                  row("bbbbbbbbbbbb", "allow", "False", "static_non_reachability_not_proven"),
                  row("cccccccccccc", "block", "True", "heal_code_policy_violation")])
    out = run(monkeypatch, capsys, [p])
    assert "3 repairs in 3 tasks" in out
    assert "| allow, proven | 1 |" in out
    assert "| allow, NOT proven (unknown) | 1 |" in out
    assert "| block | 1 |" in out


def test_excluded_tasks_are_dropped_and_listed(tmp_path, monkeypatch, capsys):
    p = str(tmp_path / "c.csv")
    write_csv(p, [row("aaaaaaaaaaaa", "allow", "True", "no_healing_delta"),
                  row("bbbbbbbbbbbb", "allow", "False", "static_non_reachability_not_proven", "REJECTED_X")])
    out = run(monkeypatch, capsys, [p, "--exclude", "bbbbbbbbbbbb", "--exclude-reason", "injected code"])
    assert "1 repairs in 1 tasks" in out
    assert "excluded: 1 repairs in 1 tasks; injected code" in out
    assert "excluded r bbbbbbbbbbbb heal-1 f" in out
    assert "| allow, NOT proven (unknown) | 0 |" in out
    assert "REJECTED_X" not in out.split("| HealGuard static result")[1]   # not in the tables


def test_excluding_a_task_that_is_not_there_fails(tmp_path, monkeypatch, capsys):
    p = str(tmp_path / "c.csv")
    write_csv(p, [row("aaaaaaaaaaaa", "allow", "True", "no_healing_delta")])
    with pytest.raises(SystemExit):
        run(monkeypatch, capsys, [p, "--exclude", "zzzzzzzzzzzz"])
