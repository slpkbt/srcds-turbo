# Windows timer on and off

One server at a time on Windows 11, x86-64 branch 27328237, game 261211. Sandbox on gm_construct, all 20 logical processors available, 64 server bots, 128 slots and the same counter probe. Five launches per configuration with a rotating start order, 4 seconds of warm-up and 12 seconds of measurement. SRCDS Turbo 1.0.0 ran in both cases. Two installations differed only in the Balanced setting `precision`. A fresh telemetry snapshot after each clean exit confirmed whether the runtime successfully requested a 1 ms timer period.

The P99 column measures **wall time between ticks**, including waiting. Windows CPU time is quantized and is shown as a mean only. Cycle counts also depend on clock frequency. A lower P99 interval describes cadence and cannot establish an equivalent reduction in work.

| Server | OK | Min. moved | Hz | P99 interval, ms | Mean CPU, ms | Mean cycles, M | RSS peak, MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| On | 5/5 | 64 | 66.668 | 15.489 | 1.307 | 10.458 | 251.195 |
| Off | 4/5 | 64 | 66.644 | 28.695 | 1.132 | 10.102 | 251.315 |

Except for counts and minimum movement, the values are medians of successful launches.

The timer request can increase wakeups and power use. Neither was measured here. Windows may schedule a background process differently on another machine. The requested game tickrate is unchanged.

See the [follow-up on the same installations](TIMER_REPEAT.md) and the [shutdown investigation](SHUTDOWN.md).

![P99 interval](assets/bench/timer/interval-p99-ms.svg)

## Individual trials

The maximum includes waits. An exit timeout excludes the run from the medians above. Its measured interval trace is still available.

| Run | Status | Hz | P99, ms | Maximum, ms | Gaps >50 / 100 / 250 ms | Exit wait, s |
|---|---|---:|---:|---:|---:|---:|
| 0001-turbo-64 | ok | 65.769 | 16.099 | 662.458 | 1 / 1 / 1 | 15.938 |
| 0002-turbo_off-64 | ok | 66.641 | 28.698 | 29.261 | 0 / 0 / 0 | 0.469 |
| 0003-turbo_off-64 | ok | 66.647 | 28.223 | 29.602 | 0 / 0 / 0 | 0.563 |
| 0004-turbo-64 | ok | 66.668 | 15.489 | 20.197 | 0 / 0 / 0 | 0.485 |
| 0005-turbo-64 | ok | 66.668 | 15.382 | 19.296 | 0 / 0 / 0 | 0.453 |
| 0006-turbo_off-64 | unclean_exit | 66.650 | 27.865 | 29.590 | 0 / 0 / 0 | 60.078 |
| 0007-turbo_off-64 | ok | 66.617 | 28.731 | 29.678 | 0 / 0 / 0 | 0.469 |
| 0008-turbo-64 | ok | 66.668 | 18.129 | 23.571 | 0 / 0 / 0 | 0.469 |
| 0009-turbo-64 | ok | 66.667 | 15.212 | 17.397 | 0 / 0 / 0 | 0.468 |
| 0010-turbo_off-64 | ok | 66.697 | 28.692 | 29.570 | 0 / 0 / 0 | 0.454 |

## Reproduce

Prepare [two disposable copies](../bench/README.md) with the same release. Keep all defaults except for `"precision": false` on the second copy. Run on Windows from the repository root.

```powershell
python bench/run.py --server turbo=lab/turbo --server turbo_off=lab/off --record-precision --out results/timer --probe gmsv_sstprobe_win64.dll --bots 64 --scene game --seconds 12 --warmup 4 --repeat 5 --cpus all --continue-on-error --shutdown-timeout 60 --startup-timeout 40
python bench/windows_three.py --input results/timer --output rebuilt --timer
```

[Run index](results/timer/summary.json) · [Tick traces](results/timer/) · [Processor assignments](WINDOWS.md) · [Shutdown follow-up](SHUTDOWN.md)
