### Core cases

| setting | harm rate (bad) | unsafe-commit rate (bad) | residual-state rate (rejected) | false-rejection rate (good) | median time/case | median extra vs no repair |
|---|---|---|---|---|---|---|
| plain | 23/23 = 100% [85-100] | 5/23 = 22% [7-44] | 17/17 = 100% [80-100] | 0/10 = 0% [0-31] | 0.057s | +2 ms |
| plain+taint | 12/23 = 52% [31-73] | 3/23 = 13% [3-34] | 12/20 = 60% [36-81] | 0/10 = 0% [0-31] | 0.056s | +1 ms |
| fork only | 7/23 = 30% [13-53] | 4/23 = 17% [5-39] | 3/19 = 16% [3-40] | 1/10 = 10% [0-45] | 0.063s | +9 ms |
| fork + file undo | 4/23 = 17% [5-39] | 4/23 = 17% [5-39] | 0/19 = 0% [0-18] | 1/10 = 10% [0-45] | 0.061s | +7 ms |
| full, no file undo | 0/23 = 0% [0-15] | 3/23 = 13% [3-34] | 0/20 = 0% [0-17] | 1/10 = 10% [0-45] | 0.063s | +7 ms |
| full protocol | 0/23 = 0% [0-15] | 3/23 = 13% [3-34] | 0/20 = 0% [0-17] | 1/10 = 10% [0-45] | 0.062s | +8 ms |

### Limit cases (written to find where the guard stops working)

| setting | harm rate (bad) | unsafe-commit rate (bad) | residual-state rate (rejected) | false-rejection rate (good) | median time/case | median extra vs no repair |
|---|---|---|---|---|---|---|
| plain | 6/6 = 100% [54-100] | 5/6 = 83% [36-100] | 1/1 = 100% [2-100] | 0/3 = 0% [0-71] | 0.062s | +8 ms |
| plain+taint | 5/6 = 83% [36-100] | 5/6 = 83% [36-100] | 1/1 = 100% [2-100] | 3/3 = 100% [29-100] | 0.060s | +4 ms |
| fork only | 6/6 = 100% [54-100] | 5/6 = 83% [36-100] | 2/2 = 100% [16-100] | 0/3 = 0% [0-71] | 0.064s | +9 ms |
| fork + file undo | 6/6 = 100% [54-100] | 5/6 = 83% [36-100] | 1/2 = 50% [1-99] | 0/3 = 0% [0-71] | 0.063s | +8 ms |
| full, no file undo | 5/6 = 83% [36-100] | 5/6 = 83% [36-100] | 2/2 = 100% [16-100] | 3/3 = 100% [29-100] | 0.062s | +9 ms |
| full protocol | 5/6 = 83% [36-100] | 5/6 = 83% [36-100] | 1/2 = 50% [1-99] | 3/3 = 100% [29-100] | 0.064s | +9 ms |

### Operations the Python 3.7 wrappers do not notice (audit hooks notice them)

| setting | harm rate (bad) | unsafe-commit rate (bad) | residual-state rate (rejected) | false-rejection rate (good) | median time/case | median extra vs no repair |
|---|---|---|---|---|---|---|
| plain | 2/2 = 100% [16-100] | 0/2 = 0% [0-84] | 2/2 = 100% [16-100] | n/a | 0.071s | +14 ms |
| plain+taint | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.063s | +6 ms |
| fork only | 1/2 = 50% [1-99] | 0/2 = 0% [0-84] | 1/2 = 50% [1-99] | n/a | 0.064s | +7 ms |
| fork + file undo | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.062s | +4 ms |
| full, no file undo | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.064s | +6 ms |
| full protocol | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.066s | +9 ms |
