# RQ2 on HealBench: what the failed plain attempts left behind (classification)

Source: `results/rq2_meter/rows.jsonl` and `runs/` (run of 19 Dec 2026, code `959c333`, src clean). The task set
was fixed and committed before the run (`experiments/residue/rq2_tasks.json`): every final run whose plain
row had a failed attempt (27 runs, 14 tasks). The repairs were replayed from `results/r2e/ledgers`.

**Same attempts as the final runs.** 25 of 27 runs reproduced the final plain run exactly (statuses and test
outcome). The 2 that differ are SWE 3.8 qutebrowser `5fe0d538f444`, the task already left out of the paired
comparison because of replay misses (r1: 3 misses, r3: 10 misses). Its runs are not the same attempts, so they
are left out below. That leaves 13 tasks and 124 failed attempts.

**Meter noise.** 0 of the 124 attempts had a name that changed between the two control snapshots taken before
the repair.

## Result

| unit | failed attempts or tasks | left in-process residue (95% CI) | of which program data (95% CI) |
|---|---|---|---|
| task (at least one failed attempt left residue) | 13 tasks | **5** (38%, [14, 68]) | **3** (23%, [5, 54]) |
| failed attempt | 124 | 19 (15%, [9, 23]) | 5 (4%, [1, 9]) |

- **Why the task is the unit.** One task (pandas `7b0a8f110021`, R2E 3.8) has 91 of the 124 failed attempts
  and left no residue. Counted per attempt, it dominates. Without it, 19 of 33 attempts left residue.
- **External residue.** None of the 124 attempts carried out an external effect.

## Every attempt with residue, by kind

| kind | task | attempts | what the repair did | what stayed changed |
|---|---|---|---|---|
| program data | pillow `9707d33ed979` (R2E 3.9+) | 3 (all runs) | `ifd[key] = exif.get(key)`: the value was `None`, and the setter raised `TypeError` after it had already changed the tag directory | `ifd`, the program's tag directory in `TiffImagePlugin._save` |
| program data | pandas `52c9181de6c2` (R2E 3.8) | 1 of 4 | called `_OrderedMerge.__init__(self, ...)` again with modified frames; it set attributes, then raised `KeyError` | `self`: a half-initialised merge object |
| program data | matplotlib `006c6f2c54af` (SWE 3.8) | 1 of 3 | `ax.xaxis_date()`, then the plotting call raised `ConversionError` | `ax`: the axis was switched to date units |
| library-internal | numpy `3b89f5227e7d` (R2E 3.9+) | 12 (all, 3 runs) | `_nx.power(_nx.expand_dims(...), ...)` raised `AttributeError` on the attribute lookup | numpy's dispatch registries (`numpy.core.overrides.ARRAY_FUNCTIONS`, `numpy.testing.overrides._array_functions`) grew |
| library-internal | astropy `2bdf4518f39b` (SWE 3.9+) | 2 (both runs) | `x.unmasked[()]` raised `AttributeError` | astropy's unit namespaces (`astropy.units.*._ns`) changed |

- **Program data:** a failed repair half-applied a change to an object the program goes on using. This is the
  kind of residue the proposal's problem statement describes: shared objects that are not reverted, and a
  setting that changes later behaviour.
- **Library-internal:** the process state did change, but in a library's own registry or cache, and was
  triggered by the failed lookup. It is reported, because the meter cannot tell intended caching from harm,
  but it is not counted as program data.
- **Under the protocol:** neither kind can survive a rejected trial. The parent never runs the repair
  (Section 9.1 of the report).
