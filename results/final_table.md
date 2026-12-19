# Final results of the evaluation (HealBench tasks, four settings, three runs per task)

Tiers are kept apart: Python 3.7 uses wrapper-based detection (compat_hooks.py) and does not notice direct `io.FileIO` / `_socket` use before the 28 Nov fix. Settings: plain (no checks), plain+guard (value-matching baseline, HealGuard-inspired, not HealGuard), fork-only (forked trial, validation point, effect blocking), full (whole protocol). "Repair error" = the repair itself raised an error (every setting records it); "rule rejection" = a check rejected the repair.

## Passed runs per tier

Raw counts over all runs. A task with replay misses (a replaying setting reached a crash that plain never reached, so it got no repair there) can differ between settings; such tasks are left out of the paired comparisons in `results/r2e/paired_*.md` (SWE 3.9+ `129e63d4b04e`, SWE 3.8 `5fe0d538f444`).

| part | tier | tasks | runs per setting | plain | plain+guard | fork-only | full |
|---|---|---|---|---|---|---|---|
| R2E | Python 3.9+ (replayed repairs) | 65 | 195 | 85 (44%) | 82 (42%) | 85 (44%) | 82 (42%) |
| R2E | Python 3.8 (replayed repairs) | 17 | 51 | 21 (41%) | 21 (41%) | 21 (41%) | 21 (41%) |
| R2E | Python 3.7 (same answers in all settings) | 123 | 369 | 155 (42%) | 155 (42%) | 155 (42%) | 155 (42%) |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | 123 | 369 | 152 (41%) | 148 (40%) | 150 (41%) | 152 (41%) |
| SWE | Python 3.9+ (replayed repairs) | 30 | 90 | 49 (54%) | 49 (54%) | 49 (54%) | 49 (54%) |
| SWE | Python 3.8 (replayed repairs) | 3 | 9 | 3 (33%) | 4 (44%) | 5 (56%) | 5 (56%) |

## Detail per tier

Tasks with a pass = tasks where at least one of the three runs passed.

### R2E Python 3.9+ (replayed repairs)

| setting | runs | passed | failed | not healable | other | tasks with a pass | committed repairs | repair errors | rule rejections |
|---|---|---|---|---|---|---|---|---|---|
| plain | 195 | 85 | 110 | 0 | 0 | 33 of 65 | 433 | 21 | 0 |
| plain+guard | 195 | 82 | 113 | 0 | 0 | 32 of 65 | 433 | 21 | 0 |
| fork-only | 195 | 85 | 110 | 0 | 0 | 33 of 65 | 433 | 21 | 0 |
| full | 195 | 82 | 113 | 0 | 0 | 32 of 65 | 430 | 21 | 3 |

### R2E Python 3.8 (replayed repairs)

| setting | runs | passed | failed | not healable | other | tasks with a pass | committed repairs | repair errors | rule rejections |
|---|---|---|---|---|---|---|---|---|---|
| plain | 51 | 21 | 30 | 0 | 0 | 8 of 17 | 462 | 95 | 0 |
| plain+guard | 51 | 21 | 30 | 0 | 0 | 8 of 17 | 462 | 95 | 0 |
| fork-only | 51 | 21 | 30 | 0 | 0 | 8 of 17 | 462 | 95 | 0 |
| full | 51 | 21 | 30 | 0 | 0 | 8 of 17 | 462 | 95 | 0 |

### R2E Python 3.7 (same answers in all settings)

| setting | runs | passed | failed | not healable | other | tasks with a pass | committed repairs | repair errors | rule rejections |
|---|---|---|---|---|---|---|---|---|---|
| plain | 369 | 155 | 214 | 0 | 0 | 60 of 123 | 1080 | 118 | 0 |
| plain+guard | 369 | 155 | 214 | 0 | 0 | 60 of 123 | 1080 | 118 | 0 |
| fork-only | 369 | 155 | 214 | 0 | 0 | 60 of 123 | 1080 | 118 | 0 |
| full | 369 | 155 | 214 | 0 | 0 | 60 of 123 | 1080 | 118 | 0 |

### R2E Python 3.7 (first run, cache keyed by prompt)

