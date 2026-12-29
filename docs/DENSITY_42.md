# Two servers on the same CPU allocation · 42 s

The first series had a delayed startup. This follow-up keeps every other setting and extends both measurement windows. [Initial results](DENSITY.md).

Each pair ran two independent Linux SRCDS processes on the **same two logical CPUs** (0 and 1). They shared the WSL2 guest described in [Benchmarks](../BENCHMARKS.md). Both ran Vanilla or both ran Turbo on Balanced settings, with one worker per Turbo server. The operating system could schedule other work on the same CPUs.

Each process used Sandbox on `gm_construct`, 64 server bots, 48 moving drums and 16 GLua query batches per tick. A neutral probe measured the game thread. The [mixed scene](../bench/README.md#workloads) used six seconds of warm-up and a 42 s measurement per server. Each pair used fresh processes. Three rounds alternated which build ran first.

## Pair results

| Pair | Round | Servers | Shared time (s) | Trial checks |
|---|---|---|---:|---|
| 1 | 1 | Vanilla | 40.037 | Pass |
| 2 | 1 | Turbo | 41.666 | Miss |
| 3 | 2 | Turbo | 40.510 | Miss |
| 4 | 2 | Vanilla | 41.269 | Pass |
| 5 | 3 | Vanilla | 41.365 | Miss |
| 6 | 3 | Turbo | 40.623 | Pass |

Each trial requires both servers to finish cleanly, record input and movement for every bot, maintain at least 98% of the 66.67 Hz target, keep P99 thread CPU within 15 ms and have no tick interval above 250 ms. Turbo must finish with zero outstanding or dropped jobs. A missed performance target stays in the comparison.

The harness reads the modification times of its start and end markers on the same Linux filesystem. It checks each span against the server's elapsed time within 100 ms. The shared interval must cover at least 90% of the longer measurement. Metrics cover each full window, including any unmatched edges. Scheduling and file timestamp resolution limit the precision of the overlap estimate.

## Median across three pairs

| Servers | Lower Hz | Mean thread CPU (ms) | Higher P99 CPU (ms) | Sum process CPU (%) | Larger RSS peak (MiB) |
|---|---:|---:|---:|---:|---:|
| Vanilla | 66.67 | 3.560 | 5.277 | 48.4 | 250.8 |
| Turbo | 66.67 | 3.342 | 5.097 | 45.5 | 251.1 |

First combine the two servers in each pair, then take the median across rounds. The thread mean gives both servers equal weight. The tail uses the larger of the two per-server P99 values. Process CPU is the sum of sampled means, where 100% equals one logical CPU. Peak RSS is the larger individual sampled peak.

With these two servers, Turbo changed median mean thread CPU by **-6.1%** and summed process CPU by **-6.0%** relative to Vanilla.

This test cannot establish a change in hosting capacity. It checks one allocation and a fixed pair of instances. A capacity study would increase the instance count until a sustained limit, repeat the boundary and include real client traffic.

## All processes

| Pair | Server | Moving bots | Hz | Mean CPU (ms) | P99 CPU (ms) | Process CPU (%) | Peak RSS (MiB) | Exit and hook |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | Vanilla 1 | 64 | 66.67 | 3.628 | 5.277 | 24.7 | 250.5 | Yes |
| 1 | Vanilla 2 | 64 | 66.67 | 3.591 | 5.242 | 24.4 | 250.8 | Yes |
| 2 | Turbo 1 | 64 | 66.67 | 3.322 | 4.921 | 22.6 | 250.6 | Yes |
| 2 | Turbo 2 | 62 | 66.67 | 3.346 | 4.938 | 22.8 | 250.7 | Yes |
| 3 | Turbo 1 | 62 | 66.67 | 3.366 | 5.132 | 22.9 | 251.1 | Yes |
| 3 | Turbo 2 | 64 | 66.67 | 3.335 | 4.984 | 22.7 | 250.6 | Yes |
| 4 | Vanilla 1 | 64 | 66.67 | 3.569 | 5.459 | 24.2 | 249.9 | Yes |
| 4 | Vanilla 2 | 64 | 66.67 | 3.549 | 5.320 | 24.1 | 249.8 | Yes |
| 5 | Vanilla 1 | 62 | 66.67 | 3.531 | 5.272 | 23.9 | 251.9 | Yes |
| 5 | Vanilla 2 | 63 | 66.67 | 3.588 | 5.225 | 24.3 | 250.8 | Yes |
| 6 | Turbo 1 | 64 | 66.67 | 3.356 | 5.016 | 22.8 | 251.8 | Yes |
| 6 | Turbo 2 | 64 | 66.67 | 3.328 | 5.097 | 22.6 | 251.4 | Yes |

[Summary](results/density-42/summary.json) · [Per-tick and host measurements](results/density-42)

## Repeat the experiment

Prepare four separate installations using the [benchmark guide](../bench/README.md). Use an unprivileged Linux account and two free loopback ports. The report generator targets the [recorded release environment](MEASUREMENTS.md).

```sh
python3 -B bench/density.py measure --vanilla lab/vanilla lab/vanilla2 --turbo lab/turbo lab/turbo2 --probe gmsv_sstprobe_linux64.dll --out results/density-42 --extended
python3 -B bench/density.py report --input results/density-42 --output rebuilt --extended
```

To audit the published data offline, use `--input docs/results/density-42 --extended`. The report generator verifies the plan, replays timing and process statistics from the traces and checks the release versions before writing the report. The command returns 1 after writing if a pair failed the overlap check.
