"""Validate and render the Windows x86-64 three-way comparison."""
import argparse
import json
import math
from pathlib import Path
from statistics import fmean, median

import charts
from publish import Case, TICKS, check, encode, pack, read_trace, require, table

CASE = Case((64,), 12, 4, 5)
TIMER = Case((64,), 12, 4, 5, variants=("turbo", "turbo_off"))
COLUMNS = """startup_s process_pct rss_peak_mib moving_bots target_hz live_bots active_bots sample_count
props slots seconds actual_hz interval_p50_ms interval_p95_ms interval_p99_ms interval_p999_ms
interval_max_ms interval_avg_ms over_50ms over_100ms over_250ms thread_avg_ms thread_pct
tick_cycles_p99 tick_cycles_avg shutdown_limit_s shutdown_elapsed_s""".split()


def collect(source, case):
    raw = json.loads((source / "summary.json").read_text(encoding="utf-8-sig"))
    expected = list(case.launches())
    require(len(raw) == len(expected), "Incomplete three-way series")
    records, files = [], {}
    for original, planned in zip(raw, expected):
        planned["platform"] = "win32"  # Python's sys.platform, regardless of process bitness
        check(original, planned)
        success = original["status"] == "ok"
        require(original["status"] in ("ok", "error"), "Invalid run status")
        row = dict(planned, status=original["status"])
        for key in COLUMNS:
            if key in original:
                value = original[key]
                require(type(value) in (int, float) and math.isfinite(value), "Invalid counter")
                row[key] = value
        for key in ("shutdown_hook", "quit_delivered", "clean_exit", "shutdown_timeout"):
            if key in original:
                require(type(original[key]) is bool, "Invalid state")
                row[key] = original[key]
        if not success:
            row["error"] = original["error"] if original.get("error") in {
                "unclean_exit", "missing_holylib", "missing_turbo", "unexpected_exit", "timeout_startup",
                "server_lua_error", "affinity_failed", "wrong_bot_count", "tick_gap",
                "stale_telemetry", "wrong_telemetry", "missing_precision"} else "other"
            if row["error"] != "unclean_exit":
                records.append(row)
                continue
            require(type(original["exit_code"]) is int, "Missing exit code")
            row["exit_code"] = original["exit_code"]
        variant = row["variant"]
        environment = dict(game_branch="x86-64", game_version="261211", slots=128, live_bots=64,
                           active_bots=64, props=0, holy_version="0.8" if variant == "holy_nofs" else "",
                           turbo_version="1.0.0" if variant.startswith("turbo") else "", shutdown_limit_s=60,
                           clean_exit=success, quit_delivered=True, shutdown_hook=True)
        if success:
            environment.update(exit_code=0)
        if variant.startswith("turbo"):
            environment.update(worker_count=2, dropped=0, queue_end=0)
        if case == TIMER and success:
            environment.update(precision=variant == "turbo")
        check(original, environment)
        row.update(environment)
        filename = planned["id"] + ".csv"
        raw_samples = read_trace(source, filename)
        samples, clean = table(raw_samples, TICKS)
        wall = samples["interval_ms"]
        require(len(wall) == row["sample_count"] and 11.99 <= sum(wall)/1000 < 14.01, "Unexpected duration")
        require(min(samples["cycles"]) >= 0 and min(samples["thread_ms"]) >= 0 and min(wall) > 0,
                "Missing timing samples")
        p99 = lambda a: sorted(a)[math.ceil(.99*len(a))-1]
        counters = dict(actual_hz=1000/fmean(wall), interval_p99_ms=p99(wall),
                        interval_avg_ms=fmean(wall), thread_avg_ms=fmean(samples["thread_ms"]),
                        tick_cycles_p99=p99(samples["cycles"]), tick_cycles_avg=fmean(samples["cycles"]),
                        over_50ms=sum(d > 50 for d in wall), over_100ms=sum(d > 100 for d in wall),
                        over_250ms=sum(d > 250 for d in wall), interval_max_ms=max(wall))
        require(all(abs(row[k]-v) < .00002 for k, v in counters.items()), "Trace mismatch")
        files[filename + ".gz"] = pack(clean)
        records.append(row)
    files["summary.json"] = encode(records, indent=2)
    return records, files