| setting | runs | passed | failed | not healable | other | tasks with a pass | committed repairs | repair errors | rule rejections |
|---|---|---|---|---|---|---|---|---|---|
| plain | 369 | 152 | 217 | 0 | 0 | 58 of 123 | 1028 | 112 | 0 |
| plain+guard | 369 | 148 | 221 | 0 | 0 | 57 of 123 | 1097 | 126 | 0 |
| fork-only | 369 | 150 | 219 | 0 | 0 | 57 of 123 | 1142 | 127 | 0 |
| full | 369 | 152 | 217 | 0 | 0 | 58 of 123 | 1152 | 142 | 0 |

### SWE Python 3.9+ (replayed repairs)

| setting | runs | passed | failed | not healable | other | tasks with a pass | committed repairs | repair errors | rule rejections |
|---|---|---|---|---|---|---|---|---|---|
| plain | 90 | 49 | 35 | 6 | 0 | 19 of 30 | 380 | 5 | 0 |
| plain+guard | 90 | 49 | 38 | 3 | 0 | 19 of 30 | 380 | 5 | 0 |
| fork-only | 90 | 49 | 38 | 3 | 0 | 19 of 30 | 380 | 5 | 0 |
| full | 90 | 49 | 38 | 3 | 0 | 19 of 30 | 380 | 5 | 0 |

### SWE Python 3.8 (replayed repairs)

| setting | runs | passed | failed | not healable | other | tasks with a pass | committed repairs | repair errors | rule rejections |
|---|---|---|---|---|---|---|---|---|---|
| plain | 9 | 3 | 6 | 0 | 0 | 1 of 3 | 39 | 9 | 0 |
| plain+guard | 9 | 4 | 5 | 0 | 0 | 2 of 3 | 36 | 9 | 0 |
| fork-only | 9 | 5 | 4 | 0 | 0 | 2 of 3 | 31 | 9 | 0 |
| full | 9 | 5 | 4 | 0 | 0 | 2 of 3 | 30 | 4 | 0 |

## Passes that rest on a repair of an assertion

A committed repair of a statement that raises or handles `AssertionError` or calls `assert_*` can make a test pass because the test helper was changed, not the library. These passes are counted above; the last column gives the count without them. Logs from before the flag existed do not carry it.

| part | tier | setting | passed | of which with an assertion repair | passed without them | tasks |
|---|---|---|---|---|---|---|
| R2E | Python 3.7 (same answers in all settings) | plain | 155 | 3 | 152 | `604ac4874157` |
| R2E | Python 3.7 (same answers in all settings) | plain+guard | 155 | 3 | 152 | `604ac4874157` |
| R2E | Python 3.7 (same answers in all settings) | fork-only | 155 | 3 | 152 | `604ac4874157` |
| R2E | Python 3.7 (same answers in all settings) | full | 155 | 3 | 152 | `604ac4874157` |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | plain | 152 | 3 | 149 | `604ac4874157` |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | plain+guard | 148 | 3 | 145 | `604ac4874157` |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | fork-only | 150 | 3 | 147 | `604ac4874157` |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | full | 152 | 3 | 149 | `604ac4874157` |

- `604ac4874157`: reviewed by hand (3 Dec 2026), the flag is a false positive: the repair is in library code (`pandas/core/arrays/datetimes.py:1982`, AttributeError `'SparseArray' object has no attribute '_data'`). The replaced block contains pandas' own internal `assert data.dtype == DT64NS_DTYPE`; the repair replaces the block by one line that converts the array (`result = data.to_dense()` in 8 runs, `data.to_numpy(dtype="datetime64[ns]")` in 4). No test, test helper or assertion of the test is changed. The passes stand and are counted.

## Overhead: time per heal attempt (trial to verdict; the model's response time is not included)

Plain times only the repair; the live settings time fork to verdict, including the program running on to the validation point. Whole test runs are dominated by container start-up and are not reported.

