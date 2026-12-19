"""Live healing: the trial child becomes the running program (design D).

This follows the proposal (section 7): the repair is tried in a forked child, and the
child *keeps running the program*. The original process waits as a proxy.

  Begin     at the crash, the process forks. The original process (parent) now only
            waits and forwards signals. The child runs the healing code and goes on
            executing the program from the crash point.
  Trial     everything the child does is held back or blocked: output goes to temp
            files, external effects (subprocess, sockets, ...) are rejected at once.
  Validate  the child reaches the VALIDATION POINT: the end of the function that
            contains the crash (return or exception leaving it), or the next crash
            elsewhere, or the end of the program. The repair is valid if
              1. the healing code raised no exception,
              2. the checks passed on the state after the healing code,
              3. no external effect was attempted (not even a swallowed one),
              4. the original error did not happen again before the validation point.
  Commit    the child writes the held-back output and tells the parent. The child is now
            the program; the parent waits for it to end and exits with its exit status.
  Restore   on any failure the parent kills the child, puts the inherited file offsets
            back and re-raises the original exception. The parent never ran any of the
            repair: its memory is exactly as it was at the crash.

Compared with `heal_point.py` (trial, then replay in the live process) nothing is run
twice, so there is no replay divergence, and the repair is judged together with the
code that runs after it.

Limits (stated, not hidden):
  * Linux. Python 3.12 or newer uses sys.monitoring for the end-of-function point; Python
    3.9 to 3.11 use sys.setprofile instead (SWE-bench environments often pin older versions).
    The profile hook does not see the exception that leaves a function. An exit by an
    exception is told from a normal return by the opcode that was executing (RETURN_VALUE or
    YIELD_VALUE), so on those versions the log's `continuation_error` is empty for that case
    and `recurrence="reject"` only checks the next crash, not the exit by an exception.
  * The child has only the forking thread. If other threads exist, no healing is done,
    except with `pool_threads=True` when they are all idle workers of thread pools (the pools
    are reset in the child; experimental, off by default).
  * Output is held back until the validation point, so it appears late.
  * File changes of a rejected repair ARE undone (`fs_isolation`, fs_journal.py): a journal of
    before-images, replayed by the parent. Limits (see fs_journal.py): a file larger than the
    journal limit, a special file, or an unseen write (C extension, mmap) are not covered;
    the first two are refused as effects. Effects on inherited sockets/pipes and native code
    are not undone.
  * Every blocked event ends the trial, also if the program would have survived it.
    `allow_events` lets chosen events through (for example "ctypes.dlopen").
  * Ctrl-C reaches the child through the terminal; the proxy ignores SIGINT and
    forwards SIGTERM, SIGHUP, SIGQUIT, SIGUSR1, SIGUSR2.
  * If the child ends without a verdict (for example os._exit before the validation
    point) the repair is rejected.
  * The protected-operations check (taint.py) is an approximation by value matching; see
    that module for what it misses and where it can reject wrongly.
  * "The same error again" means: same exception type raised at the same place (file and
    line), as in protocol.py. By default this is just the next crash (a loop over bad
    inputs hits it once per item); the log's `repeat_count` says how often it happened
    before. `recurrence="reject"` gives the strict reading of proposal check 4, which
    rejects repairs that plain healing would get right inside loops.
  * After a rejection the same exception object is not offered to the enclosing statements
    again (they would otherwise get the original crash a second time and heal around it).
  * A crash whose exception a caller in the same file handles with its own `try` is not
    healed (logged as SKIPPED). Implicit handlers (for loops catching StopIteration,
    getattr defaults, contextlib.suppress, library code) are not seen.
  * A generator's validation point is its first yield after the repair.
  * Reading stdin in the trial is not undone: the child's buffer may take input from a
    pipe that the parent then never sees.
  * Each committed repair leaves one waiting process (the proxy) behind: n repairs in a
    run means n nested processes until the program ends.
  * Names that the healing code creates but the function does not use (helpers) are not
    added to the program's globals; they are listed in `leaked_globals`.
  * Log categories: "safety" (a rule rejected the repair: check, effect, protected operation,
    recurrence), "repair_error" (the repair itself raised an error; plain healing records it too),
    "operational" (timeout, child died) - report them separately.
  * A watchdog set with faulthandler.dump_traceback_later (pytest's faulthandler_timeout) is
    cancelled before each fork; it stays off for the rest of that test (the next test arms it again).
"""
import atexit
import concurrent.futures.thread as _cft
import dis
import gc
import json
import os
import re
import select
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from transactional_runtime_healing import protocol as P
from transactional_runtime_healing.heal_point import checks_message, missing_targets, run_healing_code
from transactional_runtime_healing import meter, taint
from transactional_runtime_healing.fs_journal import FsJournal
from transactional_runtime_healing.instrument import HealContext, HealRecord, handled_by_caller, is_instrumentation_name

