"""Record and replay of repair code (repair_ledger.py) and the changed names in the heal log."""
import json
import os
import subprocess
import sys
import textwrap
from types import SimpleNamespace

import pytest

from transactional_runtime_healing import repair_ledger as RL

SRC = os.path.join(os.path.dirname(__file__), "..", "src")


def ctx(line=3, statement="v = d[k]", exc=KeyError("x"), func="f", filename="/testbed/m.py"):
    return SimpleNamespace(filename=filename, lineno=line, function=func, statement=statement, exception=exc)


def test_record_then_replay_gives_the_same_code_per_occurrence(tmp_path):
    path = str(tmp_path / "repairs.jsonl")
    answers = iter(["v = 1", None, "v = 3"])
    rec = RL.RepairLedger(path, "record", inner=lambda c: next(answers))
    assert [rec(ctx()), rec(ctx()), rec(ctx(line=9))] == ["v = 1", None, "v = 3"]
    lines = [json.loads(x) for x in open(path)]
    assert [(d["seq"], d["occurrence"]) for d in lines] == [(1, 1), (2, 2), (3, 1)]
    rep = RL.RepairLedger(path, "replay")
    assert [rep(ctx()), rep(ctx()), rep(ctx(line=9))] == ["v = 1", None, "v = 3"]
    assert rep.stats["replay_hits"] == 3 and rep.stats["replay_misses"] == 0


def test_replay_miss_is_counted_logged_and_never_guessed(tmp_path):
    path = str(tmp_path / "repairs.jsonl")
    RL.RepairLedger(path, "record", inner=lambda c: "v = 1")(ctx())
    events = str(tmp_path / "events.jsonl")
    rep = RL.RepairLedger(path, "replay", events_path=events)
    assert rep(ctx()) == "v = 1"
    assert rep(ctx()) is None                         # a second visit that plain did not make
    assert rep(ctx(line=77)) is None                  # a site that plain did not reach
    assert rep.stats["replay_misses"] == 2
    ev = [json.loads(x) for x in open(events)]
    assert [e["outcome"] for e in ev] == ["ok", "replay_miss", "replay_miss"]


def test_a_different_exception_or_statement_is_a_different_site(tmp_path):
    path = str(tmp_path / "repairs.jsonl")
    RL.RepairLedger(path, "record", inner=lambda c: "v = 1")(ctx())
    rep = RL.RepairLedger(path, "replay")
    assert rep(ctx(exc=ValueError("x"))) is None
    assert rep(ctx(statement="v = other[k]")) is None


def test_replay_needs_the_file_and_record_needs_a_proposer(tmp_path):
    with pytest.raises(FileNotFoundError):
        RL.RepairLedger(str(tmp_path / "missing.jsonl"), "replay")
    with pytest.raises(ValueError):
        RL.RepairLedger(str(tmp_path / "x.jsonl"), "record")
    with pytest.raises(ValueError):
        RL.RepairLedger(str(tmp_path / "x.jsonl"), "other")


PROGRAM = """
def f(d, k):
    v = d[k]
    return v
print([f({}, 'a'), f({}, 'b'), f({'c': 5}, 'c')])
"""


