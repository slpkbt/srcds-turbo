"""Validate the native spatial-job sweep and render its report. Python 3.10+."""
import argparse
import csv
import math
from pathlib import Path
import re
from statistics import median

import charts

WORKERS = (0, 1, 2, 4, 6, 8)
ROUNDS, JOBS, POINTS, SPHERES = 5, 1536, 4096, 1024
TIMINGS = ("elapsed_ms", "jobs_per_sec", "driver_cpu_ms", "process_cpu_ms", "p50_ms", "p99_ms")
HEADER = ("round", "position", "workers", "available_cpus", "jobs", "points", "spheres",
          *TIMINGS, "peak_outstanding", "pending", "dropped", "verified_queries", "hits", "nearest_sum")


def read(path):
    """Require the complete schedule. No retries, missing rounds or filtered outliers."""
    groups = {w: [] for w in WORKERS}
    signature = None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != list(HEADER):
            raise ValueError("Unexpected pool CSV header")
        for run in range(1, ROUNDS + 1):
            for pos in range(1, len(WORKERS) + 1):
                workers = WORKERS[(run + pos - 2) % len(WORKERS)]
                fields = next(reader, [])
                prefix = f"Round {run}, position {pos}"
                if len(fields) != len(HEADER):
                    raise ValueError(f"{prefix}: missing or malformed record")
                row = {}
                for name, raw in zip(HEADER, fields):
                    pattern = r"[0-9]{1,14}\.[0-9]{6}" if name in TIMINGS else r"[0-9]{1,14}"
                    if not re.fullmatch(pattern, raw):
                        raise ValueError(f"{prefix}: invalid {name}")
                    row[name] = float(raw) if name in TIMINGS else int(raw)

                expected = dict(round=run, position=pos, workers=workers, jobs=JOBS,
                                points=POINTS, spheres=SPHERES, verified_queries=JOBS * SPHERES,
                                peak_outstanding=16 if workers else 1, pending=0, dropped=0)
                for key, value in expected.items():
                    if row[key] != value:
                        raise ValueError(f"{prefix}: expected {key}={value}")
                if row["available_cpus"] < 1 or any(row[k] <= 0 for k in TIMINGS):
                    raise ValueError(f"{prefix}: invalid processor count or timing")
                if row["driver_cpu_ms"] > row["process_cpu_ms"] + 1:
                    raise ValueError(f"{prefix}: driver CPU exceeds process CPU")
                if row["p50_ms"] > row["p99_ms"] or row["p99_ms"] > row["elapsed_ms"]:
                    raise ValueError(f"{prefix}: inconsistent job latencies")
                # Both the wall clock and derived rate are rounded to six decimals.
                if not math.isclose(row["jobs_per_sec"], 1000 * JOBS / row["elapsed_ms"],
                                    rel_tol=1e-7, abs_tol=1e-6):
                    raise ValueError(f"{prefix}: rate does not match wall time")
                for field in ("hits", "nearest_sum"):
                    if not 0 < row[field] <= JOBS * SPHERES * POINTS:
                        raise ValueError(f"{prefix}: implausible {field}")
                checks = (row["available_cpus"], row["hits"], row["nearest_sum"])
                if signature is not None and checks != signature:
                    raise ValueError(f"{prefix}: CPU count or result totals changed")
                signature = checks
                groups[workers].append(row)
        if next(reader, None) is not None:
            raise ValueError("Unexpected rows after the five rounds")
    return groups


