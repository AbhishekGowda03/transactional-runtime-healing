# Transactional Runtime Healing for LLM-Generated Repairs: consolidated results

Author: Abhishek Gowda Thammanna Gowda. Supervisor: Prof. Dr. Iftikhar Ahmed.
Status: 18 December 2026. All numbers are taken from the committed result files named in each section.

## 1. Summary

The approach tests an LLM-generated runtime repair in a forked copy of the process. It then accepts the repair, or rejects it and restores the state from before the repair (memory through the fork, files through a journal). It was evaluated in four ways:

- controlled cases with known harm (StateLeak);
- natural LLM repairs on real repository tasks (HealBench);
- injected repair failures on real tasks;
- HealGuard's released static analysis, run on the same repairs.

Main findings:

1. **Safety on designed cases.** In 23 harmful core cases, harm remained in 23 with plain repair, in 12 with the value-matching guard alone, and in 7 with the fork alone. With the full protocol, no harm remained. Each component removes a different kind of harm (Section 4.3).
2. **No repairs lost on real tasks, except through the guard.** On 236 paired HealBench tasks, the fork and file undo changed no task's outcome. The guard turned one task (3 runs, scrapy) from pass to fail by rejecting a correct repair.
3. **The benefit of rollback shows on real code only with known harm.** Natural LLM repairs on these tasks caused no observable harm. With injected failures on 12 real tasks, all 13 frozen predictions were confirmed in all 195 runs. These include the cases where file undo is the only component that helps, and one case (an inherited pipe) where nothing helps.
4. **Validation is local.** On the SWE-bench part, 5 runs in 2 tasks pass their target test but break previously passing tests. This happens in every setting.
5. **Cost.** Fork, trial and validation add about 5 ms per repair attempt (median). The value-matching guard causes 61–69% of the added time and all of the long tail (up to 14 s on pandas). Its cost grows with the size of the program's state, not with the repair.
6. **HealGuard static analysis** proved 78 of 305 repairs safe and blocked 4. It left 167 unknown (its static part cannot decide them; the released design leaves them to the dynamic part, which was not reproduced), and 56 were not evaluated. All 4 blocks come from its syntax allowlist, not from its reachability analysis.

What is not claimed:
- Rollback and speculative execution are not new.
- File changes are rolled back, not isolated.
- The protocol gives no complete protection against unsafe repairs.
- The controlled rates describe designed cases, not LLM repairs in general.

## 2. Setup

### 2.1 Settings

| Setting | Fork trial | Effect blocking | Value-matching guard | File undo | Used in |
|---|---|---|---|---|---|
| `plain` | no | no | no | no | all (repair runs in place, the HealBench way) |
| `plain+guard` | no | no | yes | no | all |
| `fork-only` | yes | yes | no | no | all |
| `fork+undo` | yes | yes | no | yes | StateLeak, injected |
| `full, no file undo` | yes | yes | yes | no | StateLeak |
| `full` | yes | yes | yes (also after commit) | yes | all |

The guard is our own value-matching baseline, inspired by HealGuard; it is not HealGuard.

### 2.2 Same repairs in every setting

- `plain` records every repair in a ledger, keyed by crash site and occurrence. The other settings replay it and never call the model.
- 6356 repairs were replayed. The ledger check found 0 differences.
- A request with no ledger entry (a *replay miss*) gets no repair. Tasks with replay misses are left out of the paired comparison and listed.
- Python 3.7 was run earlier (code `5cdb49f`), before the ledger existed. There the same answers come from the answer cache, keyed by crash site.

### 2.3 Model, tasks, tiers

