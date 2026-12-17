385 paired repair attempts (0 runs skipped: attempt counts differ between settings). Times in ms.

### time per attempt, by setting

| setting | attempts | median | mean | p90 | p99 | max |
|---|---|---|---|---|---|---|
| plain | 385 | 0.1 | 0.1 | 0.2 | 0.4 | 2.0 |
| plain+guard | 385 | 14.3 | 19.5 | 38.4 | 141.4 | 151.3 |
| fork-only | 385 | 4.8 | 6.3 | 12.8 | 19.0 | 27.5 |
| full | 385 | 26.3 | 31.8 | 54.8 | 169.5 | 180.9 |

### what full adds over plain (paired differences, same attempts)

| part | mean | median | share of the mean |
|---|---|---|---|
| fork + trial + validation + effect blocking (fork-only - plain) | 6.1 | 4.7 | 19% |
| value-matching guard (plain+guard - plain) | 19.4 | 14.2 | 61% |
| rest: file journal, rules, post-commit watch, interaction | 6.2 | 4.3 | 19% |
| full - plain | 31.7 | 26.2 | 100% |

### slowest 10% of full attempts (>= 54.8 ms, 39 attempts)

share of their added time: fork 6%, guard 67%, rest 27%
repositories: matplotlib 30, astropy 9

### by repository

| repository | tasks | attempts | full median | full mean | full max | fork (mean) | guard (mean) | rest (mean) |
|---|---|---|---|---|---|---|---|---|
| ansible | 4 | 15 | 7.6 | 10.2 | 19.6 | 3.7 | 3.4 | 3.0 |
| astropy | 2 | 11 | 166.4 | 129.0 | 180.9 | 4.5 | 105.1 | 19.2 |
| matplotlib | 11 | 116 | 42.5 | 47.9 | 107.4 | 5.2 | 31.7 | 10.7 |
| openlibrary | 2 | 9 | 6.1 | 10.5 | 26.3 | 3.1 | 0.8 | 6.4 |
| requests | 5 | 78 | 11.5 | 12.5 | 31.0 | 3.7 | 6.0 | 2.7 |
| seaborn | 2 | 153 | 25.8 | 26.3 | 38.2 | 8.7 | 13.7 | 3.9 |
| sphinx | 1 | 3 | 6.2 | 6.1 | 6.6 | 2.6 | 1.2 | 2.2 |