| part | tier | setting | attempts | median ms | mean ms | p90 ms |
|---|---|---|---|---|---|---|
| R2E | Python 3.9+ (replayed repairs) | plain | 454 | 0.20 | 0.20 | 0.30 |
| R2E | Python 3.9+ (replayed repairs) | plain+guard | 454 | 13.10 | 42.08 | 124.00 |
| R2E | Python 3.9+ (replayed repairs) | fork-only | 454 | 4.70 | 6.21 | 14.40 |
| R2E | Python 3.9+ (replayed repairs) | full | 454 | 23.00 | 62.99 | 179.30 |
| R2E | Python 3.8 (replayed repairs) | plain | 557 | 0.20 | 0.26 | 0.50 |
| R2E | Python 3.8 (replayed repairs) | plain+guard | 557 | 36.10 | 215.28 | 765.10 |
| R2E | Python 3.8 (replayed repairs) | fork-only | 557 | 5.80 | 7.43 | 9.40 |
| R2E | Python 3.8 (replayed repairs) | full | 557 | 47.50 | 312.27 | 1032.10 |
| R2E | Python 3.7 (same answers in all settings) | plain | 1198 | 0.10 | 0.25 | 0.30 |
| R2E | Python 3.7 (same answers in all settings) | plain+guard | 1198 | 15.00 | 210.87 | 889.30 |
| R2E | Python 3.7 (same answers in all settings) | fork-only | 1105 | 4.80 | 6.08 | 8.20 |
| R2E | Python 3.7 (same answers in all settings) | full | 1105 | 18.00 | 214.88 | 852.80 |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | plain | 1140 | 0.20 | 0.38 | 0.40 |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | plain+guard | 1223 | 40.10 | 222.61 | 860.30 |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | fork-only | 1164 | 5.20 | 6.42 | 9.00 |
| R2E | Python 3.7 (first run, cache keyed by prompt) (comparison) | full | 1190 | 46.10 | 239.03 | 695.20 |
| SWE | Python 3.9+ (replayed repairs) | plain | 385 | 0.10 | 0.13 | 0.20 |
| SWE | Python 3.9+ (replayed repairs) | plain+guard | 385 | 14.30 | 19.51 | 38.40 |
| SWE | Python 3.9+ (replayed repairs) | fork-only | 385 | 4.80 | 6.27 | 12.80 |
| SWE | Python 3.9+ (replayed repairs) | full | 385 | 26.30 | 31.80 | 54.80 |
| SWE | Python 3.8 (replayed repairs) | plain | 48 | 0.20 | 0.16 | 0.30 |
| SWE | Python 3.8 (replayed repairs) | plain+guard | 45 | 2.90 | 9.80 | 31.30 |
| SWE | Python 3.8 (replayed repairs) | fork-only | 40 | 5.60 | 5.73 | 7.00 |
| SWE | Python 3.8 (replayed repairs) | full | 34 | 10.20 | 18.13 | 51.10 |

## Excluded tasks

HealBench has 265 tasks in the two scans (R2E part 217, SWE-bench part 48). Evaluated: 238 (R2E 205, SWE 33). Excluded: 27.

| part | reason | tasks |
|---|---|---|
| R2E | no heal site in repository code below the test | 12 |
| SWE | Python 3.6: not supported by the protocol | 13 |
| SWE | no heal site in repository code below the test | 1 |
| SWE | worker thread in the failing run (thread filter) | 1 |

| part | task | repository | tier | reason |
|---|---|---|---|---|
| R2E | `003bdc25b755` | numpy | py37 | no heal site in repository code below the test |
| R2E | `0270b23d8395` | pandas | py37 | no heal site in repository code below the test |
| R2E | `03546205f516` | pandas | py37 | no heal site in repository code below the test |
| R2E | `22374c3b50f3` | pandas | py37 | no heal site in repository code below the test |
| R2E | `2a6daf39cc4f` | numpy | py39+ | no heal site in repository code below the test |
| R2E | `4e68aba658a6` | numpy | py37 | no heal site in repository code below the test |
| R2E | `57b16ed56858` | numpy | py37 | no heal site in repository code below the test |
| R2E | `8da9c711446a` | numpy | py37 | no heal site in repository code below the test |
| R2E | `a8a6f050e71f` | scrapy | py39+ | no heal site in repository code below the test |
| R2E | `aa422b7c391a` | numpy | py37 | no heal site in repository code below the test |
| R2E | `d18156b00d42` | numpy | py37 | no heal site in repository code below the test |
| R2E | `f1aaf62f181e` | pandas | py37 | no heal site in repository code below the test |
| SWE | `08ca2de4a52d` | openlibrary | py39+ | no heal site in repository code below the test |
| SWE | `30e685da9d8e` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `414a62289216` | qutebrowser | py38 | worker thread in the failing run (thread filter) |
| SWE | `4e2d45dfe070` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `4e4998fc6b10` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `4ee1eb3b1025` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `75c4ef3dc20d` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `7bd96dc1c505` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `8f79d26c613d` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `a69c0811354c` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `ad508286e356` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `b5fe07999931` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `d180cae7691e` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `e21e5c0d083d` | scikit-learn | py36 | Python 3.6: not supported by the protocol |
| SWE | `e87556e402bc` | astropy | py36 | Python 3.6: not supported by the protocol |
