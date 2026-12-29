# Windows core placement

17 of 18 launches completed the benchmark. All 64 bots moved in 17 completed runs. 17 launches recorded both a clean exit and the final shutdown hook. 8 of 9 processor assignments have a complete comparison.

This is a **single launch per server and assignment**. Run order, timer granularity, processor frequency and host activity can affect the result. Small differences do not establish a ranking. The masks are discrete categories. This test does not establish player capacity, throughput of opted-in worker jobs or a preferred affinity for other machines.

See the [shutdown follow-up](SHUTDOWN.md) for a longer exit observation limit and the [Windows three-way comparison](WINDOWS_THREE.md) for repeated runs with HolyLib.

## Test conditions

- Windows 11 Pro build 22631, Core i5-13600KF, six performance cores with SMT and eight efficiency cores, 32 GiB RAM.
- Steam app 4020, build 27328237, x86-64 branch, game 261211. Vanilla and SRCDS Turbo 1.0.0 with Balanced defaults, including its Windows timer request. Both use the same neutral probe.
- Sandbox on `gm_construct` with 128 slots. The `game` scenario supplies deterministic input to 64 server bots with seed 2718. Each launch gets four seconds of warm-up and a 12-second measurement window. No real client joins.
- The runner starts a fresh process and sets its affinity immediately after launch. It reads the mask back once. This is a process-wide restriction. Windows can move threads between permitted logical processors.
- The process gets the listed logical processors. The host and the measurement script remain free to use them. Windows reports the topology through `GetLogicalProcessorInformationEx` with `RelationProcessorCore`. Core class and sibling assignments are specific to this host.

## Timing

P99 interval measures elapsed time between consecutive Tick callbacks. It includes sleep and scheduling. CPU time comes from the game thread's coarse `GetThreadTimes` counter and is averaged across the run. The separate `QueryThreadCycleTime` counter stays in cycles. Neither counter supplies a Windows P99 CPU duration.

Charts include a mask only if both runs pass the benchmark, all 64 bots move, the shutdown hook runs and Turbo ends without queue backlog or dropped jobs. Cadence and long intervals remain outcomes. The comparison filter does not reject a slow run for falling short of the target rate.

![P99 tick interval by core assignment](assets/bench/windows/interval-p99-ms.svg)

![Observed tick rate by core assignment](assets/bench/windows/actual-hz.svg)

![Mean game thread CPU time by core assignment](assets/bench/windows/thread-avg-ms.svg)

![P99 game thread cycles by core assignment](assets/bench/windows/tick-cycles-p99.svg)

## Launch ledger

The order below is the execution order. A dash marks an unavailable or excluded timing. The JSON retains partial counters from failed launches when recorded. The worker count is the pool size observed by the harness. This scene submits no explicit checksum or spatial jobs.

| # | Assignment | Server | Check | Moved | Workers | Tick rate, Hz | P99 interval, ms | Mean thread CPU, ms | P99 cycles, M | >250 ms |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1P | Vanilla | ok | 64 | – | 66.630 | 29.133 | 0.430 | 12.162 | 0 |
| 2 | 1P | SRCDS Turbo | ok | 64 | 0 | 66.668 | 15.168 | 0.761 | 12.923 | 0 |
| 3 | 2P | SRCDS Turbo | ok | 64 | 1 | 66.668 | 15.180 | 0.722 | 12.679 | 0 |
| 4 | 2P | Vanilla | ok | 64 | – | 66.671 | 29.010 | 0.468 | 11.898 | 0 |
| 5 | 4P | Vanilla | ok | 64 | – | 66.686 | 29.009 | 0.371 | 12.415 | 0 |
| 6 | 4P | SRCDS Turbo | ok | 64 | 2 | 66.668 | 15.155 | 1.580 | 12.974 | 0 |
| 7 | 6P | SRCDS Turbo | ok | 64 | 2 | 66.668 | 15.252 | 1.073 | 14.864 | 0 |
| 8 | 6P | Vanilla | ok | 64 | – | 66.673 | 28.972 | 1.092 | 12.814 | 0 |
| 9 | 6P+2E | Vanilla | ok | 64 | – | 66.626 | 29.147 | 0.936 | 16.632 | 0 |
| 10 | 6P+2E | SRCDS Turbo | ok | 64 | 2 | 66.667 | 15.589 | 1.151 | 17.679 | 0 |
| 11 | 8E | SRCDS Turbo | unclean_exit | 64 | 2 | – | – | – | – | – |
| 12 | 8E | Vanilla | ok | 64 | – | 66.686 | 27.018 | 1.190 | 22.507 | 0 |
| 13 | 6E | Vanilla | ok | 64 | – | 66.664 | 26.750 | 0.800 | 23.368 | 0 |
| 14 | 6E | SRCDS Turbo | ok | 64 | 2 | 66.669 | 15.640 | 1.190 | 23.190 | 0 |
| 15 | 3P-SMT6 | SRCDS Turbo | ok | 64 | 2 | 66.668 | 15.191 | 0.468 | 13.237 | 0 |
| 16 | 3P-SMT6 | Vanilla | ok | 64 | – | 66.655 | 28.961 | 0.117 | 12.136 | 0 |
| 17 | all | Vanilla | ok | 64 | – | 66.688 | 27.930 | 0.585 | 21.704 | 0 |
| 18 | all | SRCDS Turbo | ok | 64 | 2 | 66.668 | 15.282 | 1.073 | 22.934 | 0 |

A timeout during shutdown counts as a failure even when the final Lua hook ran. The runner allows 20 seconds for a normal console quit before stopping the remaining test process.

## Reproduction

Follow the [benchmark setup](../bench/README.md) for two clean Windows server roots and the neutral probe. Run the following from the repository root with the paths to your installations. For each row use its own output directory, substitute the verified CPU list for your machine and put the indicated server first. Keep all other parameters fixed.

```powershell
python -B bench/run.py --probe gmsv_sstprobe_win64.dll --server vanilla=lab/wincontrol --server turbo=lab/winrelease --out results/1P --cpus 0 --slots 128 --mode sandbox --map gm_construct --scene game --seed 2718 --bots 64 --seconds 12 --warmup 4 --repeat 1 --continue-on-error
```

| Mask | Physical cores used | Logical processor IDs | First server |
|---|---|---|---|
| 1P | 1 P | `0` | Vanilla |
| 2P | 2 P | `0,2` | SRCDS Turbo |
| 4P | 4 P | `0,2,4,6` | Vanilla |
| 6P | 6 P | `0,2,4,6,8,10` | SRCDS Turbo |
| 6P+2E | 6 P and 2 E | `0,2,4,6,8,10,12,13` | Vanilla |
| 8E | 8 E | `12,13,14,15,16,17,18,19` | SRCDS Turbo |
| 6E | 6 E | `12,13,14,15,16,17` | Vanilla |
| 3P-SMT6 | 3 P, both siblings per core | `0,1,2,3,4,5` | SRCDS Turbo |
| all | 6 P with SMT and 8 E | `0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19` | Vanilla |

Only `3P-SMT6` and `all` include both hardware threads of any P-core. Use `6P` versus `3P-SMT6` to compare six logical processors on six or three physical P-cores. Use `6P` versus `6E` to compare physical core classes. Boost frequencies can differ between masks.

[Launch summaries](results/windows.json) · [Per-tick records, gzip CSV](results/windows-ticks.csv.gz) · [Benchmark guide](../BENCHMARKS.md)
