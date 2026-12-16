"""Replay from a fixed ledger directory (every healing setting incl. plain), ledger archive, code version."""
import os
import subprocess
import sys
import types
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "experiments", "r2e"))
import run_r2e as R  # noqa: E402


@pytest.fixture
def captured(monkeypatch, tmp_path):
    seen = {}
    fake = types.ModuleType("preinstrument_image")
    fake.ensure = lambda *a, **k: {}
    monkeypatch.setitem(sys.modules, "preinstrument_image", fake)
    monkeypatch.setattr(R, "write_inputs", lambda row, folder, setting: (str(tmp_path), str(tmp_path), []))
    monkeypatch.setattr(R, "test_style", lambda row: "pytest")
    monkeypatch.setattr(R, "dotenv_names", lambda: ["TXH_FAKE_KEY_NAME"])

    def fake_run(cmd, cname, folder, a):
        seen["cmd"] = cmd
        return "", 0, 0.0
    monkeypatch.setattr(R, "_run_cmd", fake_run)
    return seen


ROW = {"commit_hash": "abcdef0123456789", "docker_image": "img", "repo_name": "scrapy", "workdir": "/testbed"}


def args(tmp_path, **kw):
    base = dict(workdir=str(tmp_path / "work"), cache_dir=str(tmp_path / "cache"), run_id="2", max_calls=5,
                timeout=5, no_guard=False, pool_threads=False, temperature=None, repair_replay=False)
    base.update(kw)
    return SimpleNamespace(**base)


def test_ledger_dir_makes_plain_replay_too_and_gives_the_model_no_key(captured, tmp_path):
    led = tmp_path / "ledgers"
    led.mkdir()
    (led / "abcdef012345_r2.jsonl").write_text("")
    R.run_container(ROW, "plain", args(tmp_path, ledger_dir=str(led)), None)
    cmd = " ".join(captured["cmd"])
    assert "TXH_REPAIR_MODE=replay" in cmd and "TXH_REPAIR_LEDGER=/ledger/abcdef012345_r2.jsonl" in cmd
    assert f"{led}:/ledger:ro" in cmd
    assert "TXH_FAKE_KEY_NAME" not in cmd                # a replay builds no model client: no key goes in
    assert "TXH_REPAIR_MODE=record" not in cmd


def test_a_missing_injected_ledger_is_an_error_not_a_silent_unhealed_run(captured, tmp_path):
    text, code, *_ = R.run_container(ROW, "full", args(tmp_path, ledger_dir=str(tmp_path / "none")), None)
    assert code == -1 and "TXH_NO_LEDGER" in text and "cmd" not in captured


def test_without_ledger_dir_plain_still_records(captured, tmp_path):
    R.run_container(ROW, "plain", args(tmp_path, repair_replay=True), None)
    assert "TXH_REPAIR_MODE=record" in " ".join(captured["cmd"])


def test_fork_undo_setting_is_fork_plus_file_undo_without_guard():
    s = R.HEAL_SETTINGS["fork+undo"]
    assert s["TXH_HEAL_MODE"] == "live" and s["TXH_HEAL_NO_GUARD"] == "1"
    assert "TXH_HEAL_NO_FS_ISOLATION" not in s           # file undo stays on


def test_archive_ledger_copies_with_the_run_in_the_name(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "repairs.jsonl").write_text('{"seq": 1}\n')
    target = R.archive_ledger(str(out), "abcdef0123456789", 3, str(tmp_path / "ledgers"))
    assert os.path.basename(target) == "abcdef012345_r3.jsonl" and open(target).read() == '{"seq": 1}\n'
    assert R.archive_ledger(str(tmp_path / "empty"), "abcdef0123456789", 1, str(tmp_path / "l2")) is None


def test_code_version_reports_commit_and_dirty_src(tmp_path):
    git = ["git", "-C", str(tmp_path), "-c", "user.email=a@b", "-c", "user.name=n"]
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x")
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-qm", "x"], check=True)
    clean = R.code_version(str(tmp_path))
    assert clean["dirty_src"] is False and len(clean["commit"]) == 12
    (tmp_path / "src" / "a.py").write_text("y")
    assert R.code_version(str(tmp_path))["dirty_src"] is True
    (tmp_path / "src" / "a.py").write_text("x")
    (tmp_path / "notes.txt").write_text("outside src")      # only src/ counts
    assert R.code_version(str(tmp_path))["dirty_src"] is False
    assert R.code_version(str(tmp_path / "nothing-here")) == {"commit": None, "dirty_src": None}

def test_archive_ledger_writes_an_empty_ledger_when_plain_asked_for_no_repair(tmp_path):
    out = tmp_path / "plain" / "out"
    out.mkdir(parents=True)                          # the plain run happened, but repairs.jsonl was never written
    dest = tmp_path / "ledgers"
    target = R.archive_ledger(str(out), "abcdef0123456789", 1, str(dest))
    assert target and os.path.getsize(target) == 0
    assert R.archive_ledger(str(tmp_path / "nope" / "out"), "abcdef0123456789", 1, str(dest)) is None


def test_replay_after_a_plain_run_without_repairs_is_an_empty_ledger_not_an_error(captured, tmp_path):
    a = args(tmp_path, repair_replay=True)
    (tmp_path / "work" / "abcdef012345_plain_r2" / "out").mkdir(parents=True)   # plain ran, no ledger file
    text, code, *_ = R.run_container(ROW, "full", a, None)
    assert "TXH_NO_LEDGER" not in text and "cmd" in captured
    assert (tmp_path / "work" / "abcdef012345_plain_r2" / "out" / "repairs.jsonl").stat().st_size == 0


def test_replay_when_plain_never_ran_is_still_an_error(captured, tmp_path):
    a = args(tmp_path, repair_replay=True)
    text, code, *_ = R.run_container(ROW, "full", a, None)
    assert code == -1 and "TXH_NO_LEDGER" in text and "cmd" not in captured