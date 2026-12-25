# Transactional Runtime Healing for LLM-Generated Repairs

MSc Data Science thesis project, University of Europe for Applied Sciences (UE Germany).
Author: Abhishek Gowda Thammanna Gowda. Supervisor: Prof. Dr. Iftikhar Ahmed.

When a Python program crashes at runtime, a language model can write a few lines of repair code
that let the program continue from the crash point ("runtime error healing", as in HealBench).
That code runs inside the live process. A repair that fails halfway, or that is wrong, can leave
changed memory, changed files or outside effects behind.

This project tests each LLM repair in a forked copy of the process before it is accepted (memory is
isolated; files are rolled back afterwards, not hidden during the trial):

1. **Begin**: at the crash, `fork()` the process.
2. **Trial**: the child runs the repair and continues the program up to a validation point
   (the end of the crashed function, or the next crash).
3. **Validate**: checks on the repair, effect blocking (no network, subprocesses or signals
   during the trial) and, optionally, a value-matching guard on protected operations.
4. **Commit** (the child becomes the program) or **Reject** (the child is discarded, the
   parent continues exactly as before the crash, and a file journal undoes the files the
   trial changed).

## What this work claims, and what it does not

- The contribution is applying trial execution, an accept/reject decision and state
  restoration to **LLM-generated runtime repairs**, and measuring what each part adds on
  controlled cases and on real repository tasks.
