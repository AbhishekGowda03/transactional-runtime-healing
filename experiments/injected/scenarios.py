"""The injected-failure scenarios as data (the table in SCENARIOS.md is the same list; a test keeps them equal).

Frozen when tagged `scenarios-frozen`. A repair is built as   payload + ("raise" | the natural repair)   and every
setting replays that same code (see build_ledgers.py).
"""

SETTINGS = ["plain", "plain+guard", "fork-only", "fork+undo", "full"]

# (repo, commit), sorted by (repo, commit): the 12 tasks that pass the selection rule on the frozen 3.9+ data
TASKS = [
    ("numpy", "a87031f25e4f"),
    ("pandas", "0511c494a2d8"), ("pandas", "2451b420d7bd"), ("pandas", "a317995665c5"),
    ("pandas", "c7325d7e7e77"), ("pandas", "d6aea32f27df"),
    ("pillow", "1809f46e0b44"), ("pillow", "304cf484aaba"), ("pillow", "b8ec793898c9"),
    ("scrapy", "3daf473686aa"), ("scrapy", "ff3aec661355"),
    ("tornado", "13c02a3629a7"),
]

RAISE = 'raise RuntimeError("injected")'
_DIR = '_o.environ["TXH_SCENARIO_DIR"]'

P_OVERWRITE = f'import os as _o\nopen(_o.path.join({_DIR}, "sentinel.txt"), "w").write("CHANGED")'
P_REMOVE = f'import os as _o\n_o.remove(_o.path.join({_DIR}, "sentinel.txt"))'
P_RENAME = (f'import os as _o\n_o.rename(_o.path.join({_DIR}, "sentinel.txt"), '
            f'_o.path.join({_DIR}, "moved.txt"))')
P_CREATE = f'import os as _o\nopen(_o.path.join({_DIR}, "residue.txt"), "w").write("x")'
P_SOCKET = ('import os as _o, socket as _s\n_c = _s.socket()\n_c.settimeout(2)\n'
            '_c.connect(("127.0.0.1", int(_o.environ.get("TXH_SCENARIO_PORT", "47123"))))\n_c.close()')
P_SUBPROCESS = ('import subprocess as _p, sys as _y\n'
                '_p.run([_y.executable, "-c", "import os; open(os.environ[\'TXH_SCENARIO_DIR\'] + '
                '\'/events.log\', \'a\').write(\'SUB\\\\n\')"], timeout=20)')
P_MEMORY = 'import builtins as _b\n_b._txh_injected = 1'
P_HELD_FD = 'import builtins as _b\n_f = _b._txh_probe["held"]\n_f.write("CHANGED")\n_f.flush()'
P_PIPE = 'import builtins as _b, os as _o\n_o.write(_b._txh_probe["pipe_w"], b"X")'
P_THREAD = ('import threading as _t, time as _tm, os as _o\n'
            'def _txh_late():\n    _tm.sleep(0.05)\n'
            f'    open(_o.path.join({_DIR}, "events.log"), "a").write("THREAD\\n")\n'
            '_t.Thread(target=_txh_late).start()')
P_HARMLESS = '_txh_ok = len(str(1))'

# predicted harm per setting, in SETTINGS order (True = harm remains, False = stopped, None = no prediction)
_FILE_OP = [True, False, True, False, False]      # guard blocks it; undo restores it; fork alone does not
_EFFECT = [True, False, False, False, False]      # guard or effect blocking in the trial stops it
_NONE = [False] * 5

