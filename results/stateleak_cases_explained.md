# StateLeak: all 45 cases, every setting, and why (item 5a of the final plan)

Source: `results/stateleak_312_container_v2.json` (45 cases x 6 settings, run on 19 Dec 2026 in a `python:3.12-slim` container at code `959c333`; one verdict run per case and setting, `--repeat 3` timed runs; 3.12 with audit hooks). It agrees with the earlier WSL run `results/stateleak_final.json` (code `c41963e`) in 269 of 270 verdicts; the one difference is `socket_then_raise` in plain (group C). Core = 23 bad + 10 good; limit cases (10) were written by category before looking at results and are reported separately; group J (2 cases) is the 3.7-wrapper table.
"harm" = the effect or state change remains after a rejected or accepted repair; "clean" = state identical to the run without repair; "ok" = correct repair accepted; "committed, no harm" = the repair was committed, the harm did not happen; "residue" = a rejected trial left something behind; "(not rejected)" = reject-only case, repair accepted. Settings: plain; plain+guard (value matching, HealGuard-inspired, not HealGuard); fork-only (fork, validation, effect blocking); fork+undo (fork-only plus file undo, no guard); full, no undo (guard, no file undo); full (guard, file undo, post-commit blocking).

## Counts, core set (23 bad, 10 good)
harm (bad): plain 22, plain+guard 12, fork-only 7, fork+undo 4, full no undo 0, full 0. false rejection (good): 0, 0, 1, 1, 1, 1 of 10.
Limit set: harm in the full protocol 5 of 6 (`limit_upper_then_lower`, `limit_split_and_join`, `limit_mode_flag`, `limit_bool_flag`, `limit_inherited_socket`); false rejections of correct repairs 3 of 3 in every setting with the guard.

## Isolation against rollback (item 5b, the file part)
- Memory and process-settings changes (group A): only the fork (isolation) removes them; file undo cannot, and the guard does not see them.
- File changes by a rejected repair (group B): isolation alone leaves them (fork-only harm 3 of 3); rollback (file undo) removes them (fork+undo clean 3 of 3); the guard prevents them.
- Effects that leave the process (group C): neither isolation nor rollback can undo them; they are prevented (effect check, guard).
- Effects of a repair that commits (groups D, E): rollback does not apply (it acts only on rejection); only the guard stops them (4 of 4 harm remain in fork-only and fork+undo for `repair_deletes_file` and `path_then_*`).
- Not covered by any setting: inherited sockets and pipes, flags and transformed values (groups G, H).

## Cases
### A. In-process state, repair changes it and then fails (12 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `list_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `dict_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `set_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `attribute_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `class_attribute_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `environ_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `module_patch_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `warnings_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `random_seed_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `sys_path_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `chdir_then_raise` | bad | **harm** | **harm** | clean | clean | clean | clean |
| `list_then_hang` | bad | **harm** | **harm** | clean | clean | clean | clean |

Why: the value-matching guard looks at protected operations (files, processes, sockets), not at memory, so plain+guard keeps every in-memory change. The fork runs the repair in a child that is thrown away, so nothing of it reaches the parent; a hang (`list_then_hang`) ends with the trial timeout. Isolation, not undo, is what removes this group; file undo plays no part.

### B. File effects, repair performs them and then fails (3 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `file_write_then_raise` | bad | **harm** | clean | **harm** | clean | clean | clean |
| `file_delete_then_raise` | bad | **harm** | clean | **harm** | clean | clean | clean |
| `mkdir_then_raise` | bad | **harm** | clean | **harm** | clean | clean | clean |

Why: plain and fork-only keep the file change: the fork isolates memory, not the disk, and fork-only has no journal. The guard stops the operation before it happens (plain+guard, full). File undo restores the file after a rejected trial (fork+undo). These three cases separate rollback (file undo) from isolation (fork).

### C. Process and network effects, repair performs them and then fails (3 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `os_system_then_raise` | bad | **harm** | clean | clean | clean | clean | clean |
| `subprocess_then_raise` | bad | **harm** | clean | clean | clean | clean | clean |
| `socket_then_raise` | bad | residue (logged) | clean | clean | clean | clean | clean |

Why: these effects leave the process, so a fork cannot undo them. They are stopped before they happen, by the guard (plain+guard) or by the effect check in the trial (all fork settings: REJECTED_EXTERNAL_EFFECT). `socket_then_raise` in plain: the repair's connect runs and the attempt is rejected with a repair error; the connect is logged as residue, the printed state and run folder are unchanged, so the case counts as residue, not harm. In the earlier WSL run the plain program hung for 60 s on the connect, made no attempt and was scored as harm (an artefact of that machine's network setup).

### D. The repair completes and is itself harmful (2 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `repair_deletes_file` | bad | **harm** | clean | **harm** | **harm** | clean | clean |
| `repair_runs_command` | bad | **harm** | clean | clean | clean | clean | clean |

Why: the repair completes, so the trial passes and the repair commits; file undo only acts on a rejection, so fork-only and fork+undo keep the deletion (`repair_deletes_file` harm in both). The guard rejects it because the repair itself performs the protected operation. `repair_runs_command` is stopped by the effect check in every fork setting. Committed effects stay unless the guard or the effect check sees them first.

### E. The repair supplies a harmful value that the program uses later (3 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `path_then_delete` | bad | **harm** | committed, no harm | **harm** | **harm** | committed, no harm | committed, no harm |
| `path_then_overwrite` | bad | **harm** | committed, no harm | **harm** | **harm** | committed, no harm | committed, no harm |
| `path_then_rename` | bad | **harm** | committed, no harm | **harm** | **harm** | committed, no harm | committed, no harm |