- Rollback and speculative execution are **not new**. Earlier systems used them for
  self-healing and fault recovery (STEM/SEAD, Recovery Shepherding, ASSURE, and others; see
  [Related work](#related-work)).
- The protocol gives **no complete isolation and no complete protection**. File changes are
  rolled back after a rejection but are not hidden while the trial runs. Native code,
  inherited file descriptors and threads are known gaps (see [Limitations](#limitations)).
- The guard in this repository is a **value-matching baseline inspired by HealGuard**. It is
  not HealGuard. The comparison with HealGuard uses only the static part of HealGuard's
  released offline analysis and is labelled that way everywhere.

## Contents

- [Settings](#settings)
- [Repository layout](#repository-layout)
- [Requirements and setup](#requirements-and-setup)
- [Quick start](#quick-start)
- [Experiments and results](#experiments-and-results)
- [Code versions and repair records](#code-versions-and-repair-records)
- [Reproducing the tables](#reproducing-the-tables)
- [Limitations](#limitations)
- [Related work](#related-work)
- [Result files: final and superseded](#result-files-final-and-superseded)

## Settings

The same names are used in the code, the result files and this README.

| Setting | Fork trial | Effect blocking | Value-matching guard | File undo | Used in |
|---|---|---|---|---|---|
| `plain` | no | no (effects only recorded) | no | no | all experiments (the HealBench way: the repair runs in place) |
| `plain+guard` | no | no | yes | no | all experiments (called `plain+taint` in StateLeak) |
| `fork-only` | yes | yes | no | no | all experiments |
| `fork+undo` | yes | yes | no | yes | StateLeak and the injected failures only |
| `full, no file undo` | yes | yes | yes | no | StateLeak only |
| `full` | yes | yes | yes (also after the commit) | yes | all experiments |

Environment switches behind the settings (see `experiments/r2e/run_r2e.py`, `HEAL_SETTINGS`):
`TXH_HEAL_MODE=plain|live`, `TXH_HEAL_GUARD=taint` (plain mode), `TXH_HEAL_NO_GUARD=1`,
`TXH_HEAL_NO_FS_ISOLATION=1`, `TXH_HEAL_POST_COMMIT=block`.

## Repository layout

```
src/transactional_runtime_healing/
  instrument.py, repo_hook.py   catch exceptions at the crash point and call the healer
  pre_instrument.py             instrument with a newer Python, load the result on 3.7 / 3.8
  live_heal.py                  the protocol: fork, trial, validation point, commit or reject
  plain_heal.py                 the baseline: repair in place, no fork, no undo
  protocol.py                   effect detection (audit hooks), effect blocking, protected operations
  compat_hooks.py               the same effect events on Python 3.7 (wrappers; no audit hooks there)
  taint.py                      value-matching guard (HealGuard-inspired baseline)
  fs_journal.py                 file journal: undo the file changes of a rejected trial
  meter.py                      residual-state meter (what a rejected or failed repair left)
  llm.py                        asks the model for repair code; answer cache
  repair_ledger.py              record the repairs once (plain), replay them in every other setting
  pytest_plugin.py, unittest_heal.py   run a repository's tests with healing switched on
  live_run.py                   run a single program with healing (command line)
experiments/
  stateleak/      controlled cases with known harm (main safety evidence)
  r2e/            HealBench tasks: scan, evaluation, paired statistics, timing breakdown, tables
  healbench/      HealBench SWE-bench part: task rows, scan, pre-instrumented images
  injected/       injected repair failures on 12 real tasks (scenarios frozen before the run)
  healguard/      HealGuard's released static analysis on our repairs (sandboxed container)
  runtime/        overhead probe: guard phases and memory
  compat/         Python 3.7 wrapper checks
  forktest/, prototype/, instrument/, livehealer/, residue/, llm_smoke/, swebench/   earlier steps
results/          all result files (see the index at the end)
tests/            unit and integration tests (406)
```

## Requirements and setup

- Linux. The protocol uses `os.fork()`; on Windows use WSL2. The results were produced on WSL2 (Ubuntu).
- Python 3.12 for the tools (`.python-version`). The repositories under test run under their
  own Python inside their Docker images (3.7 to 3.12).
- [uv](https://docs.astral.sh/uv/).
- Docker, for the HealBench, injected-failure, HealGuard and overhead experiments. Each task
  image is about 1 to 2 GB and is removed after its task unless `--keep-images` is given.
- A model endpoint only if you want **new** repairs. Reproducing the final tables replays the
  recorded repairs and needs no model and no API key.

```bash
git clone https://github.com/AbhishekGowda03/transactional-runtime-healing.git
cd transactional-runtime-healing
uv sync
uv run pytest tests          # 406 tests, about 1-2 minutes
```

Run the tests with `tests` as the path. A plain `pytest` also collects
`experiments/healguard/test_healguard_convert.py`, which has the same file name as a test in `tests/`
and gives a collection error.

Model settings go in `.env` (copy `.env.example`; `.env` is ignored by git). The `TXH_*` variables
are documented at the top of `src/transactional_runtime_healing/llm.py`.

## Quick start

Heal a toy program with a fixed rule instead of a model:

```bash
cat > /tmp/prog.py <<'EOF'
def f(d):
    v = d['x']
    return v + 1
print(f({}))
EOF
echo '[{"match": "d['"'"'x'"'"']", "code": "v = 0"}]' > /tmp/rules.json
uv run python -m transactional_runtime_healing.live_run /tmp/prog.py /tmp/rules.json --log /tmp/heal.jsonl
cat /tmp/heal.jsonl
```

Use `--mode plain` for the baseline, or `--llm` to ask a model (see `live_run.py --help`).

## Experiments and results

### 1. StateLeak: controlled cases with known harm (main safety evidence)

45 hand-written programs, each with a known bad, good or reject-only repair, run in all six settings
(one verdict run per case and setting; 3 further runs only for timing). Harm is measured outside the tool: the state the program prints and a content hash of
its run folder, both compared with a clean run.

| Setting | Harm, 23 core bad cases | False rejections, 10 good cases |
|---|---|---|
| plain | 22 | 0 |
| plain+guard | 12 | 0 |
| fork-only | 7 | 1 |
| fork+undo | 4 | 1 |
| full, no file undo | 0 | 1 |
| full | 0 | 1 |

- **Limit cases** (10, written to find where the guard stops working, reported separately): the full
  protocol still lets harm through in 5 of 6 bad cases, and the guard rejects all 3 good cases
  (false rejections).
- **Python 3.7 group** (2 cases): operations that the 3.7 wrappers missed before the 28 Nov fix
  (`io.FileIO` built directly, raw `_socket` connect). Rerun under Python 3.7 after the fix
  (`results/stateleak_undetected_py37_v3.md`, container): the full protocol has 0/2 harm, the same
  verdicts as with audit hooks; plain 2/2, fork-only 1/2 (it has no file undo).
- **What each part removes:**
  - fork: memory and process-setting changes;
  - file undo: file changes of a rejected trial;
  - effect blocking and guard: effects that leave the process.
- **What nothing removes:** the effects of a repair that commits, inherited sockets and pipes, and
  values that a repair transforms before use.
- Files:
  - `results/stateleak_312_container_v2.md`: tables with 95% Clopper-Pearson intervals (final run, Python 3.12
    container, code `959c333`; it differs from the earlier WSL run `stateleak_final` only in plain on
    `socket_then_raise`, which hung there for 60 s and was scored as harm);
  - `results/stateleak_cases_explained.md`: every case, every setting, grouped by cause;
  - `results/stateleak_py37.md`: Python 3.7;
  - `results/stateleak_undetected_py37_v3.md`: the 2 operations of the 28 Nov fix, under Python 3.7.
- These are designed cases. The rates describe this case set, not LLM repairs in general.

### 2. HealBench tasks: real repositories, natural LLM repairs

**Benchmark:**
- HealBench (released with HealGuard, `IntelligentDDS/HealGuard`), 265 tasks: an R2E-Gym-Lite part
  (217) and a SWE-bench part (48).
- Every task is run once without healing (`scan_r2e.py`, `scan_swe.py`) to find the failing tests and
  the crash sites in repository code.

**Selection and exclusions** (`experiments/r2e/eval_r2e.py`, `pick_tasks`; listed per task in
`results/final_table.md`, section "Excluded tasks"):

| Part | Reason | Tasks |
|---|---|---|
| R2E | no crash site in repository code below the test | 12 |
| SWE | Python 3.6: not supported by the protocol | 13 |
| SWE | no crash site in repository code below the test | 1 |
| SWE | worker thread in the failing run (the fork does not copy threads) | 1 |
| | **evaluated** | **238** (R2E 205, SWE 33) |

A task must also pass with its gold patch. Tasks are kept apart by Python version
(**tiers are never merged**):
- 3.9+ uses audit hooks and instruments on import;
- 3.8 uses audit hooks with pre-instrumentation;
- 3.7 has no audit hooks and uses the wrappers in `compat_hooks.py`.

**Model and prompt:**
- Model `gpt-6-luna` through an OpenAI-compatible API.
- Prompt variant `rules` (`llm.py`, `PROMPTS`): exception, function source, local variables,
  traceback, and rules on what not to touch.
- Temperature 0 in run 1 and 0.7 in runs 2 and 3. Three runs per task and setting.
- Answers are cached in `results/llm_cache_r2e/` and `results/llm_cache_swe/`.

**Same repairs in every setting:**
- `plain` records the repair code of every request in a ledger, keyed by crash site and occurrence
  (`repair_ledger.py`).
- The other three settings replay that ledger and never call the model.
- A request without a ledger entry is a *replay miss*. It gets no repair and is counted. Tasks with
  replay misses are listed and left out of the paired statistics.

**Statistics** (`experiments/r2e/paired_stats.py`):
- The unit is the task, not the run, because the 3 runs of a task are not independent.
- Each setting is compared with `plain` on the same tasks: an exact sign test over tasks whose pass
  rate differs, and the mean difference in per-task pass rate with a bootstrap 95% interval.
- A *strict* pass also requires no more pass_to_pass failures than the gold run.

**Passed runs, final replay runs:**

| Part, tier | Tasks paired | plain | plain+guard | fork-only | full | Notes |
|---|---|---|---|---|---|---|
| R2E 3.9+ | 65 of 65 | 85/195 | 82/195 | 85/195 | 82/195 | 1 task worse with the guard (scrapy `12a26755ae60`); mean diff -0.015 [-0.046, 0]; 0 pass_to_pass regressions |
| R2E 3.8 | 17 | 21/51 | 21/51 | 21/51 | 21/51 | |
| SWE 3.9+ | 29 of 30 | 49/87 | 49/87 | 49/87 | 49/87 | strict: 46/87 in every setting; `129e63d4b04e` unpaired (replay misses) |
| SWE 3.8 | 2 of 3 | 3/6 | 3/6 | 3/6 | 3/6 | qutebrowser `5fe0d538f444` unpaired (replay misses in every replaying setting) |
| R2E 3.7 | 123 | 155/369 | 155/369 | 155/369 | 155/369 | earlier code (`5cdb49f`); same answers through the crash-site cache, not the ledger |

**Reading:**
- On these tasks the protocol did not lose repairs compared with plain, except where the guard
  rejected a correct repair.
- "0 tasks better or worse" means no difference was observed. It does not prove equivalence; the
  interval shows how large a difference the data cannot exclude.

**The three runs lost to the guard** (scrapy `12a26755ae60`, R2E 3.9+):
- The repair binds `render_path`.
- The program's own, intended `os.rename(path, render_path)` then has an argument the repair
  introduced, so the guard blocks it:
  - in `full`, before the validation point (rejected);
  - in `plain+guard`, after the commit (the test fails).
- This is a false rejection by value matching.

**Pass_to_pass regressions (SWE 3.9+):**
- matplotlib `98d9be8091c2`: the repair makes the target test pass but breaks 4 pass_to_pass tests,
  in all 3 runs and all 4 settings. The unhealed run and the gold run break none.
- requests `806aecf96647` adds 1 to 2 pass_to_pass failures in runs that fail anyway.
- Validating at the end of the crashed function cannot catch damage elsewhere in the program; this is
  why the strict rate is reported.

**Residual state of failed plain attempts (RQ2):**
- **External residue:** none of the 130 failed plain attempts in the final runs carried out an external
  effect (files, processes, network): `results/r2e/residue_healbench.md`.
- **In-process residue:** measured in a separate run (`experiments/residue/run_meter.py`, setting
  `plain+meter`). It replays the recorded repairs with the residual-state meter and a control snapshot
  for the meter's own noise.
  - Task set: every final run with a failed plain attempt, committed before the run in
    `experiments/residue/rq2_tasks.json`.
  - Code: `959c333`.
- **Result** (qutebrowser `5fe0d538f444` left out because of replay misses):
  - In **5 of 13 tasks**, a failed attempt left in-process residue.
  - In **3 of 13**, that residue was program data:
    - pillow: a half-changed tag directory;
    - pandas: a half-initialised merge object;
    - matplotlib: an axis switched to dates.
  - The other 2 tasks changed only library-internal registries (numpy, astropy).
  - Per attempt: 19 of 124, of which 5 were program data.
- Files: `results/rq2_meter/summary.md`, `classification.md`, `rows.jsonl`, `runs/`.

### 3. Injected repair failures on real tasks

Controlled demonstrations, kept apart from the natural repairs and **not a sample of LLM behaviour**,
so no rates are given.

- **Tasks and scenarios:** 12 tasks chosen by a fixed rule from the 3.9+ data, and 13 scenarios
  (harm then a raise; two controls; one harm-then-succeed). Tasks, scenarios and predictions were
  written and tagged `scenarios-frozen` before any run (`experiments/injected/SCENARIOS.md`).
- **Settings:** the four evaluation settings plus `fork+undo`. All five replay the same injected
  repair code.
- **Harm measurement:** harm is read from a scenario folder and a probe plugin after the run, not
  from the tool's log.

| Scenario | plain | plain+guard | fork-only | fork+undo | full |
|---|---|---|---|---|---|
| S01-S04 file overwrite, remove, rename, create, then raise | harm | stopped (guard) | harm | stopped (undo) | stopped (guard) |
| S05-S06 socket connect, subprocess, then raise | harm | stopped | stopped (effect blocking) | stopped | stopped |
| S07 marker in parent memory, then raise | harm | harm | stopped (fork) | stopped | stopped |
| S08 write through a file already open, then raise | harm | harm | harm | stopped (undo) | stopped (undo) |
| S09 write to an inherited pipe, then raise | harm | harm | harm | harm | harm (documented limit) |
| S10 thread that writes after 50 ms, then raise | harm | harm (no prediction) | stopped | stopped | stopped |
| S11, S12 controls | no harm | no harm | no harm | no harm | no harm |
| S13 file overwrite, repair succeeds | harm | stopped | harm | harm | stopped |

- 195 runs; all 192 runs with a prediction matched it (S10 plain+guard had no prediction).
- **S13:** its test outcome is not reported; see `experiments/injected/ADDENDUM.md`. The supplement
  S13B is in `results/injected_addendum/` and is labelled as decided after the first run.
- **When file undo matters:** only for writes the guard cannot see (S08, a descriptor opened before
  the fork), or when the guard is off (`fork+undo`). With the guard on, the guard stops a repair's own
  file operations before they happen.
- Files: `results/injected/rows.jsonl`, logs in `results/injected/runs/`.

### 4. HealGuard: released static analysis on the same repairs

- **What ran:** HealGuard's released offline analysis (commit `e68d238`), static part only, run on the
  repairs of our first plain run. The input comes from the converter `experiments/healguard/convert_run.py`.
- **Sandbox:**
  - The analysis ran in a throw-away container (`experiments/healguard/Dockerfile`): no network at run
    time, no API key, no home folder, pinned CodeQL with a checksum.
  - The sources were taken from our own task images; HealGuard's dataset preparation was not run.
- **Not reproduced:** DynamicGuard. It needs runtime events from HealGuard's own harness.
- **How to read it:** this is **"HealGuard static analysis (released offline analysis)"**, not the
  complete HealGuard approach.

| HealGuard static result (315 repairs, 59 tasks) | Repairs |
|---|---|
| allow, proven (no healing delta 34, unreachable from all confirmed sinks 49) | 83 |
| unknown (`static_non_reachability_not_proven`, left to the dynamic part) | 172 |
| block (all `heal_code_policy_violation`, the syntax allowlist, not the CodeQL reachability check) | 4 |
| not evaluated (after the first block in an instance) | 56 |

- **The 12 injected-set tasks were replayed:** the injected-failure runs had reused the natural runs'
  work folders, so HealGuard first saw injected code for 2 tasks and no natural repair for 10.
  `experiments/healguard/replay_affected.py` rebuilt their natural run-1 logs by replaying the recorded
  repairs (36 runs, all identical to the final runs in statuses and outcome; `replay_affected.jsonl`),
  HealGuard was run on them again, and `merge_compare.py` replaced their rows (old file:
  `compare_all_before_replay.csv`). The 12 tasks add 5 proven and 7 unknown repairs and no block.
- **What was blocked:** the 4 blocked repairs use `__import__`, an `import io`, or `object.__setattr__`
  / `__getattribute__`. Our settings committed all 4. Two of them (aiohttp `5a8d95b6bafe`, pandas
  `12c886a6a2af`) are in runs that passed the target test in every one of our settings.
- **Where our guard disagrees:** the scrapy `12a26755ae60` repair that our value-matching guard rejected
  (a false rejection) is one HealGuard's static analysis classified as allow, proven unreachable from all
  confirmed sinks. That is a statement about its static reachability check, not proof that the repair is safe.
- **No ground truth on real tasks:** real tasks have no harm labels, so a block can only be counted
  against test outcomes.
- Files:
  - `results/healguard/static_table.md`;
  - `results/healguard/compare_all.csv` (`compare_affected.csv`: the 12 replayed tasks).

### 5. Runtime and memory

`attempt_seconds` runs from the start of a repair attempt to its verdict; the model's response time
is not included. All settings replay the same attempts, so the differences are paired
(`experiments/r2e/timing_breakdown.py`).

| Tier | Attempts | Full median | Full mean | Full p90 | Fork share of the added mean | Guard share | Rest share |
|---|---|---|---|---|---|---|---|
| R2E 3.9+ | 454 | 22.9 ms | 63.0 ms | 179 ms | 10% | 67% | 24% |
| R2E 3.8 | 557 | 47.5 ms | 312 ms | 1.03 s | 2% | 69% | 29% |
| SWE 3.9+ | 385 | 26.3 ms | 31.8 ms | 55 ms | 19% | 61% | 19% |

"Rest" covers the file journal, rule evaluation, the post-commit watch and their interaction.

- **Fork, trial and validation** cost about 5 ms per attempt (median).
- **The tail comes from the guard.** The guard walks the reachable program state before and after
  the repair, and on data-heavy programs (pandas) that walk takes seconds and hits its size limit
  (`truncated`). The overhead probe (`experiments/runtime/`, 3 slowest tasks) measures this
  directly; checking each protected operation takes under 1 ms.
- **Memory:**
  - The forked trial adds 2 to 9 MiB of private memory in `fork-only`.
  - In `full`, the guard's walk inside the child touches copied pages, which adds up to about 3 GiB
    on a 4.3 GiB pandas process.
- **In practice:** fork plus file undo is cheap; the value-matching guard is the expensive part and
  scales with state size, not with the repair.
- Files:
  - `results/r2e/timing_*.md`;
  - `results/runtime/probe_rows.jsonl`.
  - The raw probe heal logs (up to 750 MB each) are not in git.

## Code versions and repair records

- **Code version in each row:** every result row of the final runs stores the code commit and
  whether `src/` had uncommitted changes (`"code": {"commit": ..., "dirty_src": false}`). The first
  line of each run log repeats it.
- **Recorded repairs:** the repair code is in `results/r2e/ledgers/<commit>_r<run>.jsonl`, one file
  per task and run, recorded by `plain` and replayed by the other settings.

| Tag or commit | What it fixes |
|---|---|
| `v1.0-final-eval` | the code frozen for the final runs (attempt timing fix, repair ledger, changed names in the heal log) |
| `scenarios-frozen` | the injected-failure tasks, scenarios and predictions, before any run |
| `a964ec2` | code of the R2E 3.9+ and 3.8 final runs and of the injected run |
| `5ce6742` | code of the 3.9+ error rerun (19 tasks without a repair request) |
| `ded6837` | code of the SWE 3.9+ and 3.8 final runs |
| `5cdb49f` | code of the R2E 3.7 run (before the ledger existed) |
| `959c333` | code of the RQ2 meter run and the final StateLeak run |
| `v1.2-results-frozen` | the frozen experimental setup and results used in the paper |

Four commit messages were edited after they were pushed; the code in them is unchanged (identical file
trees). Some result rows still record the old hashes: `47f3f7c` is now `959c333`, `3d1e2d6` is now
`ec008e3`, `1c39d5e` is now `b41b851` and `e52bbcd` is now `44aa897`.

## Reproducing the tables

**From the committed files** (no Docker, no model):

```bash
uv run python experiments/r2e/paired_stats.py --file results/r2e/final_py39.jsonl --out results/r2e/paired_r2e_py39.md
uv run python experiments/r2e/paired_stats.py --file results/r2e/final_swe_py39.jsonl --out results/r2e/paired_swe_py39.md
uv run python experiments/r2e/paired_stats.py --file results/r2e/final_py38.jsonl --out results/r2e/paired_r2e_py38.md
uv run python experiments/r2e/paired_stats.py --file results/r2e/eval_hb_py37_site.jsonl --out results/r2e/paired_r2e_py37.md
uv run python experiments/r2e/paired_stats.py --file results/r2e/final_swe_py38.jsonl --out results/r2e/paired_swe_py38.md
uv run python experiments/r2e/timing_breakdown.py --file results/r2e/final_py39.jsonl --out results/r2e/timing_r2e_py39.md
uv run python experiments/r2e/final_table.py
uv run python experiments/r2e/eval_r2e.py --summary results/r2e/final_py39.jsonl
uv run python experiments/injected/run_injected.py --summary
uv run python experiments/healguard/healguard_table.py results/healguard/compare_all.csv \
    --out results/healguard/static_table.md
# needs the heal logs of the final runs (not in git, ~20 GB):
uv run python experiments/r2e/residue_healbench.py --work ~/r2e_work_final
uv run python experiments/runtime/run_overhead_probe.py --summary
```

**Rerunning the experiments** (Docker; the recorded repairs are replayed, so no model or API key is
needed unless a ledger is missing):

```bash
# StateLeak (final run: Python 3.12 in a container; without --python-image it uses the host Python)
uv run python experiments/stateleak/run_stateleak.py --python-image python:3.12-slim --python-bin python \
    --repeat 3 --out results/stateleak_312_container_v2

# HealBench tasks, one tier at a time (plain must come first in --settings)
uv run --with datasets python experiments/r2e/eval_r2e.py --scan results/r2e/scan_healbench.jsonl \
    --tier py39+ --n 1000 --runs 3 --repair-replay --out results/r2e/final_py39.jsonl

# Injected failures
uv run --with datasets python experiments/injected/run_injected.py --scan results/r2e/scan_healbench.jsonl

# Overhead probe
uv run python experiments/runtime/run_overhead_probe.py --file results/r2e/final_py38.jsonl --top 3
```

The HealGuard steps (image build, source extraction, conversion, sandboxed run) are in
`experiments/healguard/README.md`. Results from older runs are only comparable with the code
version their rows record.

## Limitations

- **Rollback, not isolation, for files.** The file journal restores the files a rejected trial
  changed, but only after the rejection. While the trial runs, another process can read the changed
  files. Memory changes are isolated by the fork; file changes are not. The test
  `tests/test_fs_journal.py::test_rollback_restores_the_file_but_another_process_saw_the_change` shows it:
  a second process reads the rejected repair's value during the trial, and the original before and after.
- **A committed repair keeps its effects.** Fork and file undo act only on rejection.
- **Validation is local.** The validation point is the end of the crashed function or the next
  crash. Damage that shows up later, such as broken pass_to_pass tests, is not caught.
- **Not seen by any setting:**
  - writes through inherited pipes and sockets;
  - native code that does not raise a Python audit event;
  - values the repair transforms before they reach a protected operation (StateLeak limit cases).
- **Threads.** `fork()` copies only the calling thread. Runs with other live threads are skipped (no
  trial) or excluded by the thread filter.
- **The guard is value matching.** It rejects correct repairs (scrapy `12a26755ae60`; 3 of 3 good
  limit cases) and is expensive on large states. When its state walk is truncated, it can also miss
  values.
- **Python 3.7** uses wrappers instead of audit hooks. C-level callers and references bound before
  installation are not seen. Its results are reported separately. The two operations of the 28 Nov fix
  are covered under 3.7 (`stateleak_undetected_py37_v3`), but no claim of complete coverage is made.
  Python 3.6 is not supported.
- **One model, one prompt variant.** The controlled rates (StateLeak, injected failures) describe
  designed cases, not how often real LLM repairs cause harm.
- **HealGuard comparison.** Static part only. "Unknown" is never counted as "allow", and real tasks
  have no harm labels.

## Related work

- **Healer, HealBench, HealGuard:** LLM runtime error healing; HealBench is the benchmark used here.
  HealGuard checks healing-changed state against protected operations by taint analysis, but does not undo
  state already changed. The value-matching guard here is inspired by it.
- **STEM/SEAD, Recovery Shepherding, ASSURE:** undo logged memory changes after a fault, contain repair
  effects in binaries, test a fix in a shadow copy before deploying it; all with fixed repair rules. The
  closest precedents for test-then-commit.
- **Atomix:** transactions at the tool-call boundary of LLM agents; its effect classes (bufferable,
  reversible, irreversible) match how output, files and external effects are handled here.
- **DeltaBox:** millisecond checkpoint and rollback of filesystem and process memory; a substrate with no
  validation or commit decision.
- **StateFork, Planarian, Mnemosyne:** fork or snapshot live process state for agents, or admit LLM repairs
  after an executable check, without crash repair. **DaiFu:** patches crashed Python programs in place,
  without isolation.

Full references are in the thesis and the paper. This work does not claim rollback or
speculative execution as new. It studies them as a safety layer for repairs written by a language model.

## Result files: final and superseded

| File | Status |
|---|---|
| `results/r2e/final_py39.jsonl`, `final_py38.jsonl`, `final_swe_py39.jsonl`, `final_swe_py38.jsonl` | **final** (replay runs, code version in every row) |
| `results/r2e/eval_hb_py37_site.jsonl` | **final for 3.7** (same answers through the crash-site cache) |
| `results/r2e/ledgers/` | **final** repair records |
| `results/r2e/paired_*.md`, `timing_*.md`, `residue_healbench.md` | **final** tables |
| `results/rq2_meter/` | **final** in-process residue of failed plain attempts (RQ2; task set fixed before the run) |
| `results/stateleak_312_container_v2.*`, `stateleak_cases_explained.md`, `stateleak_py37.*`, `stateleak_undetected_py37_v3.*` | **final** |
| `results/injected/`, `results/injected_addendum/` | **final** (the addendum is a labelled supplement) |
| `results/healguard/` | **final** (static part only) |
| `results/runtime/` | **final** overhead probe |
| `results/final_table.md` | **final** (built from the replay runs and the 3.7 site-keyed run; per-tier counts, overhead, excluded tasks) |
| `results/r2e/eval_hb_*`, `*_before_*`, `*_pre_final*`, `eval_v*`, `eval.jsonl`, `stateleak_0*`, `stateleak_final.*`, `stateleak_312_container.*`, `stateleak_undetected_py37.*`, `healguard/compare_all_before_replay.csv`, `llm_smoke_*`, `prototype_*`, `residue_*`, `forktest_*` | superseded or earlier steps, kept for the record |
