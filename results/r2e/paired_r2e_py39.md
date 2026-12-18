Paired comparison against plain: 65 of 65 tasks used (unit = task; 3 runs per task are not independent).

### all tasks

| setting | tasks | passed runs | mean task pass rate | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|---|
| plain | 65 | 85/195 | 0.436 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 65 | 82/195 | 0.421 | 0 / 1 | 1.000 | -0.015 [-0.046, +0.000] |
| fork-only | 65 | 85/195 | 0.436 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 65 | 82/195 | 0.421 | 0 / 1 | 1.000 | -0.015 [-0.046, +0.000] |

### tasks with a repair request

| setting | tasks | passed runs | mean task pass rate | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|---|
| plain | 46 | 85/138 | 0.616 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 46 | 82/138 | 0.594 | 0 / 1 | 1.000 | -0.022 [-0.065, +0.000] |
| fork-only | 46 | 85/138 | 0.616 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 46 | 82/138 | 0.594 | 0 / 1 | 1.000 | -0.022 [-0.065, +0.000] |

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
| plain | 65 | 85/195 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 65 | 82/195 | 0 / 1 | 1.000 | -0.015 [-0.046, +0.000] |
| fork-only | 65 | 85/195 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 65 | 82/195 | 0 / 1 | 1.000 | -0.015 [-0.046, +0.000] |

Reading: 0 tasks better and 0 worse means no difference was observed in these tasks. The interval says how large a difference the data cannot exclude; it is not a proof that the settings are equivalent.