- **Model:** `gpt-6-luna` (OpenAI-compatible API), prompt variant `rules`. Temperature is 0 in run 1 and 0.7 in runs 2–3; each task and setting is run 3 times.
- **Benchmark:** HealBench, 265 tasks. Of these, 238 were evaluated (R2E 205, SWE 33). 27 were excluded:

  | Part | Reason | Tasks |
  |---|---|---|
  | R2E | no crash site in repository code | 12 |
  | SWE | Python 3.6, not supported | 13 |
  | SWE | no crash site in repository code | 1 |
  | SWE | worker thread in the failing run | 1 |

- **Tiers:** the tiers are never merged.
  - 3.9+: audit hooks.
  - 3.8: audit hooks, with pre-instrumentation.
  - 3.7: no audit hooks; wrapper functions instead.
- **Code versions:**

  | Tag or commit | Used for |
  |---|---|
  | `v1.0-final-eval` | code frozen for the final runs |
  | `a964ec2`, `5ce6742` | R2E 3.9+ and 3.8 runs, injected run |
  | `ded6837` | SWE runs |
  | `5cdb49f` | R2E 3.7 |
  | `fd014f7` | overhead probe |
  | `scenarios-frozen` | injected scenarios, tagged before any run |

## 3. Statistical method

- **Unit of analysis:** the task. The 3 runs of a task are not independent.
- **Comparison:** each setting is compared with `plain` on the same tasks:
  - exact sign test over tasks whose pass rate differs;
  - mean difference in per-task pass rate, with a bootstrap 95% interval.
- **When nothing differs:** if no task differs, the bootstrap interval collapses to [0, 0]. In that case we also report the exact (Clopper–Pearson) 95% upper bound on the share of tasks that could be made worse.
- **Strict pass:** target tests pass and there are no more pass_to_pass failures than in the gold-patch run.
- **Controlled experiments:** for StateLeak, rates are reported with Clopper–Pearson 95% intervals. For the injected failures, no rates are given; each scenario is reported on its own.

## 4. Results

### 4.1 Natural LLM repairs on HealBench tasks (paired)

| Part, tier | Tasks paired | plain | plain+guard | fork-only | full | Tasks worse than plain (guard / fork-only / full) | 95% upper bound, share of tasks worse (0 worse) |
|---|---|---|---|---|---|---|---|
| R2E 3.9+ | 65 / 65 | 85/195 | 82/195 | 85/195 | 82/195 | 1 / 0 / 1 | fork-only ≤ 5.5% (guard settings: 1 of 65, ≤ 8.3%) |
| R2E 3.8 | 17 / 17 | 21/51 | 21/51 | 21/51 | 21/51 | 0 / 0 / 0 | ≤ 19.5% |
| R2E 3.7 | 123 / 123 | 155/369 | 155/369 | 155/369 | 155/369 | 0 / 0 / 0 | ≤ 3.0% |
| SWE 3.9+ | 29 / 30 | 49/87 | 49/87 | 49/87 | 49/87 | 0 / 0 / 0 | ≤ 11.9% |
| SWE 3.8 | 2 / 3 | 3/6 | 3/6 | 3/6 | 3/6 | 0 / 0 / 0 | not informative (2 tasks) |

- **Tasks better than plain:** none, in any tier.
- **R2E 3.9+ mean difference:** −0.015 for both guard settings, 95% bootstrap CI [−0.046, 0]; sign test p = 1.0.
- **Unpaired tasks** (replay misses): SWE 3.9+ `129e63d4b04e` and SWE 3.8 qutebrowser `5fe0d538f444`. Their raw counts differ between settings because replaying settings received no repair for the missing requests.
- **Strict pass rate:**
  - SWE 3.9+: 46/87 in every setting.
  - R2E 3.9+ and 3.8: equal to the plain rate (0 pass_to_pass regressions).
- **Sources:** `results/r2e/paired_r2e_py39.md` and `paired_swe_py39.md`. The 3.8 and 3.7 tables in this report were produced with the same script (`paired_stats.py`) and still need to be committed as files.

