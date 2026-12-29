# Native worker scaling

This standalone C++ test measures a sustained stream of independent spatial jobs. Both paths execute the same [Job::run](../native/core.hpp) code. Direct runs each job on the driver thread. The pool accepts up to 16 outstanding jobs.

![Spatial job throughput](assets/bench/pool/throughput.svg)

| Execution | Jobs/s | Range | Relative to direct | P50, ms | P99, ms |
|---|---:|---:|---:|---:|---:|
| Direct | 1,613.8 | 1,610.4–1,623.0 | 1.00× | 0.608 | 0.840 |
| 1 worker | 1,668.9 | 1,662.3–1,673.2 | 1.03× | 9.531 | 10.660 |
| 2 workers | 3,373.5 | 3,350.9–3,380.0 | 2.08× | 4.740 | 5.019 |
| 4 workers | 6,730.8 | 6,728.4–6,754.8 | 4.17× | 2.377 | 2.621 |
| 6 workers | 10,018.6 | 9,868.8–10,077.1 | 6.18× | 1.610 | 1.933 |
| 8 workers | 12,106.4 | 11,873.8–12,218.1 | 7.51× | 1.261 | 1.700 |

Jobs/s is the median of five timed batches. The range shows the slowest and fastest batch. Relative throughput is the median of five ratios, each paired with the direct batch in the same round. The chart treats worker counts as ordered categories.

P50 and P99 are medians of the five within-batch nearest-rank percentiles. Each latency runs from before copying one job to verification of its retrieved results. A deeper queue can raise throughput while delaying an individual answer.

## CPU time per 1,536-job batch

| Execution | Driver CPU, ms | Whole process CPU, ms |
|---|---:|---:|
| Direct | 951.75 | 951.75 |
| 1 worker | 33.24 | 954.14 |
| 2 workers | 21.04 | 930.85 |
| 4 workers | 16.34 | 926.99 |
| 6 workers | 29.48 | 945.95 |
| 8 workers | 28.66 | 1039.44 |

The driver includes direct calculation in the synchronous case. In the pool case it prepares inputs, submits jobs, polls and checks output. Process CPU includes the driver and all workers. These are medians of Linux thread and process CPU clocks. Concurrent work can consume more CPU milliseconds than the elapsed wall time.

## Method

- Linux reported **20 available logical CPUs** via `sched_getaffinity`. The test changes only the explicit worker count. The scheduler places threads. See [host and game measurements](../BENCHMARKS.md).
- Each round shifts the starting variant one position. Pool startup, 64 warm-up jobs per variant and shutdown are outside the timed batch. These are warm measurements.
- The driver cycles through 16 snapshots generated with a fixed seed of 2718. Every job allocates fresh vectors and copies 4,096 points and 1,024 spheres. Snapshot generation and independent linear reference scans run before measurement.
- Timed work includes job construction, copies, index construction, searches, draining, result checks and disposal. An empty poll requests a 50 µs sleep. Actual sleep can be longer.
- The driver checks all 1,572,864 count, nearest-index and squared-distance results per batch. All 30 rows must agree on cumulative hits and index totals, with no rejected or outstanding jobs at the end.

There is no SRCDS process, GLua conversion, callback budget, competing physics load or automatic worker selection in this test. Use the game benchmarks to judge tick time and delivery latency.

## Reproduce

From the repository root with Zig 0.17.1, build for Linux x86-64. Run the executable on a quiet Linux host. Save the [CSV](results/pool.csv) alongside the report.

```sh
zig c++ -std=c++20 -target x86_64-linux-gnu.2.28 -O2 -g0 -s -pthread -Inative bench/pool.cpp -o pool
mkdir -p rebuilt/results
./pool > rebuilt/results/pool.csv
python3 -B bench/pool_report.py --input rebuilt/results/pool.csv --output rebuilt
```

To replay the published data, use `--input docs/results/pool.csv`. The generator reads the CSV in place and writes the report and SVG only.
