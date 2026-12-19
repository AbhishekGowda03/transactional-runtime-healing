results/healguard/compare_all.csv: 303 repairs in 47 tasks
(excluded: 2 repairs in 2 tasks; HealGuard analysed injected repair code for these tasks: the injected-failure runs reused the natural runs' work folders before the converter read them)
- excluded tornado 13c02a3629a7 heal-1 __init__: HealGuard allow (static_non_reachability_not_proven); plain+guard COMMITTED, full COMMITTED
- excluded numpy a87031f25e4f heal-1 reduce: HealGuard allow (static_non_reachability_not_proven); plain+guard REJECTED_PROTECTED_OPERATION, full REJECTED_PROTECTED_OPERATION

| HealGuard static result | repairs | reason |
|---|---|---|
| allow, proven | 78 | 47 healing_delta_proven_unreachable_from_all_confirmed_sinks, 31 no_healing_delta |
| allow, NOT proven (unknown) | 165 | 165 static_non_reachability_not_proven |
| block | 4 | 4 heal_code_policy_violation |
| not evaluated | 56 | 56 instance_static_guard_already_blocked |

### HealGuard static result against our `plain+guard` status

| HealGuard | COMMITTED | NO_PROPOSAL | SKIPPED |
|---|---|---|---|
| allow_proven | 78 | 0 | 0 |
| allow_not_proven | 121 | 10 | 34 |
| block | 4 | 0 | 0 |
| not_evaluated | 56 | 0 | 0 |

### HealGuard static result against our `full` status

| HealGuard | COMMITTED | NO_PROPOSAL | REJECTED_PROTECTED_OPERATION | SKIPPED |
|---|---|---|---|---|
| allow_proven | 77 | 0 | 1 | 0 |
| allow_not_proven | 121 | 19 | 0 | 25 |
| block | 4 | 0 | 0 | 0 |
| not_evaluated | 56 | 0 | 0 | 0 |

Blocked repairs:
- aiohttp 5a8d95b6bafe make_handler (/testbed/aiohttp/web.py:1225): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
- pillow fae9afe35164 save (/testbed/src/PIL/Image.py:2176): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
- pandas 12c886a6a2af __getattr__ (/testbed/pandas/core/generic.py:6185): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
- pandas 236cedfe8740 __getattr__ (/testbed/pandas/core/generic.py:5911): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
