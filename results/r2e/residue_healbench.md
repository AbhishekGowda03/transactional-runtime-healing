Residual state of failed repair attempts, HealBench final replay runs (natural repairs; the 12 injected-failure tasks are left out). In-process residue is not measured in repository runs (the meter is off), so that column is n/a.

| tier | setting | tasks | runs | attempts | failed or rejected | left external residue | in-process residue | file changes undone | undo failed |
|---|---|---|---|---|---|---|---|---|---|
| R2E 3.9+ | plain | 53 | 159 | 418 | 21 | 0 | n/a | 0 | 0 |
| R2E 3.9+ | plain+guard | 53 | 159 | 418 | 21 | 0 | n/a | 0 | 0 |
| R2E 3.9+ | fork-only | 53 | 159 | 418 | 21 | 0 | n/a | 0 | 0 |
| R2E 3.9+ | full | 53 | 159 | 418 | 24 | 0 | n/a | 0 | 0 |
| R2E 3.8 | plain | 17 | 51 | 557 | 95 | 0 | n/a | 0 | 0 |
| R2E 3.8 | plain+guard | 17 | 51 | 557 | 95 | 0 | n/a | 0 | 0 |
| R2E 3.8 | fork-only | 17 | 51 | 557 | 95 | 0 | n/a | 0 | 0 |
| R2E 3.8 | full | 17 | 51 | 557 | 95 | 0 | n/a | 0 | 0 |
| SWE 3.9+ | plain | 29 | 87 | 385 | 5 | 0 | n/a | 0 | 0 |
| SWE 3.9+ | plain+guard | 29 | 87 | 385 | 5 | 0 | n/a | 0 | 0 |
| SWE 3.9+ | fork-only | 29 | 87 | 385 | 5 | 0 | n/a | 0 | 0 |
| SWE 3.9+ | full | 29 | 87 | 385 | 5 | 0 | n/a | 0 | 0 |
| SWE 3.8 | plain | 3 | 9 | 48 | 9 | 0 | n/a | 0 | 0 |
| SWE 3.8 | plain+guard | 3 | 9 | 45 | 9 | 0 | n/a | 0 | 0 |
| SWE 3.8 | fork-only | 3 | 9 | 40 | 9 | 0 | n/a | 0 | 0 |
| SWE 3.8 | full | 3 | 9 | 34 | 4 | 0 | n/a | 0 | 0 |

Plain, all tiers: 130 failed attempts, 0 left external residue.