def report(source, dest, timer=False, confirmation=False):
    case = TIMER if timer else CASE
    label = "timer" if timer else "win3"
    slug = "timer" if timer else "windows3"
    name_md = "TIMER.md" if timer else "WINDOWS_THREE.md"
    if confirmation:
        require(timer, "Confirmation requires the timer experiment")
        label = slug = "timer-repeat"
        name_md = "TIMER_REPEAT.md"
    rows, files = collect(source, case)
    series = {v: [r for r in rows if r["variant"] == v and r["status"] == "ok"] for v in case.variants}
    failed = len(rows) - sum(map(len, series.values()))
    title = "Windows timer on and off" if timer else "Three Windows dedicated servers compared"
    if confirmation:
        title += " · follow-up"
    intro = (
        "SRCDS Turbo 1.0.0 ran in both cases. Two installations differed only in the Balanced "
        "setting `precision`. A fresh telemetry snapshot after each clean exit confirmed whether the runtime "
        "successfully requested a 1 ms timer period." if timer else
        "HolyLib 0.8 used `-holylib_enable_filesystem 0`. Turbo 1.0.0 used Balanced defaults. "
        "See [compatibility notes](HOLYLIB_COMPARISON.md)."
    )
    lines = [
        "# " + title, "",
        "One server at a time on Windows 11, x86-64 branch 27328237, game 261211. Sandbox on "
        "gm_construct, all 20 logical processors available, 64 server bots, 128 slots and the same "
        "counter probe. Five launches per configuration with a rotating start order, 4 seconds of warm-up "
        "and 12 seconds of measurement. " + intro, "",
        "The P99 column measures **wall time between ticks**, including waiting. Windows CPU time "
        "is quantized and is shown as a mean only. Cycle counts also depend on clock frequency. "
        "A lower P99 interval describes cadence and cannot establish an equivalent reduction in work.", "",
        "| Server | OK | Min. moved | Hz | P99 interval, ms | Mean CPU, ms | Mean cycles, M | RSS peak, MiB |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in series.items():
        display = charts.NAMES[name] if not timer else ("On" if name == "turbo" else "Off")
        prefix = f"| {display} | {len(group)}/5 | "
        if not group:
            lines.append(prefix + "— | — | — | — | — | — |")
            continue
        stats = [median(r[k] for r in group) for k in
                 ("actual_hz", "interval_p99_ms", "thread_avg_ms", "tick_cycles_avg", "rss_peak_mib")]
        stats[3] /= 1e6
        lines.append(prefix + str(min(r["moving_bots"] for r in group)) + " | "
                     + " | ".join(f"{v:.3f}" for v in stats) + " |")
    lines += ["", "Except for counts and minimum movement, the values are medians of successful launches.", ""]
    if timer:
        lines += ["The timer request can increase wakeups and power use. Neither was measured here. "
                  "Windows may schedule a background process differently on another machine. "
                  "The requested game tickrate is unchanged.", ""]
        if confirmation:
            lines += ["This repeats the [original experiment](TIMER.md) on the same installations after a "
                      "long interval and a separate exit timeout. Both series retain every launch.", ""]
        else:
            lines += ["See the [follow-up on the same installations](TIMER_REPEAT.md) and the "
                      "[shutdown investigation](SHUTDOWN.md).", ""]
        if all(len(g) == 5 for g in series.values()):
            on, off = series["turbo"], series["turbo_off"]
            deltas = [a["interval_p99_ms"] - b["interval_p99_ms"] for a, b in zip(on, off)]
            lines += [f"Paired change in P99 interval, on minus off, in milliseconds by round "
                      + " / ".join(f"{d:+.3f}" for d in deltas) + f". Median {median(deltas):+.3f} ms.", ""]
    else:
        lines += ["The native Windows timer request, scheduling and the rest of the runtime all contribute. "
                  "A [separate controlled test](TIMER.md) isolated the timer setting.", ""]
    values = {(("timer on" if name == "turbo" else "timer off") if timer else name, 0):
              [r["interval_p99_ms"] for r in group] for name, group in series.items() if group}
    if values:
        svg = charts.chart("Time between ticks at P99", "ms", "Includes wait time · lower is better",
                           "Windows x64 · 64 bots · Sandbox · gm_construct · 12 s · 4 s warm-up",
                           values, "", {0: "64 bots"}, failed)
        plot = dest / f"assets/bench/{slug}/interval-p99-ms.svg"
        plot.parent.mkdir(parents=True, exist_ok=True)
        plot.write_bytes(svg.encode())
        lines += [f"![P99 interval](assets/bench/{slug}/interval-p99-ms.svg)", ""]
    lines += ["## Individual trials", "",
              "The maximum includes waits. An exit timeout excludes the run from the medians above. "
              "Its measured interval trace is still available.", "",
              "| Run | Status | Hz | P99, ms | Maximum, ms | Gaps >50 / 100 / 250 ms | Exit wait, s |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for r in rows:
        status = r.get("error", "ok")
        if "interval_max_ms" not in r:
            lines.append(f"| {r['id']} | {status} | — | — | — | — | — |")
            continue
        gaps = " / ".join(str(r[f"over_{limit}ms"]) for limit in (50, 100, 250))
        lines.append(f"| {r['id']} | {status} | {r['actual_hz']:.3f} | {r['interval_p99_ms']:.3f} | "
                     f"{r['interval_max_ms']:.3f} | {gaps} | {r['shutdown_elapsed_s']:.3f} |")
    setup = ("Prepare [two disposable copies](../bench/README.md) with the same release. "
             'Keep all defaults except for `"precision": false` on the second copy.'
             if timer else "Prepare [three disposable copies](../bench/README.md) with the same addons and settings.")
    servers = ("--server turbo=lab/turbo --server turbo_off=lab/off --record-precision" if timer else
               "--server vanilla=lab/vanilla --server holy_nofs=lab/holy --server turbo=lab/turbo")
    option = " --timer" if timer else ""
    if confirmation:
        option += " --confirmation"
        setup = "Repeat the [initial run](TIMER.md) on the same two installations."
    lines += ["", "## Reproduce", "", setup + " Run on Windows from the repository root.", "", "```powershell",
              f"python bench/run.py {servers} --out results/{label} --probe gmsv_sstprobe_win64.dll "
              "--bots 64 --scene game --seconds 12 --warmup 4 --repeat 5 --cpus all "
              "--continue-on-error --shutdown-timeout 60 --startup-timeout 40",
              f"python bench/windows_three.py --input results/{label} --output rebuilt{option}", "```", "",
              f"[Run index](results/{label}/summary.json) · [Tick traces](results/{label}/) · "
              "[Processor assignments](WINDOWS.md) · [Shutdown follow-up](SHUTDOWN.md)", ""]
    folder = dest / "results" / label
    folder.mkdir(parents=True, exist_ok=True)
    for file, data in files.items():
        (folder / file).write_bytes(data)
    (dest / name_md).write_bytes("\n".join(lines).encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--timer", action="store_true", help="Use the separate timer experiment")
    cli.add_argument("--confirmation", action="store_true", help="Use the timer follow-up")
    opts = cli.parse_args()
    report(opts.input, opts.output, opts.timer, opts.confirmation)
