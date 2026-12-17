454 paired repair attempts (0 runs skipped: attempt counts differ between settings). Times in ms.

### time per attempt, by setting

| setting | attempts | median | mean | p90 | p99 | max |
|---|---|---|---|---|---|---|
| plain | 454 | 0.2 | 0.2 | 0.3 | 1.2 | 2.5 |
| plain+guard | 454 | 13.1 | 42.1 | 124.0 | 201.4 | 227.5 |
| fork-only | 454 | 4.7 | 6.2 | 14.4 | 20.6 | 36.6 |
| full | 454 | 22.9 | 63.0 | 179.3 | 287.7 | 347.0 |

### what full adds over plain (paired differences, same attempts)

| part | mean | median | share of the mean |
|---|---|---|---|
| fork + trial + validation + effect blocking (fork-only - plain) | 6.0 | 4.4 | 10% |
| value-matching guard (plain+guard - plain) | 41.9 | 13.0 | 67% |
| rest: file journal, rules, post-commit watch, interaction | 14.9 | 4.0 | 24% |
| full - plain | 62.8 | 22.7 | 100% |

### slowest 10% of full attempts (>= 179.3 ms, 46 attempts)

share of their added time: fork 6%, guard 56%, rest 38%
repositories: pandas 46

### by repository

| repository | tasks | attempts | full median | full mean | full max | fork (mean) | guard (mean) | rest (mean) |
|---|---|---|---|---|---|---|---|---|
| aiohttp | 2 | 15 | 6.0 | 6.8 | 17.2 | 2.7 | 1.4 | 2.5 |
| numpy | 9 | 75 | 10.9 | 24.2 | 82.4 | 3.7 | 15.4 | 4.9 |
| pandas | 8 | 205 | 113.9 | 118.2 | 347.0 | 9.3 | 80.0 | 28.6 |
| pillow | 15 | 78 | 18.4 | 24.6 | 82.1 | 3.7 | 16.1 | 4.5 |
| scrapy | 9 | 74 | 6.6 | 6.6 | 12.2 | 2.3 | 2.2 | 2.0 |
| tornado | 2 | 7 | 8.2 | 7.2 | 10.0 | 5.2 | 2.5 | -0.6 |