_RETURN_OPCODES = {dis.opmap[n] for n in ("RETURN_VALUE", "YIELD_VALUE") if n in dis.opmap}
_TOOL_ID = 3                                      # sys.monitoring tool id
_FORWARD = [signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT, signal.SIGUSR1, signal.SIGUSR2]


class LiveStatus(Enum):
    TRIAL_ACCEPTED = "trial running (in the child)"
    COMMITTED = "committed: validation point reached"
    REJECTED_REPAIR_ERROR = "rejected: healing code raised an exception"
    REJECTED_CHECK = "rejected: a check failed"
    REJECTED_EXTERNAL_EFFECT = "rejected: external effect attempted"
    REJECTED_PROTECTED_OPERATION = "rejected: a protected operation was healing-influenced"
    REJECTED_RECURRENCE = "rejected: the original error happened again"
    REJECTED_TIMEOUT = "rejected: no verdict in time"
    REJECTED_CHILD_DIED = "rejected: child ended without a verdict"
    SKIPPED = "not tried"


# For the evaluation: a rejection by a safety rule is a different thing from one caused by
# the machinery (a slow repair killed by the timeout, a child that died).
# NOTE: REJECTED_REPAIR_ERROR (the repair itself raised an error) has its own label "repair_error".
# It is not a rule: plain healing (no checks) records it too. Only REJECTED_CHECK,
# REJECTED_EXTERNAL_EFFECT, REJECTED_PROTECTED_OPERATION and REJECTED_RECURRENCE are "safety"
# (rule) rejections. Logs written before 2 Dec 2026 labelled repair errors "safety"; eval_r2e.py
# does not use the label for them (it counts statuses: "repair-err" vs "rule-rej").
_CATEGORY = {"COMMITTED": "committed", "TRIAL_ACCEPTED": "pending",
             "REJECTED_REPAIR_ERROR": "repair_error", "REJECTED_CHECK": "safety",
             "REJECTED_EXTERNAL_EFFECT": "safety", "REJECTED_RECURRENCE": "safety",
             "REJECTED_PROTECTED_OPERATION": "safety",
             "REJECTED_TIMEOUT": "operational", "REJECTED_CHILD_DIED": "operational",
             "SKIPPED": "skipped"}


@dataclass
class LiveResult:
    status: LiveStatus
    reason: str = ""
    bindings: Dict[str, Any] = field(default_factory=dict)
    globals_updates: Dict[str, Any] = field(default_factory=dict)
    changed: List[str] = field(default_factory=list)
    effects: List[str] = field(default_factory=list)
    fs_effects: List[str] = field(default_factory=list)
    validated_at: str = ""
    repeat_count: int = 0                        # earlier heals of the same error and place
    continuation_error: str = ""                 # the exception that ended the trial, if any
    leaked_globals: List[str] = field(default_factory=list)
    mode: str = "live"                           # "live" (protocol) or "plain" (HealBench-style)
    residue: List[str] = field(default_factory=list)   # state a failed attempt left behind
    inplace_changes: Optional[List[str]] = None  # plain mode: state changed in place; None = not measured
    external_residue: List[str] = field(default_factory=list)  # files written by a failed attempt
    check_would_fail: str = ""                   # plain mode: a check the repair would not pass
    invalid_commit_changes: List[str] = field(default_factory=list)  # plain mode: in-place changes
    #                                              of a repair that was applied although a check fails
    targets_missing: List[str] = field(default_factory=list)  # names the failing statement would
    #                                              have bound that the repair did not bind
    fs_undone: List[str] = field(default_factory=list)       # file changes of a rejected attempt
    #                                              that were reversed (filesystem journal)
    fs_undo_failed: List[str] = field(default_factory=list)  # ... and those that could not be
    meter_noise: Optional[List[str]] = None      # plain mode with a meter control: names that differ
    #                                              between two snapshots taken BEFORE the repair (the
    #                                              meter's own false positives); None = not measured

    @property
    def category(self) -> str:
        return _CATEGORY[self.status.name]

    @property
    def healed(self) -> bool:
        return self.status in (LiveStatus.TRIAL_ACCEPTED, LiveStatus.COMMITTED)


