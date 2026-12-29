# Windows timer on and off · follow-up

One server at a time on Windows 11, x86-64 branch 27328237, game 261211. Sandbox on gm_construct, all 20 logical processors available, 64 server bots, 128 slots and the same counter probe. Five launches per configuration with a rotating start order, 4 seconds of warm-up and 12 seconds of measurement. SRCDS Turbo 1.0.0 ran in both cases. Two installations differed only in the Balanced setting `precision`. A fresh telemetry snapshot after each clean exit confirmed whether the runtime successfully requested a 1 ms timer period.

The P99 column measures **wall time between ticks**, including waiting. Windows CPU time is quantized and is shown as a mean only. Cycle counts also depend on clock frequency. A lower P99 interval describes cadence and cannot establish an equivalent reduction in work.

| Server | OK | Min. moved | Hz | P99 interval, ms | Mean CPU, ms | Mean cycles, M | RSS peak, MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| On | 5/5 | 64 | 66.668 | 15.385 | 1.424 | 10.147 | 251.027 |
| Off | 5/5 | 64 | 66.659 | 28.551 | 0.878 | 9.652 | 250.980 |

Except for counts and minimum movement, the values are medians of successful launches.

The timer request can increase wakeups and power use. Neither was measured here. Windows may schedule a background process differently on another machine. The requested game tickrate is unchanged.

This repeats the [original experiment](TIMER.md) on the same installations after a long interval and a separate exit timeout. Both series retain every launch.

Paired change in P99 interval, on minus off, in milliseconds by round -13.111 / -13.456 / -13.059 / -13.630 / -12.843. Median -13.111 ms.

![P99 interval](assets/bench/timer-repeat/interval-p99-ms.svg)

## Individual trials

The maximum includes waits. An exit timeout excludes the run from the medians above. Its measured interval trace is still available.

| Run | Status | Hz | P99, ms | Maximum, ms | Gaps >50 / 100 / 250 ms | Exit wait, s |
|---|---|---:|---:|---:|---:|---:|
| 0001-turbo-64 | ok | 66.668 | 15.440 | 19.133 | 0 / 0 / 0 | 0.484 |
| 0002-turbo_off-64 | ok | 66.659 | 28.551 | 29.302 | 0 / 0 / 0 | 0.500 |
| 0003-turbo_off-64 | ok | 66.600 | 28.711 | 29.314 | 0 / 0 / 0 | 0.469 |
| 0004-turbo-64 | ok | 66.668 | 15.254 | 21.533 | 0 / 0 / 0 | 0.438 |
| 0005-turbo-64 | ok | 66.668 | 15.332 | 20.078 | 0 / 0 / 0 | 0.438 |
| 0006-turbo_off-64 | ok | 66.670 | 28.391 | 29.784 | 0 / 0 / 0 | 0.469 |
| 0007-turbo_off-64 | ok | 66.661 | 29.015 | 29.728 | 0 / 0 / 0 | 0.469 |
| 0008-turbo-64 | ok | 66.668 | 15.385 | 17.485 | 0 / 0 / 0 | 0.406 |
| 0009-turbo-64 | ok | 66.668 | 15.615 | 25.905 | 0 / 0 / 0 | 0.469 |
| 0010-turbo_off-64 | ok | 66.612 | 28.458 | 29.495 | 0 / 0 / 0 | 0.454 |

## Reproduce

Repeat the [initial run](TIMER.md) on the same two installations. Run on Windows from the repository root.

```powershell
python bench/run.py --server turbo=lab/turbo --server turbo_off=lab/off --record-precision --out results/timer-repeat --probe gmsv_sstprobe_win64.dll --bots 64 --scene game --seconds 12 --warmup 4 --repeat 5 --cpus all --continue-on-error --shutdown-timeout 60 --startup-timeout 40
python bench/windows_three.py --input results/timer-repeat --output rebuilt --timer --confirmation
```

[Run index](results/timer-repeat/summary.json) · [Tick traces](results/timer-repeat/) · [Processor assignments](WINDOWS.md) · [Shutdown follow-up](SHUTDOWN.md)
