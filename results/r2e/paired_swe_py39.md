Paired comparison against plain: 29 of 30 tasks used (unit = task; 3 runs per task are not independent).
Not paired (replay misses in a replaying setting), left out unless --include-unpaired: 129e63d4b04e

### all tasks

| setting | tasks | passed runs | mean task pass rate | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|---|
| plain | 29 | 49/87 | 0.563 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 29 | 49/87 | 0.563 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| fork-only | 29 | 49/87 | 0.563 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 29 | 49/87 | 0.563 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |

### tasks with a repair request

| setting | tasks | passed runs | mean task pass rate | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|---|
| plain | 27 | 49/81 | 0.605 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 27 | 49/81 | 0.605 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| fork-only | 27 | 49/81 | 0.605 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 27 | 49/81 | 0.605 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |

### pass_to_pass regressions (runs failing more pass_to_pass tests than the gold run)

| setting | runs | tasks |
|---|---|---|
| plain | 5 | 2 |
| plain+guard | 5 | 2 |
| fork-only | 5 | 2 |
| full | 5 | 2 |

### strict pass rate (target tests pass AND no more pass_to_pass failures than the gold run)

| setting | tasks | strictly passed runs | tasks better / worse than baseline | sign test p | mean diff (95% bootstrap CI) |
|---|---|---|---|---|---|
| plain | 29 | 46/87 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| plain+guard | 29 | 46/87 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| fork-only | 29 | 46/87 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |
| full | 29 | 46/87 | 0 / 0 | 1.000 | +0.000 [+0.000, +0.000] |

Reading: 0 tasks better and 0 worse means no difference was observed in these tasks. The interval says how large a difference the data cannot exclude; it is not a proof that the settings are equivalent.
