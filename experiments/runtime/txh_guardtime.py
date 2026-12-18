"""pytest plugin for the overhead probe: times the guard's phases inside real runs, and records memory.

It wraps taint.leaves, TaintGuard.start, TaintGuard.finish and TaintGuard.__call__ from OUTSIDE (src/ is not
changed) and appends one JSON line per call to $TXH_PROBE_OUT (default /out/guard_probe.jsonl). It also records
the peak resident memory (ru_maxrss, MiB) of the process at each call and, at session end, of the test process
and of its waited-for children (forked trials). It is a measurement aid, not part of the healing tool.
"""
import json, os, resource, time

OUT = os.environ.get("TXH_PROBE_OUT", "/out/guard_probe.jsonl")


def _rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0     # Linux: KiB -> MiB


_FD = None


def _log(**kw):
    """Write through a descriptor opened once, before any guard exists: opening a file is itself an audit
    event that the guard polices, and would change the run being measured. os.write raises no audit event."""
    kw["pid"] = os.getpid()
    if _FD is not None:
        os.write(_FD, (json.dumps(kw) + "\n").encode())


def pytest_configure(config):
    global _FD
    _FD = os.open(OUT, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_TRUNC, 0o666)   # a fresh file per run
    try:
        from transactional_runtime_healing import taint
    except Exception as e:                                                  # pragma: no cover
        _log(event="import_failed", error=repr(e))
        return
    orig_leaves, orig_start, orig_finish, orig_call = (
        taint.leaves, taint.TaintGuard.start, taint.TaintGuard.finish, taint.TaintGuard.__call__)

    def leaves(roots, min_len=4, stats=None):
        roots = list(roots)
        s = stats if stats is not None else {}
        t0 = time.perf_counter()
        out = orig_leaves(roots, min_len, s)
        _log(event="leaves", ms=(time.perf_counter() - t0) * 1000, roots=len(roots), strings=len(out),
             truncated=bool(s.get("truncated")), rss_mib=_rss())
        return out

    def start(self, roots):
        roots = list(roots)
        t0 = time.perf_counter()
        r = orig_start(self, roots)
        _log(event="start", ms=(time.perf_counter() - t0) * 1000, rss_mib=_rss())
        if _SMAPS_FD is not None:                  # in a forked trial child: memory right after the first walk
            _log(event="mem", where="after_guard_start", **_mem())
        return r

    def finish(self, roots, *new):
        roots = list(roots)
        t0 = time.perf_counter()
        r = orig_finish(self, roots, *new)
        _log(event="finish", ms=(time.perf_counter() - t0) * 1000, tainted=len(self.tainted), rss_mib=_rss())
        if _SMAPS_FD is not None:
            _log(event="mem", where="after_guard_finish", **_mem())
        return r

    def call(self, event, args):
        t0 = time.perf_counter()
        r = orig_call(self, event, args)
        _log(event="check", ms=(time.perf_counter() - t0) * 1000, audit=event, phase=self.phase,
             tainted=len(self.tainted), blocked=r is not None)
        return r

    _wrap_live_healer()
    taint.leaves = leaves                      # TaintGuard.start/finish look `leaves` up in the module
    taint.TaintGuard.start, taint.TaintGuard.finish, taint.TaintGuard.__call__ = start, finish, call


_SMAPS_FD = None


def _mem():
    """Private_Dirty etc. (kB) of this process from /proc/self/smaps_rollup, read through a descriptor opened
    earlier: opening a file during a trial would be an audit event, reading an open descriptor is not."""
    try:
        raw = os.pread(_SMAPS_FD, 8192, 0).decode()
    except Exception:
        return {}
    out = {}
    for line in raw.splitlines():
        k, _, v = line.partition(":")
        if k in ("Rss", "Pss", "Private_Dirty", "Private_Clean", "Shared_Dirty", "Shared_Clean"):
            out[k] = int(v.split()[0])
    return out


def _wrap_live_healer():
    """Private memory of the forked trial child: at its start (before the repair) and at its verdict.
    The growth of Private_Dirty is what the child copied or allocated; pages still shared with the parent are not."""
    try:
        from transactional_runtime_healing import live_heal
    except Exception:
        return
    L = live_heal.LiveHealer
    o_begin, o_reject, o_commit = L._child_begin, L._reject_in_child, L._commit

    def begin(self, *a, **k):
        global _SMAPS_FD
        try:
            _SMAPS_FD = os.open("/proc/self/smaps_rollup", os.O_RDONLY)   # this is the child: before begin_watch
        except OSError:
            _SMAPS_FD = None
        _log(event="mem", where="child_start", **_mem())
        return o_begin(self, *a, **k)

    def reject(self, verdict, reason, effects=()):
        _log(event="mem", where="child_reject", verdict=verdict, **_mem())
        return o_reject(self, verdict, reason, effects)

    def commit(self, where, error=""):
        _log(event="mem", where="child_commit", **_mem())
        return o_commit(self, where, error)

    L._child_begin, L._reject_in_child, L._commit = begin, reject, commit


def pytest_sessionfinish(session, exitstatus):
    _log(event="session_end", rss_self_mib=_rss(),
         rss_children_mib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024.0)