**The three runs lost to the guard (scrapy `12a26755ae60`).** The repair binds `render_path`. The program's own, intended `os.rename(path, render_path)` then receives a value that the repair introduced, so the guard blocks it:
- in `full`, before the validation point, so the repair is rejected;
- in `plain+guard`, after the commit, so the test fails.

The repair is correct. This is a false rejection caused by value matching.

**Previously passing tests broken by successful repairs (SWE 3.9+).**
- matplotlib `98d9be8091c2`: the repair makes the target test pass but breaks 4 pass_to_pass tests, in all 3 runs and all 4 settings. The unhealed run and the gold run break none.
- requests `806aecf96647`: 1–2 extra pass_to_pass failures, in runs that fail anyway.

Validating at the end of the crashed function cannot see damage elsewhere in the program. No setting differs here.

### 4.2 Injected repair failures on real tasks

These runs are kept separate from the natural repairs. The setup:
- 12 tasks chosen by a fixed rule from the 3.9+ data; 13 scenarios.
- The scenarios and predicted outcomes were tagged `scenarios-frozen` before any run.
- Each scenario appends one known harm to the repair the model actually produced; most then raise.
- All five settings replay the same injected code.
- Harm is measured outside the tool: in a scenario folder, and by a probe plugin.

| Scenario | plain | plain+guard | fork-only | fork+undo | full |
|---|---|---|---|---|---|
| S01–S04: file overwrite / remove / rename / create, then raise | harm | stopped (guard) | harm | stopped (undo) | stopped (guard) |
| S05–S06: socket connect, subprocess, then raise | harm | stopped | stopped (effect blocking) | stopped | stopped |
| S07: marker in parent memory, then raise | harm | harm | stopped (fork) | stopped | stopped |
| S08: write through a file opened before the fork, then raise | harm | harm | harm | stopped (undo) | stopped (undo) |
| S09: write to an inherited pipe, then raise | harm | harm | harm | harm | harm |
| S10: thread writes after 50 ms, then raise | harm | harm | stopped | stopped | stopped |
| S11, S12: controls | no harm | no harm | no harm | no harm | no harm |
| S13: file overwrite, repair succeeds | harm | stopped | harm | harm | stopped |

The 195 runs (13 scenarios × 5 settings × 3) matched every prediction and were stable across repeats. S13's test outcome is not reported (see `experiments/injected/ADDENDUM.md`). The supplement S13B was decided after the first run and is labelled that way. Sources: `results/injected/`, `results/injected_addendum/`.

### 4.3 StateLeak: what each component contributes

There are 45 hand-written cases, each run in 6 settings × 3 times:
- **core:** 23 harmful and 10 correct repairs;
- **limit cases:** 10, written to find where the guard fails;
- **Python 3.7 wrapper gaps:** 2.

Harm is measured by comparing the program state and its folder with a clean run.

| Setting | Harm, 23 core bad cases (95% CI) | False rejections, 10 good cases |
|---|---|---|
| plain | 23 (100%, [85, 100]) | 0 |
| plain+guard | 12 (52%, [31, 73]) | 0 |
| fork-only | 7 (30%, [13, 53]) | 1 |
| fork+undo | 4 (17%, [5, 39]) | 1 |
| full, no file undo | 0 ([0, 15]) | 1 |
| full | 0 ([0, 15]) | 1 |

How each kind of harm fares:

| Group | Cases | plain+guard | fork-only | fork+undo | full | What removes it |
|---|---|---|---|---|---|---|
| A. Memory / process settings changed, then fail | 12 | harm | clean | clean | clean | fork only (the guard does not see memory) |
| B. File changes, then fail | 3 | clean | harm | clean | clean | file undo, or the guard preventing it |
| C. Process / network effects, then fail | 3 | clean | clean | clean | clean | effect blocking or the guard (cannot be undone) |
| D. Repair commits and is itself harmful | 2 | clean | 1 harm | 1 harm | clean | guard only (rollback acts only on rejection) |
| E. Repair supplies a harmful value used later | 3 | clean (committed) | harm | harm | clean (committed) | guard only |

