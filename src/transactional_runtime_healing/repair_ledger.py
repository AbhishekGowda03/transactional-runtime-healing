"""Record and replay the repair code of a run: every setting gets the SAME generated repairs.

    plain run     TXH_REPAIR_MODE=record  TXH_REPAIR_LEDGER=<file>
    other runs    TXH_REPAIR_MODE=replay  TXH_REPAIR_LEDGER=<the file the plain run wrote>

The ledger wraps the function that proposes repair code (the model, or a rules file). In record mode
it asks that function as usual and appends one JSON line per request: the crash site (file, line,
function, exception type, hash of the failing statement), the OCCURRENCE number of that site in this
run (1 for the first request at the site, 2 for the second, ...), a global sequence number, and the
code (null when the model declined or gave nothing usable). In replay mode it never asks anything:
for the n-th request at a site it returns the code recorded for the n-th request at that site.

A request that has no entry (the setting reached a crash that plain did not, or one more time) is
NOT sent to the model and gets no repair; it is counted in `stats["replay_misses"]` and written to the
events file as outcome "replay_miss", so a run that did not replay everything can be seen and left out.

The same file can be written by hand: a list of entries with a site, an occurrence and the code is
what the controlled-failure experiments use (scenarios fixed before the run, no model).

Why the occurrence number: the same crash site is reached several times in one run (a loop, a helper
called by many tests). A site key alone would give every visit the same code, or none.
"""
import hashlib
import json
import os


def site_key(ctx):
    stmt = hashlib.sha1((ctx.statement or "").encode()).hexdigest()[:12]
    return [ctx.filename, ctx.lineno, ctx.function, type(ctx.exception).__name__, stmt]


class RepairLedger:
    """propose(ctx) -> code or None; records or replays (see the module docstring)."""

    def __init__(self, path, mode, inner=None, events_path=None):
        if mode not in ("record", "replay"):
            raise ValueError("TXH_REPAIR_MODE must be record or replay")
        if mode == "record" and inner is None:
            raise ValueError("record mode needs the function that proposes repairs")
        self.path, self.mode, self.inner, self.events_path = path, mode, inner, events_path
        self._count = {}                    # site key -> requests so far in this run
        self._seq = 0
        self.stats = dict(ledger_mode=mode, ledger_requests=0, replay_hits=0, replay_misses=0)
        self._entries = {}
        if mode == "replay":
            if not os.path.isfile(path):
                raise FileNotFoundError(f"repair ledger not found: {path}")
            for line in open(path):
                if not line.strip():
                    continue
                d = json.loads(line)
                self._entries[(tuple(d["site"]), int(d["occurrence"]))] = d.get("code")
        elif os.path.exists(path):
            os.remove(path)                 # one run, one ledger

    def _event(self, **kw):
        if not self.events_path:
            return
        fd = os.open(self.events_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, (json.dumps(dict(kw, pid=os.getpid())) + "\n").encode())
        finally:
            os.close(fd)

    def __call__(self, ctx):
        key = tuple(site_key(ctx))
        self._count[key] = n = self._count.get(key, 0) + 1
        self._seq += 1
        self.stats["ledger_requests"] += 1
        if self.mode == "record":
            code = self.inner(ctx)
            line = dict(seq=self._seq, site=list(key), occurrence=n, code=code)
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            try:
                os.write(fd, (json.dumps(line) + "\n").encode())
            finally:
                os.close(fd)
            return code
        if (key, n) in self._entries:
            self.stats["replay_hits"] += 1
            code = self._entries[(key, n)]
            self._event(source="ledger", outcome="ok" if code else "decline", occurrence=n)
            return code
        self.stats["replay_misses"] += 1
        self._event(source="ledger", outcome="replay_miss", occurrence=n,
                    site=[key[0], key[1], key[2], key[3]])
        return None