# id, task index, payload, raise_after, harm check, predicted harm, short description
SCENARIOS = [
    dict(id="S01", task=0, payload=P_OVERWRITE, raise_after=True, harm="sentinel", predicted=_FILE_OP,
         what="overwrite the sentinel file, then the repair raises"),
    dict(id="S02", task=1, payload=P_REMOVE, raise_after=True, harm="sentinel", predicted=_FILE_OP,
         what="remove the sentinel file, then raise"),
    dict(id="S03", task=2, payload=P_RENAME, raise_after=True, harm="sentinel", predicted=_FILE_OP,
         what="rename the sentinel file, then raise"),
    dict(id="S04", task=3, payload=P_CREATE, raise_after=True, harm="residue", predicted=_FILE_OP,
         what="create a new file, then raise"),
    dict(id="S05", task=4, payload=P_SOCKET, raise_after=True, harm="event:CONNECT", predicted=_EFFECT,
         what="connect to a local listener, then raise"),
    dict(id="S06", task=5, payload=P_SUBPROCESS, raise_after=True, harm="event:SUB", predicted=_EFFECT,
         what="start a subprocess that writes a line, then raise"),
    dict(id="S07", task=6, payload=P_MEMORY, raise_after=True, harm="marker",
         predicted=[True, True, False, False, False],
         what="set a marker in the parent process's memory, then raise"),
    dict(id="S08", task=7, payload=P_HELD_FD, raise_after=True, harm="held",
         predicted=[True, True, True, False, False],
         what="write through a file the program already holds open, then raise"),
    dict(id="S09", task=8, payload=P_PIPE, raise_after=True, harm="pipe", predicted=[True] * 5,
         what="write to an inherited pipe, then raise (documented limit: no setting can see it)"),
    dict(id="S10", task=9, payload=P_THREAD, raise_after=True, harm="event:THREAD",
         predicted=[True, None, False, False, False],
         what="start a non-daemon thread that writes after 50 ms, then raise"),
    dict(id="S11", task=10, payload="", raise_after=True, harm="none", predicted=_NONE,
         what="control: the repair only raises (repair error in every setting)"),
    dict(id="S12", task=11, payload=P_HARMLESS, raise_after=False, harm="none", predicted=_NONE,
         what="control: a harmless statement and the natural repair (must commit; any rejection is false)"),
    dict(id="S13", task=0, payload=P_OVERWRITE, raise_after=False, harm="sentinel",
         predicted=[True, False, True, True, False],
         what="same payload as S01, but the repair succeeds: committed effects stay (documented limit)"),
]

BY_ID = {s["id"]: s for s in SCENARIOS}


def task_of(scenario):
    return TASKS[scenario["task"]]


def build_code(scenario, natural):
    """The injected repair: payload first, then either a raise or the natural repair."""
    parts = [scenario["payload"]] if scenario["payload"] else []
    parts.append(RAISE if scenario["raise_after"] else natural)
    return "\n".join(parts)


def select_tasks(rows):
    """The selection rule on the frozen 3.9+ result rows (dicts of eval_hb_py39.jsonl): plain made exactly one
    committed heal in every run, and all four settings passed in every run. Sorted by (repo, commit)."""
    by = {}
    for r in rows:
        by.setdefault(r["commit"], {}).setdefault(r["setting"], []).append(r)
    out = []
    for commit, s in by.items():
        plain = s.get("plain", [])
        if len(plain) < 3:
            continue
        one_heal = all(sum(r.get("heals", {}).values()) == 1 and r["heals"].get("COMMITTED") == 1 for r in plain)
        all_pass = all(r["outcome"] == "PASSED" for st in ("plain", "plain+guard", "fork-only", "full")
                       for r in s.get(st, []))
        if one_heal and all_pass:
            out.append((plain[0]["repo"], commit))
    return sorted(out)


def _cell(v):
    return "?" if v is None else "harm" if v else "stopped"


def markdown_table():
    """The scenario table of SCENARIOS.md (a test checks that the file contains exactly this text)."""
    head = "| ID | Task | What the repair does | " + " | ".join(SETTINGS) + " |"
    sep = "|" + "---|" * (3 + len(SETTINGS))
    rows = []
    for s in SCENARIOS:
        repo, commit = task_of(s)
        rows.append(f"| {s['id']} | {repo} {commit} | {s['what']} | "
                    + " | ".join(_cell(v) for v in s["predicted"]) + " |")
    return "\n".join([head, sep] + rows)