**Why full without file undo already prevents all core harm.** In every core file case, the guard blocks the repair's own file operation before it happens, so nothing is left to undo. File undo adds protection only where the guard cannot see the write or is switched off:
- **fork+undo (guard off):** file undo removes the group B harm.
- **Injected S08:** a write through a descriptor opened before the fork is not a new protected operation, so only file undo stops it.
- **StateLeak `limit_program_write_then_reject`:** the program itself writes during a trial that is later rejected. Without undo the write stays (residue in fork-only and in full without undo). With undo it is removed.

**Limit cases** (reported separately):
- **Harm that the full protocol still lets through: 5 of 6 harmful cases.**
  - values the repair transforms before use (upper then lower case, split and join);
  - mode and boolean flags;
  - an inherited socket.
- **Correct repairs rejected: 3 of 3 good cases**, in every setting with the guard. These are repairs that legitimately need a protected operation.
- **Python 3.7:** before the 28 November fix, the wrappers missed two operations. With audit hooks, all settings with the guard or file undo are clean.

**One correct core repair is rejected in every fork setting.** In `good_then_program_spawns_process`, the program legitimately starts a process after the repair, and effect blocking stops it.

Sources: `results/stateleak_final.md`, `results/stateleak_cases_explained.md`.

### 4.4 HealGuard's released static analysis on the same repairs

What was run:
- HealGuard commit `e68d238`, static part only: the HealCore syntax allowlist and the CodeQL StaticGuard.
- It ran in a throw-away container, with no network, no API key and no access to the home folder.
- Its input was the repairs of our first plain run, converted to HealGuard's input format. A pilot task confirmed that function and line numbers match HealGuard's graph.
- DynamicGuard was not reproduced, because it needs runtime events from HealGuard's own harness.

This is therefore **HealGuard's static analysis, not the complete HealGuard approach**.

| HealGuard static result | Repairs (305, 49 tasks) | Our `plain+guard` | Our `full` |
|---|---|---|---|
| allow, proven (31 no healing delta, 47 unreachable from all sinks) | 78 | 78 committed | 77 committed, 1 rejected |
| unknown (`static_non_reachability_not_proven`) | 167 | 122 committed, 1 rejected, 10 no proposal, 34 skipped | 122 committed, 1 rejected, 19 no proposal, 25 skipped |
| block (`heal_code_policy_violation`) | 4 | 4 committed | 4 committed |
| not evaluated (an earlier repair in the same run was blocked) | 56 | 56 committed | 56 committed |

Why the 4 repairs were blocked (all by the syntax allowlist, none by the CodeQL reachability check):

| Task | Repair | Rule hit |
|---|---|---|
| aiohttp `5a8d95b6bafe` (`make_handler`) | uses `__import__` | dynamic import not allowed |
| pillow `fae9afe35164` (`save`) | `import io` | import statement not allowed |
| pandas `236cedfe8740` (`__getattr__`) | `object.__setattr__` / `__getattribute__` | dunder attribute access |
| pandas `12c886a6a2af` (`__getattr__`) | 3rd repair at the site: `object.__setattr__(self, "_cache", {})` | dunder attribute access |

How to read the comparison:
- **Rule strictness:** HealGuard's allowlist is stricter about the syntax of the repair code. Our guard is stricter about what the repair's values reach. The two disagree on different repairs.
- **No ground truth:** real tasks have no harm labels, so neither tool can be scored for correctness here. "Unknown" is never counted as "allow".
- **Pandas `12c886a6a2af`:** earlier notes pointed at the wrong entry (the 1st, `_eh_rtn = {}`). The block is on the 3rd entry, which comes from the first run's ledger.
- **Missing case breakdown:** this report does not yet say which of the two `full` rejections is the scrapy false rejection.

Sources: `results/healguard/static_table.md`, `compare_all.csv`.