def _executors():
    return [o for o in gc.get_objects() if isinstance(o, _cft.ThreadPoolExecutor)]


def _only_idle_pool_workers(threads) -> bool:
    """Are all other threads idle workers of ThreadPoolExecutors (asyncio's default executor
    is one)? Those can be dropped in the child: the pool is reset there (see below)."""
    try:
        workers = set()
        for ex in _executors():
            if not ex._work_queue.empty():
                return False                          # queued work would be lost
            idle = ex._idle_semaphore._value
            if idle < len([t for t in ex._threads if t.is_alive()]):
                return False                          # a worker is busy
            workers.update(ex._threads)
        return all(t in workers for t in threads)
    except Exception:                                 # internals changed: be safe
        return False


def _reset_pool_executors():
    """In the forked child: forget the workers the parent had (they were not copied), so that
    the next submit starts new threads instead of waiting for a worker that does not exist."""
    import threading as _t
    for ex in _executors():
        ex._threads.clear()
        ex._idle_semaphore = _t.Semaphore(0)


def _running_loop():
    """The asyncio event loop that is running in this thread, or None (asyncio is not imported)."""
    if "asyncio" not in sys.modules:
        return None
    try:
        return sys.modules["asyncio"].events._get_running_loop()
    except Exception:
        return None


def _adopt_running_loop(loop):
    """In the forked child: asyncio ties the running loop to the process id, so the child no
    longer sees the loop it was forked from (`get_running_loop()` raises 'no running event
    loop') and a repair, or the program after a commit, that creates a task or sleeps would fail.
    Register the loop for this process again."""
    if loop is None:
        return
    try:
        sys.modules["asyncio"].events._set_running_loop(loop)
    except Exception:
        pass
    _private_epoll(loop)


def _private_epoll(loop):
    """The loop's epoll descriptor is shared with the parent after the fork: a trial that
    registers or removes a file descriptor would change what the parent waits for, and a
    discarded trial would leave the parent deaf. Give the child its own epoll object with the
    same registrations (Linux; other selectors are left as they are)."""
    try:
        import select
        import selectors
        sel = getattr(loop, "_selector", None)
        if not isinstance(sel, selectors.EpollSelector):
            return
        new = select.epoll()
        for fd, key in list(sel._fd_to_key.items()):
            ev = ((select.EPOLLIN if key.events & selectors.EVENT_READ else 0)
                  | (select.EPOLLOUT if key.events & selectors.EVENT_WRITE else 0))
            new.register(fd, ev)
        sel._selector = new
    except Exception:
        pass


class _Pending:
    """State of a trial that is running in this (child) process."""

    def __init__(self, frame, ctx, record, w, cap, signature, t_start=None):
        self.frame, self.ctx, self.record, self.w = frame, ctx, record, w
        self.cap, self.signature = cap, signature
        self.t0 = time.monotonic()
        self.t_start = t_start       # when the attempt began in the parent (the clock of attempt_seconds)


def _signature(exc):
    """What 'the same error' means (same as protocol.py): type and raise site."""
    return (type(exc).__name__, P.error_site(exc))