def render(groups):
    cpus = groups[0][0]["available_cpus"]
    speeds = {w: [r["jobs_per_sec"] for r in rows] for w, rows in groups.items()}
    ratios = {w: median(v / d for v, d in zip(values, speeds[0])) for w, values in speeds.items()}
    values = {("Pool" if w else "Direct", w): speeds[w] for w in WORKERS}
    svg = charts.chart(
        "Native spatial job throughput", "jobs/s",
        "Includes input copies, queueing and result verification.",
        f"Linux · {cpus} logical CPUs available · 4,096 points × 1,024 spheres per job",
        values, "Workers", {w: str(w) if w else "Direct" for w in WORKERS})
    lines = [
        "# Native worker scaling", "",
        "This standalone C++ test measures a sustained stream of independent spatial jobs. "
        "Both paths execute the same [Job::run](../native/core.hpp) code. Direct runs each job "
        "on the driver thread. The pool accepts up to 16 outstanding jobs.", "",
        "![Spatial job throughput](assets/bench/pool/throughput.svg)", "",
        "| Execution | Jobs/s | Range | Relative to direct | P50, ms | P99, ms |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    costs = []
    for workers, rows in groups.items():
        label = "Direct" if not workers else f"{workers} worker" + ("s" if workers != 1 else "")
        rates = speeds[workers]
        p50, p99, driver, process = (
            median(r[k] for r in rows) for k in ("p50_ms", "p99_ms", "driver_cpu_ms", "process_cpu_ms"))
        lines.append(f"| {label} | {median(rates):,.1f} | {min(rates):,.1f}–{max(rates):,.1f} | "
                     f"{ratios[workers]:.2f}× | {p50:.3f} | {p99:.3f} |")
        costs.append(f"| {label} | {driver:.2f} | {process:.2f} |")
    lines.extend([
        "", "Jobs/s is the median of five timed batches. The range shows the slowest and fastest "
        "batch. Relative throughput is the median of five ratios, each paired with the direct "
        "batch in the same round. The chart treats worker counts as ordered categories.", "",
        "P50 and P99 are medians of the five within-batch nearest-rank percentiles. Each latency "
        "runs from before copying one job to verification of its retrieved results. A deeper queue "
        "can raise throughput while delaying an individual answer.", "",
        "## CPU time per 1,536-job batch", "",
        "| Execution | Driver CPU, ms | Whole process CPU, ms |", "|---|---:|---:|", *costs, "",
        "The driver includes direct calculation in the synchronous case. In the pool case it "
        "prepares inputs, submits jobs, polls and checks output. Process CPU includes the driver "
        "and all workers. These are medians of Linux thread and process CPU clocks. Concurrent "
        "work can consume more CPU milliseconds than the elapsed wall time.", "",
        "## Method", "",
        f"- Linux reported **{cpus} available logical CPUs** via `sched_getaffinity`. The test "
        "changes only the explicit worker count. The scheduler places threads. "
        "See [host and game measurements](../BENCHMARKS.md).",
        "- Each round shifts the starting variant one position. Pool startup, 64 warm-up jobs "
        "per variant and shutdown are outside the timed batch. These are warm measurements.",
        "- The driver cycles through 16 snapshots generated with a fixed seed of 2718. Every job allocates fresh "
        "vectors and copies 4,096 points and 1,024 spheres. Snapshot generation and independent "
        "linear reference scans run before measurement.",
        "- Timed work includes job construction, copies, index construction, searches, draining, "
        "result checks and disposal. An empty poll requests a 50 µs sleep. Actual sleep can be longer.",
        f"- The driver checks all {JOBS * SPHERES:,} count, nearest-index and squared-distance results per batch. "
        "All 30 rows must agree on cumulative hits and index totals, with no rejected or outstanding "
        "jobs at the end.", "",
        "There is no SRCDS process, GLua conversion, callback budget, competing physics load or "
        "automatic worker selection in this test. Use the game benchmarks to judge tick time "
        "and delivery latency.", "",
        "## Reproduce", "",
        "From the repository root with Zig 0.17.1, build for Linux x86-64. Run the executable "
        "on a quiet Linux host. Save the [CSV](results/pool.csv) alongside the report.", "",
        "```sh",
        "zig c++ -std=c++20 -target x86_64-linux-gnu.2.28 -O2 -g0 -s -pthread -Inative bench/pool.cpp -o pool",
        "mkdir -p rebuilt/results",
        "./pool > rebuilt/results/pool.csv",
        "python3 -B bench/pool_report.py --input rebuilt/results/pool.csv --output rebuilt",
        "```", "",
        "To replay the published data, use `--input docs/results/pool.csv`. The generator reads "
        "the CSV in place and writes the report and SVG only.", "",
    ])
    return "\n".join(lines), svg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Complete pool CSV")
    parser.add_argument("--output", required=True, type=Path, help="Documentation directory")
    args = parser.parse_args()
    try:
        report, svg = render(read(args.input))
        folder = args.output / "assets/bench/pool"
        folder.mkdir(exist_ok=True, parents=True)
        (folder / "throughput.svg").write_bytes(svg.encode("utf-8"))
        (args.output / "POOL.md").write_bytes(report.encode("utf-8"))
    except (ValueError, csv.Error, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
