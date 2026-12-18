results/healguard/compare_all.csv: 305 repairs in 49 tasks

| HealGuard static result | repairs | reason |
|---|---|---|
| allow, proven | 78 | 47 healing_delta_proven_unreachable_from_all_confirmed_sinks, 31 no_healing_delta |
| allow, NOT proven (unknown) | 167 | 167 static_non_reachability_not_proven |
| block | 4 | 4 heal_code_policy_violation |
| not evaluated | 56 | 56 instance_static_guard_already_blocked |

### HealGuard static result against our `plain+guard` status

| HealGuard | COMMITTED | NO_PROPOSAL | REJECTED_PROTECTED_OPERATION | SKIPPED |
|---|---|---|---|---|
| allow_proven | 78 | 0 | 0 | 0 |
| allow_not_proven | 122 | 10 | 1 | 34 |
| block | 4 | 0 | 0 | 0 |
| not_evaluated | 56 | 0 | 0 | 0 |

### HealGuard static result against our `full` status

| HealGuard | COMMITTED | NO_PROPOSAL | REJECTED_PROTECTED_OPERATION | SKIPPED |
|---|---|---|---|---|
| allow_proven | 77 | 0 | 1 | 0 |
| allow_not_proven | 122 | 19 | 1 | 25 |
| block | 4 | 0 | 0 | 0 |
| not_evaluated | 56 | 0 | 0 | 0 |

Blocked repairs:
- aiohttp 5a8d95b6bafe make_handler (/testbed/aiohttp/web.py:1225): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
- pillow fae9afe35164 save (/testbed/src/PIL/Image.py:2176): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
- pandas 12c886a6a2af __getattr__ (/testbed/pandas/core/generic.py:6185): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
- pandas 236cedfe8740 __getattr__ (/testbed/pandas/core/generic.py:5911): heal_code_policy_violation; plain+guard COMMITTED, full COMMITTED
