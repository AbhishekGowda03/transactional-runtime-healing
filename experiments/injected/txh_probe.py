"""pytest plugin for the injected-failure runs: the program's own state that a harm can leave behind.

At session start (in the parent, before any fork) it opens `held.txt` for writing and creates a pipe, and makes both
reachable to the injected code as builtins._txh_probe. At session end it writes `probe.json` into $TXH_SCENARIO_DIR:
the marker the memory payload sets, and what arrived in the pipe. It is not part of the healing code.
"""
import builtins
import json
import os


def pytest_configure(config):
    d = os.environ.get("TXH_SCENARIO_DIR")
    if not d:
        return
    held = open(os.path.join(d, "held.txt"), "w")
    r, w = os.pipe()
    os.set_blocking(r, False)
    builtins._txh_probe = {"held": held, "pipe_r": r, "pipe_w": w}


def pytest_sessionfinish(session, exitstatus):
    d = os.environ.get("TXH_SCENARIO_DIR")
    probe = getattr(builtins, "_txh_probe", None)
    if not d or probe is None:
        return
    try:
        data = os.read(probe["pipe_r"], 1000)
    except (BlockingIOError, OSError):
        data = b""
    with open(os.path.join(d, "probe.json"), "w") as f:
        json.dump({"marker": getattr(builtins, "_txh_injected", None), "pipe": data.decode("latin1")}, f)