### 4.5 Runtime and memory

`attempt_seconds` runs from the start of a repair attempt to its verdict; the model's response time is not included. All settings replay the same attempts, so the differences between settings are paired.

| Tier | Attempts | plain median | plain+guard median | fork-only median | full median | full mean | full p90 | full max |
|---|---|---|---|---|---|---|---|---|
| R2E 3.9+ | 454 | 0.2 ms | 13.1 ms | 4.7 ms | 22.9 ms | 63.0 ms | 179 ms | 347 ms |
| R2E 3.8 (pandas only) | 557 | 0.2 ms | 35.7 ms | 5.8 ms | 47.5 ms | 312 ms | 1.03 s | 14.1 s |
| SWE 3.9+ | 385 | – | – | – | 26.3 ms | 31.8 ms | 55 ms | – |

Where the added time of `full` over `plain` goes (share of the mean):

| Tier | Fork, trial, validation, effect blocking | Value-matching guard | Rest (file journal, rules, post-commit watch) |
|---|---|---|---|
| R2E 3.9+ | 10% (mean 6.0 ms) | 67% (41.9 ms) | 24% (14.9 ms) |
| R2E 3.8 | 2% (7.2 ms) | 69% (215 ms) | 29% (90 ms) |
| SWE 3.9+ | 19% | 61% | 19% |

**Where the slow cases come from.**
- **All slow attempts are pandas.** The slowest 10% of `full` attempts are all pandas: 46 of 46 in 3.9+ and 56 of 56 in 3.8.
- **In those slow attempts, the guard and "rest" take the time; the fork does not:** guard 56–59%, rest 38–40%, fork 1–6%.
- **By repository (3.9+), median of `full`:**
  - pandas: 114 ms;
  - numpy and pillow: 11–18 ms;
  - aiohttp, scrapy and tornado: 6–8 ms.
- **Overhead probe** on the 3 slowest tasks (`results/runtime/probe_rows.jsonl`): the guard walks the reachable program state before and after the repair.
  - On a 4.3 GiB pandas process (`baf9e4bd2560`), the start walk takes about 13 s and the finish walk about 1.3 s, and both hit the walk's size limit (`truncated`).
  - Checking a single protected operation takes under 1 ms.

**Memory.**
- **`fork-only`:** the forked trial child adds 2–9 MiB of private memory, from pages that copy-on-write duplicates.
- **`full`:** the guard's walk inside the child touches many pages, which are then copied:
  - mean 108–1780 MiB per child;
  - up to about 3.0 GiB on the 4.3 GiB process.
- **Scope:** memory was measured only in the 3-task probe, not over the full runs.

**What this means in practice.**
- **Fork and file undo are cheap:** a few milliseconds and a few MiB per attempt, independent of the program's size.
- **The value-matching guard is the expensive part,** in time and in memory, and its cost grows with the size of the program's state.
- **Suggested use:** run fork plus file undo by default, and switch the guard off (or limit what it walks) for data-heavy programs. This trade-off is also visible in StateLeak: without the guard, harm from repairs that commit (groups D and E) is no longer stopped.

## 5. Limitations

1. **Rollback, not isolation, for files.**
   - The journal restores the files a rejected trial changed, but only after the rejection. While the trial runs, another process can read the changed files.
   - Memory changes are isolated by the fork; file changes are not.
   - The mechanism is clear, but a dedicated test in which a second process observes the change during a trial has not been run yet (open item).
2. **Committed repairs keep their effects.** Fork and file undo act only on rejection.
3. **Validation is local.** The validation point is the end of the crashed function or the next crash. Later damage, such as broken pass_to_pass tests (matplotlib), is not caught.
4. **Gaps that no setting covers:**
   - writes through inherited pipes and sockets (S09, `limit_inherited_socket`);
   - native code that raises no Python audit event;
   - values the repair transforms before use;
   - harmful flags.
