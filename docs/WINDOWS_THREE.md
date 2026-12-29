# Three Windows dedicated servers compared

One server at a time on Windows 11, x86-64 branch 27328237, game 261211. Sandbox on gm_construct, all 20 logical processors available, 64 server bots, 128 slots and the same counter probe. Five launches per configuration with a rotating start order, 4 seconds of warm-up and 12 seconds of measurement. HolyLib 0.8 used `-holylib_enable_filesystem 0`. Turbo 1.0.0 used Balanced defaults. See [compatibility notes](HOLYLIB_COMPARISON.md).

The P99 column measures **wall time between ticks**, including waiting. Windows CPU time is quantized and is shown as a mean only. Cycle counts also depend on clock frequency. A lower P99 interval describes cadence and cannot establish an equivalent reduction in work.

| Server | OK | Min. moved | Hz | P99 interval, ms | Mean CPU, ms | Mean cycles, M | RSS peak, MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Vanilla | 5/5 | 64 | 66.673 | 28.385 | 0.839 | 9.613 | 250.457 |
| HolyLib (FS off) | 5/5 | 64 | 66.629 | 28.393 | 0.742 | 10.057 | 276.059 |
| SRCDS Turbo | 5/5 | 64 | 66.668 | 15.392 | 1.112 | 10.065 | 251.406 |

Except for counts and minimum movement, the values are medians of successful launches.

The native Windows timer request, scheduling and the rest of the runtime all contribute. A [separate controlled test](TIMER.md) isolated the timer setting.

![P99 interval](assets/bench/windows3/interval-p99-ms.svg)

## Individual trials

The maximum includes waits. An exit timeout excludes the run from the medians above. Its measured interval trace is still available.

| Run | Status | Hz | P99, ms | Maximum, ms | Gaps >50 / 100 / 250 ms | Exit wait, s |
|---|---|---:|---:|---:|---:|---:|
| 0001-vanilla-64 | ok | 66.658 | 28.385 | 30.936 | 0 / 0 / 0 | 0.500 |
| 0002-holy_nofs-64 | ok | 66.606 | 28.195 | 29.277 | 0 / 0 / 0 | 0.781 |
| 0003-turbo-64 | ok | 66.668 | 16.451 | 21.287 | 0 / 0 / 0 | 0.453 |
| 0004-holy_nofs-64 | ok | 66.641 | 28.880 | 29.545 | 0 / 0 / 0 | 0.750 |
| 0005-turbo-64 | ok | 66.665 | 15.392 | 21.754 | 0 / 0 / 0 | 0.437 |
| 0006-vanilla-64 | ok | 66.657 | 28.416 | 29.602 | 0 / 0 / 0 | 0.437 |
| 0007-turbo-64 | ok | 66.668 | 15.819 | 21.218 | 0 / 0 / 0 | 0.500 |
| 0008-vanilla-64 | ok | 66.675 | 28.125 | 29.286 | 0 / 0 / 0 | 0.469 |
| 0009-holy_nofs-64 | ok | 66.701 | 28.393 | 29.838 | 0 / 0 / 0 | 0.781 |
| 0010-vanilla-64 | ok | 66.701 | 28.369 | 29.396 | 0 / 0 / 0 | 0.453 |
| 0011-holy_nofs-64 | ok | 66.629 | 28.606 | 29.458 | 0 / 0 / 0 | 0.782 |
| 0012-turbo-64 | ok | 66.668 | 15.359 | 18.515 | 0 / 0 / 0 | 0.453 |
| 0013-holy_nofs-64 | ok | 66.591 | 28.044 | 28.967 | 0 / 0 / 0 | 0.766 |
| 0014-turbo-64 | ok | 66.668 | 15.232 | 17.930 | 0 / 0 / 0 | 0.453 |
| 0015-vanilla-64 | ok | 66.673 | 28.667 | 29.388 | 0 / 0 / 0 | 0.453 |

## Reproduce

Prepare [three disposable copies](../bench/README.md) with the same addons and settings. Run on Windows from the repository root.

```powershell
python bench/run.py --server vanilla=lab/vanilla --server holy_nofs=lab/holy --server turbo=lab/turbo --out results/win3 --probe gmsv_sstprobe_win64.dll --bots 64 --scene game --seconds 12 --warmup 4 --repeat 5 --cpus all --continue-on-error --shutdown-timeout 60 --startup-timeout 40
python bench/windows_three.py --input results/win3 --output rebuilt
```

[Run index](results/win3/summary.json) · [Tick traces](results/win3/) · [Processor assignments](WINDOWS.md) · [Shutdown follow-up](SHUTDOWN.md)
