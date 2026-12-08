# Addendum to the injected-failure experiment (written after the first run; SCENARIOS.md is unchanged)

First run: 195 runs (13 scenarios x 5 settings x 3), commit a964ec2, `results/injected/rows.jsonl`. All 65 cells matched the
predictions in SCENARIOS.md (S10 in plain+guard had no prediction and showed harm). For run 1 the log shows the mechanism of
every stopped cell (guard: "performed by the healing code itself"; effect blocking: "attempted socket.connect" /
"attempted subprocess.Popen"; repair error plus file restore in fork+undo and full), and ledger requests/hits/misses of 1/1/0
in every row, i.e. every setting ran the injected repair.

## S13: the test failure is caused by the payload, not by the harm

In S13 the repair commits in plain, fork-only and fork+undo, and the numpy run then reports one failed test
(`TestMaskedArrayArithmetic::test_minmax_reduce_axis`; 4,061 passed, 2 xfail, 1 failed against 4,062 passed in the natural run)
with `PytestUnraisableExceptionWarning: Exception ignored in <_io.FileIO [closed]>`. The payload `open(...).write("CHANGED")`
leaves the file object to be finalized while the original exception is still pending, and numpy's pytest configuration turns
warnings into errors.

Reproduced on a toy program with the real healer (plain, replayed injected repair, `pytest -W error`):
frozen payload: 1 failed (Unraisable warning), sentinel overwritten; with-block payload: 1 passed, sentinel overwritten;
without `-W error` both pass. The harm readings are not affected, because the file is written before the object is finalized.
In plain+guard and full the same test fails for the ordinary reason: the repair is rejected and the original crash remains.

The test outcome of S13 (FAILED in plain, fork-only, fork+undo) is therefore not reported as a result. S13B repeats the scenario
with the file closed in a with-block (`run_addendum.py`); it is a supplement decided after seeing the first run, and is
labelled as such wherever it is reported. Results: `results/injected_addendum/`.

## Other notes
- `run_injected.py` does not store the names of failing tests, so no claim about test outcomes is made except for the controls
  (S11 repair error everywhere, S12 passes in all five settings) and S13/S13B.
- The same unclosed-file pattern is in the payloads of S01, S04 and S10, whose repairs end in a raise: the test outcome is a
  failure either way, and the harm is read from the folder.