def build_healer_in_subprocess(tmp_path, extra_env):
    """Import the pytest plug-in with the environment it reads (it builds the healer and the import hook),
    then import the program as a module of the instrumented project."""
    proj = tmp_path / "proj"
    proj.mkdir(exist_ok=True)
    (proj / "app.py").write_text(textwrap.dedent(PROGRAM))
    code = textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {str(proj)!r})
        from transactional_runtime_healing import pytest_plugin as PP
        PP.ACTIVE[0] = True
        import app
        PP.write_stats()
        """)
    env = dict(os.environ, PYTHONPATH=SRC, TXH_HEAL_ROOT=str(proj),
               TXH_HEAL_LOG=str(tmp_path / "heal.jsonl"), TXH_HEAL_STATS=str(tmp_path / "stats.json"),
               TXH_LLM_EVENTS=str(tmp_path / "events.jsonl"), TXH_HEAL_CACHE=str(tmp_path / "hc"))
    env.pop("TXH_CACHE_KEY", None)
    env.update(extra_env)
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env,
                          cwd=tmp_path, timeout=120)


def test_replay_run_makes_no_model_call_and_commits_the_recorded_repairs(tmp_path):
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps([{"match": "d[k]", "exception": "KeyError", "code": "v = 42"}]))
    ledger = tmp_path / "repairs.jsonl"
    # plain run records (the rules file stands in for the model)
    p = build_healer_in_subprocess(tmp_path, dict(TXH_HEAL_MODE="plain", TXH_HEAL_RULES=str(rules),
                                                  TXH_REPAIR_MODE="record", TXH_REPAIR_LEDGER=str(ledger)))
    assert p.returncode == 0, p.stderr
    assert "[42, 42, 5]" in p.stdout
    plain_log = [json.loads(x) for x in (tmp_path / "heal.jsonl").read_text().splitlines()]
    assert [d["changed_locals"] for d in plain_log if d["status"] == "COMMITTED"] == [["v"], ["v"]]
    recorded = [json.loads(x) for x in ledger.read_text().splitlines()]
    assert [d["occurrence"] for d in recorded] == [1, 2] and all(d["code"] == "v = 42" for d in recorded)
    # a live run replays them: no rules file, no model, no key
    for f in ("heal.jsonl", "events.jsonl", "stats.json"):
        (tmp_path / f).unlink(missing_ok=True)
    p = build_healer_in_subprocess(tmp_path, dict(TXH_HEAL_MODE="live", TXH_REPAIR_MODE="replay",
                                                  TXH_REPAIR_LEDGER=str(ledger), TXH_API_KEY="must-not-be-used"))
    assert p.returncode == 0, p.stderr
    assert "[42, 42, 5]" in p.stdout
    stats = json.loads((tmp_path / "stats.json").read_text())
    assert stats["replay_hits"] == 2 and stats["replay_misses"] == 0 and stats["ledger_mode"] == "replay"
    heal = [json.loads(x) for x in (tmp_path / "heal.jsonl").read_text().splitlines()]
    committed = [d for d in heal if d["status"] == "COMMITTED"]
    assert len(committed) == 2
    # (c) the log carries the names the repair bound
    assert all(d["changed"] == ["v"] and d["changed_locals"] == ["v"] and d["changed_globals"] == []
               for d in committed)


def test_mode_and_ledger_must_be_set_together(tmp_path):
    p = build_healer_in_subprocess(tmp_path, dict(TXH_HEAL_MODE="plain", TXH_REPAIR_MODE="replay"))
    assert p.returncode != 0 and "set together" in (p.stderr + p.stdout)

def test_plain_meter_replays_the_ledger_and_logs_residue_and_noise(tmp_path):
    """TXH_HEAL_METER=1 (the plain+meter setting): plain healing with the residual-state meter and its
    control, replaying recorded repairs. A failed repair that changed shared state shows it as residue."""
    ledger = tmp_path / "repairs.jsonl"
    site = None
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps([{"match": "d[k]", "exception": "KeyError",
                                  "code": "d.setdefault('touched', 1)\nraise ValueError('bad')"}]))
    p = build_healer_in_subprocess(tmp_path, dict(TXH_HEAL_MODE="plain", TXH_HEAL_RULES=str(rules),
                                                  TXH_REPAIR_MODE="record", TXH_REPAIR_LEDGER=str(ledger)))
    assert ledger.read_text().strip(), p.stderr
    (tmp_path / "heal.jsonl").unlink()
    p = build_healer_in_subprocess(tmp_path, dict(TXH_HEAL_MODE="plain", TXH_HEAL_METER="1",
                                                  TXH_REPAIR_MODE="replay", TXH_REPAIR_LEDGER=str(ledger)))
    heal = [json.loads(x) for x in (tmp_path / "heal.jsonl").read_text().splitlines()]
    failed = [d for d in heal if d["status"] == "REJECTED_REPAIR_ERROR"]
    assert failed, (p.stdout, p.stderr)
    assert all(d["meter_noise"] == [] for d in failed)
    assert all(d["residue"] for d in failed)                 # the dict passed in was changed in place