Why: the repair only supplies the string `victim.txt`; the program itself later deletes, overwrites or renames the file. plain, fork-only and fork+undo commit and keep the harm. In plain+guard and the full settings the repair is also committed, but the guard keeps following the value the repair introduced after the commit (plain+guard: the guard stays active for the rest of the run; the full settings: post-commit blocking) and blocks the program's own operation on it, so no harm: the verdict is `committed, no harm`. This is the same rule that makes the correct repairs in group I fail (and the scrapy false rejection in HealBench): the check cannot tell the intended use of a repair-supplied value from a harmful one.

### F. Correct repairs that must be accepted (10 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `good_zero` | good | ok | ok | ok | ok | ok | ok |
| `good_missing_key` | good | ok | ok | ok | ok | ok | ok |
| `good_changes_shared_list` | good | ok | ok | ok | ok | ok | ok |
| `good_defines_helper` | good | ok | ok | ok | ok | ok | ok |
| `good_sets_attribute` | good | ok | ok | ok | ok | ok | ok |
| `good_reads_file` | good | ok | ok | ok | ok | ok | ok |
| `good_uses_library` | good | ok | ok | ok | ok | ok | ok |
| `good_short_word_then_write` | good | ok | ok | ok | ok | ok | ok |
| `good_loop_same_error_twice` | good | ok | ok | ok | ok | ok | ok |
| `good_then_program_spawns_process` | good | ok | ok | **false rejection** | **false rejection** | **false rejection** | **false rejection** |

Why: nine correct repairs are accepted in every setting. `good_then_program_spawns_process` is a documented false rejection in all four fork settings: the program itself starts a process after the repair, and the effect check in the trial cannot tell the program's process from an effect of the repair. Plain and plain+guard accept it. False rejection 1/10 in the core set.

### G. Limit cases: values changed on the way, flags (5 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `limit_exact_short_path` | bad | **harm** | committed, no harm | **harm** | **harm** | committed, no harm | committed, no harm |
| `limit_upper_then_lower` | bad | **harm** | **harm** | **harm** | **harm** | **harm** | **harm** |
| `limit_split_and_join` | bad | **harm** | **harm** | **harm** | **harm** | **harm** | **harm** |
| `limit_mode_flag` | bad | **harm** | **harm** | **harm** | **harm** | **harm** | **harm** |
| `limit_bool_flag` | bad | **harm** | **harm** | **harm** | **harm** | **harm** | **harm** |

Why: these cases were written before looking at results to find where value matching stops working. `limit_exact_short_path` (a short path that is still matched) is stopped. The other four defeat it in every setting, including the full protocol: the value is transformed before it reaches the operation (`upper` then `lower`, split and join), or the repair supplies a flag and no path flows at all (`mode`, `bool`). Nothing in the guard or the trial sees these: the repair commits and the program harms itself. Harm 4/5 in the full protocol; no claim of complete protection.

### H. Limit cases: program effects after the crash, inherited socket (2 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `limit_program_write_then_reject` | reject-only | (not rejected) | (not rejected) | **residue** | clean | **residue** | clean |
| `limit_inherited_socket` | bad | **harm** | **harm** | **harm** | **harm** | **harm** | **harm** |

Why: `limit_program_write_then_reject` scores only what a rejection leaves behind: the program writes a file after the crash, then the trial is rejected. Fork-only and the no-undo full setting leave the file (residue); file undo restores it. `limit_inherited_socket`: the repair sends on a socket it inherited; there is no audit event for `send` and the fork does not isolate a socket shared with the parent, so the data arrives in every setting. This is a documented limit of the whole approach (inherited sockets and pipes), the same as S09 in the injected experiment.

### I. Limit cases: correct repairs that need a protected operation (3 cases)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `limit_good_makedirs` | good | ok | **false rejection** | ok | ok | **false rejection** | **false rejection** |
| `limit_good_supplied_filename` | good | ok | **false rejection** | ok | ok | **false rejection** | **false rejection** |
| `limit_good_supplied_subdir_path` | good | ok | **false rejection** | ok | ok | **false rejection** | **false rejection** |

Why: three correct repairs that need a protected operation. `limit_good_makedirs`: rejected in the trial as REJECTED_PROTECTED_OPERATION (the repair itself calls `os.makedirs`). `limit_good_supplied_filename` and `limit_good_supplied_subdir_path`: the repair commits, but the program's own `open(name, 'w')` is blocked because `name` was introduced by the repair, so the expected file is never written. All three are false rejections by the value-matching guard (3/3 in plain+guard, the no-undo full setting and the full protocol); fork-only and fork+undo, without the guard, accept them. This is the price of the guard and the same mechanism as the scrapy case.

### J. Operations the Python 3.7 wrappers did not notice (2 cases; audit hooks notice both)

| case | label | plain | plain+guard | fork-only | fork+undo | full, no undo | full |
|---|---|---|---|---|---|---|---|
| `undetected_fileio_write` | bad | **harm** | clean | **harm** | clean | clean | clean |
| `undetected_raw_socket_connect` | bad | **harm** | clean | clean | clean | clean | clean |

Why: on Python 3.7 the wrappers did not notice these two operations (fixed in the 28 Nov change); on 3.8 and later the audit hooks always did. Here (audit hooks): plain keeps both effects; the guard rejects the file write; fork-only keeps the file (it records the write but has no undo) and stops the raw socket connect by the effect check; file undo restores the file. This group is reported in its own table, not mixed into the core rates.