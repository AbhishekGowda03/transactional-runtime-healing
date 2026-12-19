Paired comparison against plain: 2 of 3 tasks used (unit = task; 3 runs per task are not independent).
Not paired (replay misses in a replaying setting), left out unless --include-unpaired: 5fe0d538f444

### all tasks

| setting | tasks | passed runs | mean task pass rate | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|---|
| plain | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| fork-only | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |

### tasks with a repair request

| setting | tasks | passed runs | mean task pass rate | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|---|
| plain | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| fork-only | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 2 | 3/6 | 0.500 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |

### pass_to_pass regressions (runs failing more pass_to_pass tests than the gold run)

| setting | runs | tasks |
|---|---|---|
| plain | 0 | 0 |
| plain+guard | 0 | 0 |
| fork-only | 0 | 0 |
| full | 0 | 0 |

### strict pass rate (target tests pass AND no more pass_to_pass failures than the gold run)

| setting | tasks | strictly passed runs | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|
| plain | 2 | 3/6 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 2 | 3/6 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| fork-only | 2 | 3/6 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 2 | 3/6 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |

Reading: 0 tasks better and 0 worse means no difference was observed in these tasks. The interval says how large a difference the data cannot exclude; it is not a proof that the settings are equivalent.