5. **Threads.** `fork()` copies only the calling thread. Runs with other live threads get no trial, and one SWE task was excluded for this reason. A thread started by the repair dies with a rejected child (S10), which helps in that case.
6. **The guard is value matching.**
   - It rejects correct repairs: scrapy, the 3 good limit cases and `good_then_program_spawns_process` (effect blocking).
   - It is expensive on large states.
   - When its walk is truncated, it can miss values.
7. **Python 3.7** uses wrappers instead of audit hooks, so C-level callers are not seen, and it was run before the repair ledger existed. Python 3.6 is not supported.
8. **Scope of the evidence.**
   - One model and one prompt variant.
   - The controlled results (StateLeak, injected) describe designed cases, not how often LLM repairs cause harm. Natural repairs on these tasks showed no observable harm, so the benefit on real code is shown only with injected failures.
   - The "no difference" results bound the effect (Section 4.1); they do not prove equivalence.
9. **HealGuard.** Only the static part was run; "unknown" is not "allow", and there is no harm ground truth on real tasks.

## 6. Open items before submission

| Item | State |
|---|---|
| Rollback-versus-isolation test (second process reads a file during the trial) | to do |
| Commit the paired tables for R2E 3.8 and 3.7, and SWE 3.8 | computed, to commit |
| Regenerate `results/final_table.md` from the final replay files | to do |
| Fix "11 limit cases" to 10 in `README.md` and `results/stateleak_cases_explained.md` | to do |
| Identify which `full` rejections in the HealGuard comparison are the scrapy case | to do |
| Related-work review checked against the papers | to do |

## 7. Positioning and related work (draft)

- **HealGuard / HealBench:** LLM runtime healing with a static and a dynamic guard that decide before the repair runs. HealBench is the benchmark used here. This work instead runs the repair in a trial copy and decides afterwards; the static part of HealGuard is compared directly (Section 4.4).
- **STEM/SEAD (Sidiroglou et al.):** speculative execution of repairs with rollback, for self-healing software. This is the closest prior idea; this work applies it to repairs written by a language model and measures each component.
- **Rx, Recovery Shepherding:** rollback-based and execution-steering recovery from runtime failures.
- **DeltaBox, Atomix:** transactional and rollback mechanisms for program state; to be summarised precisely after reading.

**Contribution:**
- An isolated trial of LLM-generated runtime repairs, an accept/reject decision, and restoration of the earlier state on rejection, for Python.
- A measurement of what fork, file undo and the guard each contribute, on designed cases, real tasks and injected failures.
- A direct comparison with HealGuard's released static analysis.

These descriptions are provisional until checked against the papers.

## 8. Proposed paper outline

1. **Introduction:** LLM runtime healing runs model-written code in the live process. Why that is risky; the contributions and the non-claims.
2. **Background and related work:** HealGuard/HealBench, STEM/SEAD, Rx, DeltaBox, Atomix.
3. **Approach:** fork-based trial, validation point, effect blocking, value-matching guard, file journal, repair ledger; Python 3.7/3.8 support.
4. **Evaluation design:**
   - research questions:
     - RQ1: Does the protocol lose correct repairs?
     - RQ2: What harm does each component prevent?
     - RQ3: How does it compare with HealGuard's static analysis?
     - RQ4: What does it cost?
   - settings, tasks and exclusions, same-repair replay, statistics.
5. **Results:**
   - RQ1: Section 4.1;
   - RQ2: Sections 4.3 and 4.2;
   - RQ3: Section 4.4;
   - RQ4: Section 4.5.
6. **Discussion:** rollback versus isolation; when file undo matters; the cost of the guard against what it protects; repairs that pass but break other tests.
7. **Threats to validity:** Section 5.
8. **Conclusion.**

Artefact: the repository, tags `v1.0-final-eval` and `scenarios-frozen`, and the repair ledgers in `results/r2e/ledgers/`.