class LiveHealer:
    """Healer for `run_instrumented`: tries healing code live, commits at the validation point.

    propose(context) -> healing code (str) or None (no healing)
    checks           -- list of check(env) -> (ok, message), run on the state right after
                        the healing code
    timeout          -- seconds the parent waits for the validation point
    recurrence       -- what the same error (type and place) raised again before the
                        validation point means. "commit" (default): it is the next crash;
                        the pending repair is validated and the new crash is healed on its
                        own (a loop over bad inputs is normal). "reject": strict reading of
                        proposal check 4, the repair is rejected
    allow_events     -- audit events that are not blocked during the trial
    guard            -- protected-operations check (proposal check 2, taint.py): a protected
                        operation performed by the healing code, or whose arguments contain a
                        value the healing code introduced, rejects the trial
    protected_events -- audit events the guard polices (default protocol.PROTECTED_EVENTS;
                        HealGuard uses a list declared per repository)
    post_commit      -- what the guard does after the validation point, for the rest of the
                        run: "off", "warn" (report a protected operation that uses a value
                        the repair introduced, in the log, but let it run; default) or
                        "block" (stop it; the program then sees an exception)
    require_targets  -- completeness check: reject a repair that leaves unbound the names the
                        failing statement would have bound (or, for `return`, never sets
                        `_eh_rtn`). Without it such a repair is committed and the program
                        crashes at the next use (an UnboundLocalError counts as the next crash)
    safe_paths       -- path prefixes that the guard does not police (for example a temp dir)
    meter_state      -- measure residual state: fingerprint the program before each attempt
                        and again after a rejection (`residue` in the result and the log;
                        it must be empty - this checks the restore guarantee)
    log_path         -- JSON-lines file; one line per heal attempt, written by whichever
                        process learns the outcome (parent on reject, child on commit)
    """

    def __init__(self, propose: Callable[[HealContext], Optional[str]],
                 checks: Optional[list] = None, timeout: float = 60.0, max_heals: int = 50,
                 recurrence: str = "commit", allow_events=(), log_path: Optional[str] = None,
                 meter_state: bool = False, guard: bool = True, safe_paths=(),
                 protected_events=None, post_commit: str = "warn",
                 require_targets: bool = False, fs_isolation: bool = True,
                 pool_threads: bool = False):
        assert recurrence in ("commit", "reject")
        assert post_commit in ("off", "warn", "block")
        self.propose = propose
        self.checks = checks or []
        self.timeout = timeout
        self.max_heals = max_heals
        self.recurrence = recurrence
        self.allow_events = frozenset(allow_events)
        self.log_path = log_path
        self.meter_state = meter_state
        P.install_hook()                  # before any state is measured (the wrappers import modules)
        self.guard = guard
        self.safe_paths = tuple(safe_paths)
        self.protected_events = protected_events
        self.post_commit = post_commit
        self.require_targets = require_targets
        self.pool_threads = pool_threads             # fork although idle thread-pool workers exist
        self.fs_isolation = fs_isolation             # undo file changes of a rejected repair
        self._journal: Optional[FsJournal] = None
        self._lineage: set = set()                   # values introduced by committed repairs
        self._guard = None
        self.log: List[HealRecord] = []
        self._seen: Dict[tuple, int] = {}
        self._pending: Optional[_Pending] = None
        self._busy = False
        self._attempts = 0
        self._repeat = 0
        if os.environ.get("TXH_DEBUG_HANG"):
            # debugging aid: `kill -USR1 <pid>` makes any process of the run (children too, the handler
            # is inherited) print the Python stack it is stuck in to the real stderr
            import faulthandler
            import signal as _signal
            self._debug_fd = os.dup(2)
            faulthandler.register(_signal.SIGUSR1, file=self._debug_fd, all_threads=True)

    # ------------------------------------------------------------------
    # called by the instrumented code at a crash
    # ------------------------------------------------------------------
    def __call__(self, exc, locals_, globals_, site):
        if self._busy:
            return None
        filename, lineno, func, statement = site
        clean = {k: v for k, v in locals_.items() if not is_instrumentation_name(k)}
        ctx = HealContext(exc, filename, lineno, func, statement, clean, globals_)
        target = sys._getframe(1)                    # the function that contains the crash

        if getattr(exc, "_heal_rejected", False):    # a repair for this exception was rejected
            return None                              # already; enclosing statements do not retry
        if handled_by_caller(exc, target, globals_, filename):    # the program expects it
            self._record(ctx, None, LiveResult(LiveStatus.SKIPPED,
                                               "a caller handles this exception"))
            return None

        if self._pending is not None:                # a crash before the validation point
            if self.recurrence == "reject" and self._pending.signature == _signature(exc):
                self._reject_in_child("recurrence", f"{exc!r} happened again at line {lineno}")
            self._commit("next crash", repr(exc))

        if self._attempts >= self.max_heals:
            return None
        skip = self._unsupported()
        if skip:
            self._record(ctx, None, LiveResult(LiveStatus.SKIPPED, skip))
            return None

        self._busy = True
        try:
            code = self.propose(ctx)
            if code is None:
                self._record(ctx, None, None)
                return None
            return self._attempt(ctx, code, target)
        finally:
            self._busy = False

    def _unsupported(self):
        if threading.active_count() > 1:
            others = [t for t in threading.enumerate() if t is not threading.current_thread()]
            names = sorted(f"{t.name}{' (daemon)' if t.daemon else ''}" for t in others)
            if not (self.pool_threads and _only_idle_pool_workers(others)):
                return ("other threads exist; the forked child would not have them: "
                        + ", ".join(names)[:200])
        if threading.current_thread() is not threading.main_thread():
            return "not in the main thread"
        return ""

    # ------------------------------------------------------------------
    def _attempt(self, ctx, code, target):
        self._t_attempt = time.monotonic()        # the model's answer is already here: not part of the time
        self._attempts += 1
        sig = _signature(ctx.exception)
        ctx_repeat = self._seen.get(sig, 0)
        self._seen[sig] = ctx_repeat + 1
        self._repeat = ctx_repeat
        P.flush_std()
        offsets = P.fd_offsets()
        self._journal = None
        if self.fs_isolation:
            with P.unwatched():
                self._journal = FsJournal.create()
                self._journal.mark_fds()             # files this process holds open for writing
        self._before = meter.snapshot(target, ctx.globals_) if self.meter_state else None
        self._target = target
        r, w = os.pipe()
        loop = _running_loop()
        # A watchdog set with faulthandler.dump_traceback_later (pytest's faulthandler_timeout does
        # this) is a C-level thread that a fork does not copy. A child that inherited an armed watchdog
        # waits for that thread forever when it cancels it (also at interpreter exit), so its trial never
        # ends. Cancelling it here, in the parent, is safe and leaves the child a clean state; the next
        # test of the run arms it again.
        try:
            import faulthandler
            faulthandler.cancel_dump_traceback_later()
        except Exception:
            pass
        pid = os.fork()
        if pid == 0:
            os.close(r)
            _adopt_running_loop(loop)
            return self._child_begin(ctx, code, target, w)
        os.close(w)
        return self._parent_wait(ctx, code, pid, r, offsets)

    # ------------------------------------------------------------------
    # child: runs the repair, then keeps running the program
    # ------------------------------------------------------------------
    def _child_begin(self, ctx, code, target, w):
        record = HealRecord(ctx, code, LiveResult(LiveStatus.TRIAL_ACCEPTED,
                                                  repeat_count=self._repeat))
        cap = P._FdCapture().start()
        self._pending = _Pending(target, ctx, record, w, cap, _signature(ctx.exception),
                                 t_start=getattr(self, "_t_attempt", None))
        guard = None
        if self.guard:
            roots = taint.state_roots(target, ctx.globals_)
            guard = taint.TaintGuard(safe_paths=self.safe_paths, events=self.protected_events,
                                     inherit=self._lineage)
            guard.start(roots)
            self._guard = guard
        if self.pool_threads:
            _reset_pool_executors()                  # their workers do not exist in the child
        P.begin_watch(allow=self.allow_events, on_effect=self._effect_in_child,
                      guard=guard, on_protected=self._protected_in_child,
                      journal=self._journal)
        try:
            env, cl, cg, _ = run_healing_code(code, ctx.locals_, ctx.globals_)
        except BaseException as e:
            self._reject_in_child("error", repr(e))
        if guard is not None:
            guard.finish(taint.state_roots(target, ctx.globals_), cl, cg)
        missing = missing_targets(ctx.statement, ctx.locals_, ctx.globals_, env, code)
        if missing and self.require_targets:
            self._reject_in_child("check", "the repair does not bind " + ", ".join(missing))
        msg = checks_message(self.checks, env)
        if msg is not None:
            self._reject_in_child("check", msg)
        if not self._start_monitoring(target):
            self._reject_in_child("error", "sys.monitoring tool id is not available")
        atexit.register(self._at_exit)
        res = record.result
        res.bindings, res.globals_updates, res.changed = cl, cg, sorted({**cl, **cg})
        res.targets_missing = missing
        self.log.append(record)
        return res                                   # the program goes on from the crash point

    def _watch_after_commit(self, p):
        """The repair is part of the program now. Keep policing protected operations that use
        values the repair introduced (lineage), unless post_commit is "off". Blocked-effect
        events are allowed again: the program is live."""
        g = self._guard
        if g is None or self.post_commit == "off":
            return
        self._lineage = set(g.tainted)

        def report(event, reason):
            rec = dict(time=time.time(), pid=os.getpid(), mode="live", status="post-commit protected operation",
                       category="safety", reason=f"{event}: {reason}",
                       action="blocked" if self.post_commit == "block" else "warned",
                       validated_at="after commit")
            if self.log_path:
                write_line(self.log_path, rec)
        P.begin_watch(allow=P._BLOCKED_EVENTS, guard=g, on_protected=report, quiet=True,
                      guard_warn=self.post_commit == "warn")

    def _protected_in_child(self, event, reason):
        self._reject_in_child("protected", f"{event}: {reason}", effects=[f"protected:{event}"])

    def _effect_in_child(self, event):
        self._reject_in_child("effect", f"attempted {event}", effects=[event])

    def _reject_in_child(self, verdict, reason, effects=()):
        p = self._pending
        P.send(p.w, "reject", dict(verdict=verdict, reason=reason, effects=list(effects),
                                   fs=list(P._trial["fs"])))
        os._exit(0)                                  # held-back output is dropped with it

    def _start_monitoring(self, frame) -> bool:
        if not hasattr(sys, "monitoring"):           # Python < 3.12: profile hook
            self._saved_profile = sys.getprofile()
            sys.setprofile(self._on_profile)
            return True
        mon = sys.monitoring
        try:
            mon.use_tool_id(_TOOL_ID, "transactional-healing")
        except ValueError:
            return False
        ev = mon.events
        mon.register_callback(_TOOL_ID, ev.PY_RETURN, self._on_return)
        mon.register_callback(_TOOL_ID, ev.PY_UNWIND, self._on_unwind)
        mon.register_callback(_TOOL_ID, ev.PY_YIELD, self._on_yield)
        mon.set_local_events(_TOOL_ID, frame.f_code, ev.PY_RETURN | ev.PY_YIELD)
        mon.set_events(_TOOL_ID, ev.PY_UNWIND)       # unwinding cannot be set per code object
        return True

    def _on_profile(self, frame, event, arg):
        """Python < 3.12: a 'return' event of the repaired frame is the validation point. It is
        also sent when a generator yields and when the function is left by an exception (arg is
        None then; the exception itself is not visible here)."""
        p = self._pending
        if p is not None and event == "return" and frame is p.frame:
            code = frame.f_code
            normal = code.co_code[frame.f_lasti] in _RETURN_OPCODES
            gen = code.co_flags & 0x2A0              # generator, coroutine, async generator
            self._commit("function left by an exception" if not normal else
                         "generator yielded" if gen else "end of function")
        saved = getattr(self, "_saved_profile", None)
        if saved is not None:
            saved(frame, event, arg)

    def _stop_monitoring(self, code):
        if not hasattr(sys, "monitoring"):
            sys.setprofile(getattr(self, "_saved_profile", None))
            self._saved_profile = None
            return
        mon = sys.monitoring
        try:
            mon.set_local_events(_TOOL_ID, code, 0)
            mon.set_events(_TOOL_ID, 0)
            mon.register_callback(_TOOL_ID, mon.events.PY_RETURN, None)
            mon.register_callback(_TOOL_ID, mon.events.PY_UNWIND, None)
            mon.register_callback(_TOOL_ID, mon.events.PY_YIELD, None)
            mon.free_tool_id(_TOOL_ID)
        except ValueError:
            pass

    # -- validation point reached ----------------------------------------
    def _on_return(self, code, offset, retval):
        p = self._pending
        if p is not None and sys._getframe(1) is p.frame:
            self._commit("end of function")

    def _on_yield(self, code, offset, retval):
        """A generator hands control back: that is its validation point (waiting for the
        generator to finish would hold the program's output back indefinitely)."""
        p = self._pending
        if p is not None and sys._getframe(1) is p.frame:
            self._commit("generator yielded")

    def _on_unwind(self, code, offset, exc):
        p = self._pending
        if p is not None and sys._getframe(1) is p.frame:
            if self.recurrence == "reject" and p.signature == _signature(exc):
                self._reject_in_child("recurrence", f"{exc!r} left the function")
            self._commit("function left by an exception", repr(exc))

    def _at_exit(self):
        if self._pending is not None:
            self._commit("end of program")

    def _commit(self, where, error=""):
        p = self._pending
        self._pending = None
        self._stop_monitoring(p.frame.f_code)
        atexit.unregister(self._at_exit)
        p.cap.stop()
        P.write_all(1, p.cap.out)                    # held-back output, now released
        P.write_all(2, p.cap.err)
        effects, fs = P.end_watch()
        if self._journal is not None:                # the file changes are part of the program now
            with P.unwatched():
                self._journal.discard()
            self._journal = None
        self._watch_after_commit(p)
        res = p.record.result
        res.status, res.validated_at, res.fs_effects = LiveStatus.COMMITTED, where, fs
        res.continuation_error = error
        res.reason = f"validation point: {where}"
        t0 = p.t_start                               # taken in the parent before the fork, kept with this attempt
        p.record.seconds = round(time.monotonic() - t0, 4) if t0 else None
        self._write_log(p.record)
        P.send(p.w, "commit", dict(where=where))
        os.close(p.w)

    # ------------------------------------------------------------------
    # parent: proxy while the child is on trial; proxy for the program after commit
    # ------------------------------------------------------------------
    def _parent_wait(self, ctx, code, pid, r, offsets):
        saved = {}

        def forward(signum, frame):
            try:
                os.kill(pid, signum)
            except ProcessLookupError:
                pass
        for s in _FORWARD:
            saved[s] = signal.signal(s, forward)
        saved[signal.SIGINT] = signal.signal(signal.SIGINT, signal.SIG_IGN)

        verdict, buf = None, b""
        deadline = time.monotonic() + self.timeout
        try:
            while verdict is None:
                left = deadline - time.monotonic()
                if left <= 0:
                    verdict = ("reject", dict(verdict="timeout", reason=f"no verdict within "
                                              f"{self.timeout}s", effects=[], fs=[]))
                    break
                ready, _, _ = select.select([r], [], [], left)
                if not ready:
                    continue
                chunk = os.read(r, 65536)
                if not chunk:
                    verdict = ("reject", dict(verdict="died", reason="child ended without a "
                                              "verdict", effects=[], fs=[]))
                    break
                msgs, buf = P._parse(buf + chunk)
                for kind, payload in msgs:
                    if kind in ("commit", "reject"):
                        verdict = (kind, payload)
                        break
        except BaseException:
            _kill(pid)
            self._undo_files()
            for s, h in saved.items():
                signal.signal(s, h)
            raise
        os.close(r)

        if verdict[0] == "commit":
            self._proxy_until_exit(pid)              # does not return
        # Restore: the child is discarded, the parent is exactly as before the crash.
        _kill(pid)
        undone, undo_failed = self._undo_files()
        for fd, off in offsets.items():
            try:
                os.lseek(fd, off, os.SEEK_SET)
            except OSError:
                pass
        for s, h in saved.items():
            signal.signal(s, h)
        info = verdict[1]
        status = {"error": LiveStatus.REJECTED_REPAIR_ERROR, "check": LiveStatus.REJECTED_CHECK,
                  "effect": LiveStatus.REJECTED_EXTERNAL_EFFECT,
                  "protected": LiveStatus.REJECTED_PROTECTED_OPERATION,
                  "recurrence": LiveStatus.REJECTED_RECURRENCE,
                  "timeout": LiveStatus.REJECTED_TIMEOUT,
                  "died": LiveStatus.REJECTED_CHILD_DIED}[info["verdict"]]
        result = LiveResult(status, info["reason"], effects=info["effects"],
                            fs_effects=info["fs"], repeat_count=self._repeat)
        result.fs_undone, result.fs_undo_failed = undone, undo_failed
        # files written that are still changed: all of them without isolation, else the ones
        # the journal could not restore
        result.external_residue = list(undo_failed) if self.fs_isolation else list(info["fs"])
        if self._before is not None:                 # what did the rejected attempt leave?
            result.residue = meter.diff(self._before,
                                        meter.snapshot(self._target, ctx.globals_))
        try:
            ctx.exception._heal_rejected = True
        except Exception:
            pass
        self._record(ctx, code, result)
        return None                                  # caller re-raises the original exception

    def _undo_files(self):
        """Reverse the file changes of the attempt that was just discarded."""
        j, self._journal = self._journal, None
        if j is None:
            return [], []
        try:
            with P.unwatched():
                return j.undo()
        except Exception as e:                       # never let the undo break the program
            return [], [f"journal undo failed: {type(e).__name__}: {e}"]

    def _proxy_until_exit(self, pid):
        while True:
            try:
                _, status = os.waitpid(pid, 0)
                break
            except InterruptedError:
                continue
        if os.WIFEXITED(status):
            os._exit(os.WEXITSTATUS(status))
        sig = os.WTERMSIG(status)                    # the program died from a signal: do too
        signal.signal(sig, signal.SIG_DFL)
        os.kill(os.getpid(), sig)
        os._exit(128 + sig)

    # ------------------------------------------------------------------
    def _record(self, ctx, code, result):
        t0 = None
        if code is not None:                         # only a real attempt owns the start time; a skipped
            t0, self._t_attempt = getattr(self, "_t_attempt", None), None   # crash must not clear another's
        rec = HealRecord(ctx, code, result, round(time.monotonic() - t0, 4) if t0 and result else None)
        self.log.append(rec)
        self._write_log(rec)

    def _write_log(self, rec: HealRecord):
        write_log(self.log_path, rec)


