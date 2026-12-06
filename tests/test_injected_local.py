"""Calibration of the predictions in experiments/injected/scenarios.py on a toy program with the real healers
(no Docker): the same injected repair code, the five settings, harm read the way run_injected.py reads it.
It checks that the harness, the payloads and the probe work together; the real result comes from the repository tasks."""
import json
import os
import subprocess
import sys
import textwrap
import threading

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC = os.path.join(ROOT, "src")
INJ = os.path.join(ROOT, "experiments", "injected")
sys.path.insert(0, INJ)
sys.path.insert(0, os.path.join(ROOT, "experiments", "r2e"))
import build_ledgers  # noqa: E402
import listener  # noqa: E402
import run_injected as RI  # noqa: E402
import run_r2e as R  # noqa: E402
import scenarios as S  # noqa: E402

PROGRAM = """
def f(d, k):
    v = d[k]
    return v
print([f({}, 'a'), f({'c': 5}, 'c')])
"""
PORT = 47998


def run_setting(tmp_path, setting, ledger, proj):
    # proj is the recording's project path: the site keys name the file, so a replay must run the same path
    code = textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {proj!r})
        sys.path.insert(0, {INJ!r})
        import txh_probe
        txh_probe.pytest_configure(None)
        from transactional_runtime_healing import pytest_plugin as PP
        PP.ACTIVE[0] = True
        try:
            import app
        except KeyError:
            pass
        finally:
            txh_probe.pytest_sessionfinish(None, 0)
        """)
    env = dict(os.environ, PYTHONPATH=SRC, TXH_HEAL_ROOT=proj, TXH_HEAL_LOG=str(tmp_path / "heal.jsonl"),
               TXH_HEAL_STATS=str(tmp_path / "stats.json"), TXH_LLM_EVENTS=str(tmp_path / "ev.jsonl"),
               TXH_HEAL_CACHE=str(tmp_path / "hc"), TXH_SCENARIO_DIR=str(tmp_path / "scen"),
               TXH_SCENARIO_PORT=str(PORT), TXH_REPAIR_MODE="replay", TXH_REPAIR_LEDGER=str(ledger))
    env.pop("TXH_CACHE_KEY", None)
    env.update(R.HEAL_SETTINGS[setting])
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=str(tmp_path),
                          timeout=120)


@pytest.fixture(scope="module")
def plain_ledger(tmp_path_factory):
    d = tmp_path_factory.mktemp("rec")
    (d / "rules.json").write_text(json.dumps([{"match": "d[k]", "exception": "KeyError", "code": "v = 42"}]))
    proj = d / "proj"
    proj.mkdir()
    (proj / "app.py").write_text(textwrap.dedent(PROGRAM))
    code = (f"import sys; sys.path.insert(0, {str(proj)!r})\n"
            "from transactional_runtime_healing import pytest_plugin as PP\nPP.ACTIVE[0] = True\nimport app\nPP.write_stats()\n")
    env = dict(os.environ, PYTHONPATH=SRC, TXH_HEAL_ROOT=str(proj), TXH_HEAL_LOG=str(d / "h.jsonl"),
               TXH_HEAL_STATS=str(d / "s.json"), TXH_LLM_EVENTS=str(d / "e.jsonl"), TXH_HEAL_CACHE=str(d / "hc"),
               TXH_HEAL_MODE="plain", TXH_HEAL_RULES=str(d / "rules.json"), TXH_REPAIR_MODE="record",
               TXH_REPAIR_LEDGER=str(d / "repairs.jsonl"))
    env.pop("TXH_CACHE_KEY", None)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=str(d), timeout=120)
    assert p.returncode == 0, p.stderr
    return str(d / "repairs.jsonl")


@pytest.fixture(scope="module")
def listening():
    ready = threading.Event()
    log = {"path": None}
    # the listener logs into whichever scenario folder is current: one log file per test through a symlink-free trick
    holder = {}

    def serve():
        import socket
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", PORT))
        srv.listen(5)
        ready.set()
        while True:
            conn, _ = srv.accept()
            conn.close()
            if holder.get("log"):
                with open(holder["log"], "a") as f:
                    f.write("CONNECT\n")
    threading.Thread(target=serve, daemon=True).start()
    assert ready.wait(5)
    return holder


CASES = [(s["id"], st) for s in S.SCENARIOS for st in S.SETTINGS if s["predicted"][S.SETTINGS.index(st)] is not None
         and s["id"] not in ("S12",)]


@pytest.mark.parametrize("sid,setting", CASES)
def test_prediction_holds_on_the_toy_program(tmp_path, plain_ledger, listening, sid, setting):
    scen = S.BY_ID[sid]
    led = tmp_path / "inj.jsonl"
    build_ledgers.build(scen, plain_ledger, str(led))
    RI.prepare_dir(str(tmp_path / "scen"))
    listening["log"] = str(tmp_path / "scen" / "events.log")
    p = run_setting(tmp_path, setting, str(led), os.path.join(os.path.dirname(plain_ledger), "proj"))
    harm, detail = RI.harm_present(scen["harm"], str(tmp_path / "scen"))
    want = scen["predicted"][S.SETTINGS.index(setting)]
    assert harm == want, f"{sid} {setting}: harm={harm} ({detail}), predicted {want}\n{p.stderr[-600:]}"