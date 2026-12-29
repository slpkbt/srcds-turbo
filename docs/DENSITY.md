# Two servers on the same CPU allocation · 18 s

The release campaign recorded a delayed start in the last pair of this series. The [longer repeat](DENSITY_42.md) keeps both sets of results separate.

Each pair ran two independent Linux SRCDS processes on the **same two logical CPUs** (0 and 1). They shared the WSL2 guest described in [Benchmarks](../BENCHMARKS.md). Both ran Vanilla or both ran Turbo on Balanced settings, with one worker per Turbo server. The operating system could schedule other work on the same CPUs.

Each process used Sandbox on `gm_construct`, 64 server bots, 48 moving drums and 16 GLua query batches per tick. A neutral probe measured the game thread. The [mixed scene](../bench/README.md#workloads) used six seconds of warm-up and a 18 s measurement per server. Each pair used fresh processes. Three rounds alternated which build ran first.

## Pair results

| Pair | Round | Servers | Shared time (s) | Trial checks |
|---|---|---|---:|---|
| 1 | 1 | Vanilla | 17.921 | Pass |
| 2 | 1 | Turbo | 17.772 | Miss |
| 3 | 2 | Turbo | 17.636 | Pass |
| 4 | 2 | Vanilla | 17.696 | Pass |
| 5 | 3 | Vanilla | 17.362 | Pass |
| 6 | 3 | Turbo | 14.801 | Insufficient overlap |

Each trial requires both servers to finish cleanly, record input and movement for every bot, maintain at least 98% of the 66.67 Hz target, keep P99 thread CPU within 15 ms and have no tick interval above 250 ms. Turbo must finish with zero outstanding or dropped jobs. A missed performance target stays in the comparison.

The harness reads the modification times of its start and end markers on the same Linux filesystem. It checks each span against the server's elapsed time within 100 ms. The shared interval must cover at least 90% of the longer measurement. Metrics cover each full window, including any unmatched edges. Scheduling and file timestamp resolution limit the precision of the overlap estimate.

At least one pair lacks comparable windows. No aggregate comparison is reported.

This test cannot establish a change in hosting capacity. It checks one allocation and a fixed pair of instances. A capacity study would increase the instance count until a sustained limit, repeat the boundary and include real client traffic.

## All processes

| Pair | Server | Moving bots | Hz | Mean CPU (ms) | P99 CPU (ms) | Process CPU (%) | Peak RSS (MiB) | Exit and hook |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | Vanilla 1 | 64 | 66.67 | 3.837 | 5.474 | 26.1 | 249.0 | Yes |
| 1 | Vanilla 2 | 64 | 66.67 | 3.866 | 5.562 | 26.3 | 252.2 | Yes |
| 2 | Turbo 1 | 62 | 66.67 | 3.431 | 5.656 | 23.3 | 250.2 | Yes |
| 2 | Turbo 2 | 62 | 66.67 | 3.452 | 5.261 | 23.4 | 252.9 | Yes |
| 3 | Turbo 1 | 64 | 66.67 | 3.493 | 5.446 | 23.7 | 251.1 | Yes |
| 3 | Turbo 2 | 64 | 66.67 | 3.501 | 5.218 | 23.8 | 253.1 | Yes |
| 4 | Vanilla 1 | 64 | 66.67 | 3.691 | 5.533 | 25.1 | 250.3 | Yes |
| 4 | Vanilla 2 | 64 | 66.67 | 3.675 | 5.476 | 25.0 | 252.2 | Yes |
| 5 | Vanilla 1 | 64 | 66.67 | 3.613 | 5.288 | 24.6 | 249.3 | Yes |
| 5 | Vanilla 2 | 64 | 66.67 | 3.606 | 5.264 | 24.6 | 252.2 | Yes |
| 6 | Turbo 1 | 64 | 66.67 | 3.486 | 5.041 | 23.7 | 250.5 | Yes |
| 6 | Turbo 2 | 62 | 66.67 | 3.360 | 5.210 | 22.9 | 253.4 | Yes |

[Summary](results/density/summary.json) · [Per-tick and host measurements](results/density)

## Repeat the experiment

Prepare four separate installations using the [benchmark guide](../bench/README.md). Use an unprivileged Linux account and two free loopback ports. The report generator targets the [recorded release environment](MEASUREMENTS.md).

```sh
python3 -B bench/density.py measure --vanilla lab/vanilla lab/vanilla2 --turbo lab/turbo lab/turbo2 --probe gmsv_sstprobe_linux64.dll --out results/density
python3 -B bench/density.py report --input results/density --output rebuilt
```

To audit the published data offline, use `--input docs/results/density`. The report generator verifies the plan, replays timing and process statistics from the traces and checks the release versions before writing the report. The command returns 1 after writing if a pair failed the overlap check.