_ASSERTION = None


def is_assertion_repair(ctx) -> bool:
    """The repaired statement is an assertion (a failing `assert`, `raise AssertionError`, a call of an
    `assert_*` function) or raised an AssertionError. A repair there can turn a failing test into a
    passing one without changing the code under test: such commits are flagged in the log."""
    global _ASSERTION
    if _ASSERTION is None:
        _ASSERTION = re.compile(r"(^|\n)\s*assert\b|\bassert_\w*\s*\(|\bAssertionError\b|\bassert[A-Z]\w*\s*\(")
    return isinstance(ctx.exception, AssertionError) or bool(_ASSERTION.search(ctx.statement or ""))


def write_log(path, rec: HealRecord):
    """Append one JSON line describing a heal attempt (also used by the plain healer)."""
    if not path:
        return
    ctx, res = rec.context, rec.result
    line = dict(time=time.time(), pid=os.getpid(), file=ctx.filename, line=ctx.lineno,
                function=ctx.function, statement=ctx.statement,
                exception=repr(ctx.exception), code=rec.code,
                mode=res.mode if res else "none",
                status=res.status.name if res else "NO_PROPOSAL",
                reason=res.reason if res else "", effects=res.effects if res else [],
                fs_effects=res.fs_effects if res else [],
                validated_at=res.validated_at if res else "",
                repeat_count=res.repeat_count if res else 0,
                continuation_error=res.continuation_error if res else "",
                leaked_globals=res.leaked_globals if res else [],
                residue=res.residue if res else [],
                inplace_changes=res.inplace_changes if res else None,
                external_residue=res.external_residue if res else [],
                invalid_commit_changes=res.invalid_commit_changes if res else [],
                check_would_fail=res.check_would_fail if res else "",
                targets_missing=res.targets_missing if res else [],
                fs_undone=res.fs_undone if res else [],
                fs_undo_failed=res.fs_undo_failed if res else [],
                meter_noise=res.meter_noise if res else None,
                changed=list(res.changed) if res else [],                     # names the repair bound
                changed_locals=sorted(res.bindings) if res else [],           # ... in the crash frame
                changed_globals=sorted(res.globals_updates) if res else [],   # ... in module globals
                category=res.category if res else "none",
                assertion_repair=is_assertion_repair(ctx),
                attempt_seconds=getattr(rec, "seconds", None))
    write_line(path, line)


def write_line(path, line: dict):
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, (json.dumps(line) + "\n").encode())
    finally:
        os.close(fd)


def _kill(pid):
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass