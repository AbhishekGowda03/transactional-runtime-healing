# RQ2: residual in-process state of failed plain healing attempts (HealBench, replayed repairs)

Plain healing with the residual-state meter (`plain+meter`), replaying the repairs plain recorded in the final runs. Counted per failed attempt: net residue = names the meter finds changed by the attempt, minus names that also differ between two snapshots taken before the repair (meter noise).

| tier | runs | tasks | failed attempts | measured | with net residue (95% CI) | with meter noise | with external residue | runs identical to the final plain run |
|---|---|---|---|---|---|---|---|---|
| R2E 3.9+ | 12 | 7 | 21 | 21 | 15 [48, 89] | 0 | 0 | 12 of 12 |
| R2E 3.8 | 5 | 2 | 95 | 95 | 1 [0, 6] | 0 | 0 | 5 of 5 |
| SWE 3.9+ | 5 | 3 | 5 | 5 | 2 [5, 85] | 0 | 0 | 5 of 5 |
| SWE 3.8 | 5 | 2 | 4 | 4 | 1 [1, 81] | 0 | 0 | 3 of 5 |
| **all** | 27 | 14 | 125 | 125 | **19** [9, 23] | 0 | 0 | 25 of 27 |

## Failed attempts with net residue

- R2E 3.8 pandas `52c9181de6c2` r2 merge.py:1742 (REJECTED_REPAIR_ERROR): local:0:__init__:self
- R2E 3.9+ numpy `3b89f5227e7d` r1 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r1 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r1 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r1 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r2 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r2 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r2 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r2 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r3 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r3 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r3 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ numpy `3b89f5227e7d` r3 function_base.py:284 (REJECTED_REPAIR_ERROR): module:numpy.core.overrides.ARRAY_FUNCTIONS, module:numpy.testing.overrides._array_functions
- R2E 3.9+ pillow `9707d33ed979` r1 TiffImagePlugin.py:1526 (REJECTED_REPAIR_ERROR): local:0:_save:ifd
- R2E 3.9+ pillow `9707d33ed979` r2 TiffImagePlugin.py:1523 (REJECTED_REPAIR_ERROR): local:0:_save:ifd
- R2E 3.9+ pillow `9707d33ed979` r3 TiffImagePlugin.py:1523 (REJECTED_REPAIR_ERROR): local:0:_save:ifd
- SWE 3.8 matplotlib `006c6f2c54af` r3 __init__.py:1401 (REJECTED_REPAIR_ERROR): local:0:inner:ax
- SWE 3.9+ astropy `2bdf4518f39b` r1 function_helpers.py:891 (REJECTED_REPAIR_ERROR): module:astropy.units.astrophys._ns, module:astropy.units.cgs._ns, module:astropy.units.function.units._ns, module:astropy.units.imperial._ns, module:astropy.units.misc._ns, module:astropy.units.photometric._ns, module:astropy.units.si._ns
- SWE 3.9+ astropy `2bdf4518f39b` r2 function_helpers.py:894 (REJECTED_REPAIR_ERROR): module:astropy.units.astrophys._ns, module:astropy.units.cgs._ns, module:astropy.units.function.units._ns, module:astropy.units.imperial._ns, module:astropy.units.misc._ns, module:astropy.units.photometric._ns, module:astropy.units.si._ns

## Runs that differ from the final plain run (statuses or outcome)

- SWE 3.8 `5fe0d538f444` r1: now FAILED {'COMMITTED': 6}, final FAILED {'COMMITTED': 11, 'REJECTED_REPAIR_ERROR': 5}; replay {'hits': 9, 'misses': 3}
- SWE 3.8 `5fe0d538f444` r3: now FAILED {'REJECTED_REPAIR_ERROR': 1, 'COMMITTED': 1}, final FAILED {'REJECTED_REPAIR_ERROR': 1, 'COMMITTED': 11}; replay {'hits': 2, 'misses': 10}
