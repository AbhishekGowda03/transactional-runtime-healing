557 paired repair attempts (0 runs skipped: attempt counts differ between settings). Times in ms.

### time per attempt, by setting

| setting | attempts | median | mean | p90 | p99 | max |
|---|---|---|---|---|---|---|
| plain | 557 | 0.2 | 0.3 | 0.5 | 0.9 | 2.6 |
| plain+guard | 557 | 36.1 | 215.3 | 765.1 | 1224.9 | 5248.9 |
| fork-only | 557 | 5.8 | 7.4 | 9.4 | 62.2 | 85.7 |
| full | 557 | 47.5 | 312.3 | 1032.1 | 1968.2 | 14080.3 |

### what full adds over plain (paired differences, same attempts)

| part | mean | median | share of the mean |
|---|---|---|---|
| fork + trial + validation + effect blocking (fork-only - plain) | 7.2 | 5.5 | 2% |
| value-matching guard (plain+guard - plain) | 215.0 | 35.7 | 69% |
| rest: file journal, rules, post-commit watch, interaction | 89.8 | 6.1 | 29% |
| full - plain | 312.0 | 47.4 | 100% |

### slowest 10% of full attempts (>= 1032.1 ms, 56 attempts)

share of their added time: fork 1%, guard 59%, rest 40%
repositories: pandas 56

### by repository

| repository | tasks | attempts | full median | full mean | full max | fork (mean) | guard (mean) | rest (mean) |
|---|---|---|---|---|---|---|---|---|
| pandas | 17 | 557 | 47.5 | 312.3 | 14080.3 | 7.2 | 215.0 | 89.8 |
