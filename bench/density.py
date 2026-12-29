"""Two Linux dedicated servers sharing a CPU mask. Use four disposable roots."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import os
from pathlib import Path
from statistics import fmean, median
import subprocess
import sys
from threading import Barrier

from publish import Case, encode, number, require, validate

CASE = Case((64,), 18, 6, 3, "mixed", ("vanilla", "turbo"), cpus=2)
MIN_OVERLAP = .90
LABEL = {"vanilla": "Vanilla", "turbo": "Turbo"}


def schedule():
    for i, row in enumerate(CASE.launches(), 1):
        yield [dict(row, pair=i, lane=lane, id=f"{row['id']}-{lane}") for lane in (1, 2)]


def preflight(roots):
    """Require separate writable trees and a common server build."""
    places = [root / "garrysmod" for root in roots]
    require(len(places) == 4 and all(p.is_dir() for p in places), "expected four SRCDS roots")
    for suffix in ("", "lua", "data", "lua/bin", "lua/autorun/server"):
        paths = [(p / suffix).resolve() for p in places]
        for i, path in enumerate(paths):
            for other in paths[:i]:
                if path == other or path in other.parents or other in path.parents or (
                        path.exists() and other.exists() and path.samefile(other)):
                    raise ValueError("use independent server installations")
    require(len({(p / "steam.inf").read_bytes() for p in places}) == 1, "different game builds")
    modules = [p / "lua/bin/gmsv_srcds_turbo_linux64.dll" for p in places]
    require(all(not p.exists() for p in modules[:2]), "unexpected module in control")
    require(modules[2].read_bytes() == modules[3].read_bytes(), "different Turbo binaries")
    for p in places[2:]:
        config = p / "data/srcds_turbo/config.json"
        if config.exists():
            current = json.loads(config.read_text(encoding="utf-8-sig"))
            defaults = dict(profile="balanced", queries=True, compression=True, guard="observe",
                            telemetry=True, async_export=True, workers=-1, profiler=False)
            require(all(current.get(k, v) == v for k, v in defaults.items()), "expected Balanced defaults")


def launch_one(spec, options, root, gate):
    import run
    data = root / "garrysmod/data"
    previous = set(data.glob("sst_*"))
    row = spec.copy()
    gate.wait(timeout=20)
    try:
        run.run(options, root, row)
        created = set(data.glob("sst_*")) - previous
        require(len(created) == 1, "ambiguous_markers")
        folder = created.pop()
        stamps = [(folder / f"{name}.txt").stat().st_mtime_ns for name in ("begin", "end")]
        row["status"] = "ok"
        return row, stamps
    except (ValueError, OSError, run.psutil.Error, subprocess.SubprocessError, KeyError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and run.NAME.fullmatch(str(exc)) else type(exc).__name__
        row.update(status="error", error=reason)
        print(f"{row['id']} failed ({reason})", file=sys.stderr, flush=True)
        return row, None


def align(pair):
    """Retain offsets relative to this pair only. Never write absolute clocks."""
    first = min((s[0] for _, s in pair if s), default=0)
    rows = []
    for row, stamps in pair:
        if stamps:
            row["begin_s"], row["end_s"] = [(stamp - first) / 1e9 for stamp in stamps]
        rows.append(row)
    return rows


def overlap(rows):
    if any(row["status"] != "ok" for row in rows):
        return None
    require(min(row["begin_s"] for row in rows) == 0, "expected relative window times")
    if any(abs(row["end_s"] - row["begin_s"] - row["seconds"]) > .1 for row in rows):
        return None
    return max(0., min(r["end_s"] for r in rows) - max(r["begin_s"] for r in rows))


def valid_pair(rows):
    common = overlap(rows)
    return common is not None and common >= MIN_OVERLAP * max(r["seconds"] for r in rows)


def plan_for(args):
    return replace(CASE, seconds=42) if getattr(args, "extended", False) else CASE


def measure(args):
    case = plan_for(args)
    require(sys.platform == "linux" and os.geteuid() != 0, "use an unprivileged Linux account")
    import run

    roots = [p.resolve() for p in args.vanilla + args.turbo]
    preflight(roots)
    require(len(set(args.ports)) == 2, "choose two different loopback ports")
    options = {}
    for i, root in enumerate(roots):
        variant = CASE.variants[i // 2]
        opt = run.parse(["--server", f"{variant}={root}", "--out", str(args.out),
                         "--bots", str(CASE.bots[0]), "--scene", CASE.scene, "--cpus", "0,1",
                         "--warmup", str(CASE.warmup), "--seconds", str(case.seconds),
                         "--probe", str(args.probe), "--port", str(args.ports[i % 2])])
        options[variant, i % 2 + 1] = (opt, root)
    args.out.mkdir(exist_ok=True, parents=True)
    records, failed = [], False
    with ThreadPoolExecutor(max_workers=2) as pool:
        for pair in schedule():
            gate = Barrier(2)
            futures = []
            for spec in pair:
                opt, root = options[spec["variant"], spec["lane"]]
                current = dict(spec, scenario_revision=opt.scenario_hash)
                futures.append(pool.submit(launch_one, current, opt, root, gate))
            rows = align([f.result() for f in futures])
            records.extend(rows)
            run.save(args.out / "summary.json", records)
            common = overlap(rows)
            seconds = f"{common:.3f} s" if common is not None else "unavailable"
            print(f"Pair {pair[0]['pair']} {pair[0]['variant']} overlap {seconds}", flush=True)
            failed |= not valid_pair(rows)
    return int(failed)


def passes(row):
    return (row["status"] == "ok" and row["shutdown_hook"] and row["clean_exit"]
            and row["active_bots"] == row["moving_bots"] == row["bots"]
            and row["actual_hz"] >= .98 * row["target_hz"]
            and row["thread_p99_ms"] <= 1000 / row["target_hz"] and row["over_250ms"] == 0
            and (row["variant"] == "vanilla" or row["queue_end"] == row["dropped"] == 0))


def paired_metrics(rows):
    return [min(r["actual_hz"] for r in rows), fmean(r["thread_avg_ms"] for r in rows),
            max(r["thread_p99_ms"] for r in rows), sum(r["process_pct"] for r in rows),
            max(r["rss_peak_mib"] for r in rows)]


def render(pairs, case=CASE):
    extended = case.seconds != CASE.seconds
    folder = "results/density-42" if extended else "results/density"
    option = " --extended" if extended else ""
    lines = [
        f"# Two servers on the same CPU allocation · {case.seconds} s", "",
        ("The first series had a delayed startup. This follow-up keeps every other setting "
         "and extends both measurement windows. [Initial results](DENSITY.md)."
         if extended else "The release campaign recorded a delayed start in the last pair of this series. "
         "The [longer repeat](DENSITY_42.md) keeps both sets of results separate."), "",
        "Each pair ran two independent Linux SRCDS processes on the **same two logical CPUs** "
        "(0 and 1). They shared the WSL2 guest described in [Benchmarks](../BENCHMARKS.md). "
        "Both ran Vanilla or both ran Turbo on Balanced settings, with one worker per Turbo server. "
        "The operating system could schedule other work on the same CPUs.", "",
        "Each process used Sandbox on `gm_construct`, 64 server bots, 48 moving drums and 16 GLua "
        "query batches per tick. A neutral probe measured the game thread. "
        f"The [mixed scene](../bench/README.md#workloads) used six seconds of warm-up and a {case.seconds} s "
        "measurement per server. Each pair used fresh processes. Three rounds alternated which build ran first.", "",
        "## Pair results", "",
        "| Pair | Round | Servers | Shared time (s) | Trial checks |",
        "|---|---|---|---:|---|",
    ]
    stats = {key: [] for key in LABEL}
    for rows in pairs:
        row = rows[0]
        common = overlap(rows)
        seconds = f"{common:.3f}" if common is not None else "—"
        if valid_pair(rows):
            stats[row["variant"]].append(paired_metrics(rows))
            verdict = "Pass" if all(map(passes, rows)) else "Miss"
        else:
            verdict = "Insufficient overlap" if common is not None else "Unavailable"
        lines.append(f"| {row['pair']} | {row['round']} | {LABEL[row['variant']]} | {seconds} | {verdict} |")
    lines += [
        "", "Each trial requires both servers to finish cleanly, record input and movement for every bot, "
        "maintain at least 98% of the 66.67 Hz target, keep P99 thread CPU within 15 ms and have no tick "
        "interval above 250 ms. Turbo must finish with zero outstanding or dropped jobs. "
        "A missed performance target stays in the comparison.", "",
        "The harness reads the modification times of its start and end markers on the same Linux filesystem. "
        "It checks each span against the server's elapsed time within 100 ms. The shared interval must cover "
        "at least 90% of the longer measurement. Metrics cover each full window, including any unmatched edges. "
        "Scheduling and file timestamp resolution limit the precision of the overlap estimate.", "",
    ]
    if all(len(values) == CASE.repeat for values in stats.values()):
        lines += [
            "## Median across three pairs", "",
            "| Servers | Lower Hz | Mean thread CPU (ms) | Higher P99 CPU (ms) | Sum process CPU (%) | Larger RSS peak (MiB) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        medians = {}
        for key, values in stats.items():
            medians[key] = list(map(median, zip(*values)))
            hz, avg, tail, cpu, ram = medians[key]
            lines.append(f"| {LABEL[key]} | {hz:.2f} | {avg:.3f} | {tail:.3f} | {cpu:.1f} | {ram:.1f} |")
        lines += ["", "First combine the two servers in each pair, then take the median across rounds. "
                  "The thread mean gives both servers equal weight. The tail uses the larger of the two "
                  "per-server P99 values. Process CPU is the sum of sampled means, where 100% equals "
                  "one logical CPU. Peak RSS is the larger individual sampled peak.", ""]
        base, turbo = medians["vanilla"], medians["turbo"]
        if base[1] > 0 and base[3] > 0:
            lines += [f"With these two servers, Turbo changed median mean thread CPU by "
                      f"**{100 * (turbo[1] / base[1] - 1):+.1f}%** and summed process CPU by "
                      f"**{100 * (turbo[3] / base[3] - 1):+.1f}%** relative to Vanilla.", ""]
    else:
        lines += ["At least one pair lacks comparable windows. No aggregate comparison is reported.", ""]
    lines += [
        "This test cannot establish a change in hosting capacity. It checks one allocation and a fixed "
        "pair of instances. A capacity study would increase the instance count until a sustained limit, "
        "repeat the boundary and include real client traffic.", "",
        "## All processes", "",
        "| Pair | Server | Moving bots | Hz | Mean CPU (ms) | P99 CPU (ms) | Process CPU (%) | Peak RSS (MiB) | Exit and hook |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for rows in pairs:
        for row in rows:
            start = f"| {row['pair']} | {LABEL[row['variant']]} {row['lane']} |"
            if row["status"] == "ok":
                lines.append(start + f" {row['moving_bots']} | {row['actual_hz']:.2f} | {row['thread_avg_ms']:.3f} | "
                             f"{row['thread_p99_ms']:.3f} | {row['process_pct']:.1f} | {row['rss_peak_mib']:.1f} | "
                             f"{'Yes' if row['clean_exit'] and row['shutdown_hook'] else 'No'} |")
            else:
                lines.append(start + f" — | — | — | — | — | — | Error (`{row['error']}`) |")
    lines += [
        "", f"[Summary]({folder}/summary.json) · [Per-tick and host measurements]({folder})", "",
        "## Repeat the experiment", "",
        "Prepare four separate installations using the [benchmark guide](../bench/README.md). "
        "Use an unprivileged Linux account and two free loopback ports. "
        "The report generator targets the [recorded release environment](MEASUREMENTS.md).", "",
        "```sh",
        "python3 -B bench/density.py measure --vanilla lab/vanilla lab/vanilla2 --turbo lab/turbo lab/turbo2 "
        f"--probe gmsv_sstprobe_linux64.dll --out {folder}{option}",
        f"python3 -B bench/density.py report --input {folder} --output rebuilt{option}",
        "```", "",
        f"To audit the published data offline, use `--input docs/{folder}{option}`. The report generator "
        "verifies the plan, replays timing and process statistics from the traces and checks the release "
        "versions before writing the report. The command returns 1 after writing if a pair failed the overlap check.", "",
    ]
    return "\n".join(lines)


def report(args):
    case = plan_for(args)
    records = json.loads((args.input / "summary.json").read_text(encoding="utf-8-sig"))
    plan = list(schedule())
    require(isinstance(records, list) and len(records) == 2 * len(plan), "incomplete pair log")
    files, pairs = {}, []
    for i, expected in enumerate(plan):
        pair = []
        for spec, raw in zip(expected, records[2*i:2*i+2]):
            row = validate(args.input, case, spec, raw, files)
            if row["status"] == "ok":
                row["begin_s"], row["end_s"] = number(raw["begin_s"]), number(raw["end_s"])
            pair.append(row)
        pairs.append(pair)
    files["summary.json"] = encode([row for pair in pairs for row in pair], indent=2)
    content = render(pairs, case).encode("utf-8")
    extended = case.seconds != CASE.seconds
    folder = args.output / ("results/density-42" if extended else "results/density")
    folder.mkdir(parents=True, exist_ok=True)
    for filename, data in files.items():
        (folder / filename).write_bytes(data)
    (args.output / ("DENSITY_42.md" if extended else "DENSITY.md")).write_bytes(content)
    count = sum(valid_pair(rows) for rows in pairs)
    print(f"{count}/{len(pairs)} pairs with comparable windows")
    return int(count != len(pairs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    live = sub.add_parser("measure", help="Launch two isolated servers at a time on Linux")
    for name in CASE.variants:
        live.add_argument("--" + name, nargs=2, type=Path, required=True, metavar=("ROOT1", "ROOT2"))
    live.add_argument("--probe", type=Path, required=True)
    live.add_argument("--ports", nargs=2, type=int, default=[27971, 27981])
    live.add_argument("--out", type=Path, required=True)
    offline = sub.add_parser("report", help="Rebuild the release report and sanitized traces")
    offline.add_argument("--input", type=Path, required=True)
    offline.add_argument("--output", type=Path, required=True)
    for command in (live, offline):
        command.add_argument("--extended", action="store_true", help="Use a 42-second measurement window")
    args = parser.parse_args()
    try:
        return measure(args) if args.command == "measure" else report(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
