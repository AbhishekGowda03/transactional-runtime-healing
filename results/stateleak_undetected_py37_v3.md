### Core cases

| setting | harm rate (bad) | unsafe-commit rate (bad) | residual-state rate (rejected) | false-rejection rate (good) | median time/case | median extra vs no repair |
|---|---|---|---|---|---|---|

### Limit cases (written to find where the guard stops working)

| setting | harm rate (bad) | unsafe-commit rate (bad) | residual-state rate (rejected) | false-rejection rate (good) | median time/case | median extra vs no repair |
|---|---|---|---|---|---|---|

### Direct io.FileIO write and raw _socket connect (missed by the Python 3.7 wrappers before the 28 Nov fix; audit hooks always noticed them)

| setting | harm rate (bad) | unsafe-commit rate (bad) | residual-state rate (rejected) | false-rejection rate (good) | median time/case | median extra vs no repair |
|---|---|---|---|---|---|---|
| plain | 2/2 = 100% [16-100] | 0/2 = 0% [0-84] | 2/2 = 100% [16-100] | n/a | 0.722s | -47 ms |
| plain+taint | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.719s | -51 ms |
| fork only | 1/2 = 50% [1-99] | 0/2 = 0% [0-84] | 1/2 = 50% [1-99] | n/a | 0.733s | -36 ms |
| fork + file undo | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.728s | -42 ms |
| full, no file undo | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.731s | -38 ms |
| full protocol | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | 0/2 = 0% [0-84] | n/a | 0.708s | -61 ms |
