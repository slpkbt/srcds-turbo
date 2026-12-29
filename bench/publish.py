"""Validate and package the Linux release benchmark. Requires only Python 3.10+."""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import gzip
import io
import json
import math
from pathlib import Path
import re
from statistics import fmean, median

import charts


# Pin the recorded experiment. A directory with an older pilot or a replacement
# workload must not silently contribute observations to this release.
RELEASE = "1.0.0"
REVISION = "1383ca005c7d"
JOB_REVISION = "7e7e70859a55"
FIXTURES = {"spatial": "4039328146", "checksum": "1247584558"}
STANDARD = ("vanilla", "holy_nofs", "turbo")
JOBS = ("vanilla", "turbo")
LOADS = (0, 8, 16, 24, 32, 48, 64, 80, 96, 100, 128)
MASKS = (1, 2, 4, 6, 8, 20)


@dataclass(frozen=True)
class Case:
    bots: tuple[int, ...]
    seconds: int
    warmup: int
    repeat: int
    scene: str = "game"
    variants: tuple[str, ...] = STANDARD
    mode: str = "sandbox"
    change: str = ""
    cpus: int = 20

    def launches(self):
        i = 0
        for n in range(self.repeat):
            start = n % len(self.variants)
            for bots in self.bots:
                for build in self.variants[start:] + self.variants[:start]:
                    i += 1
                    yield dict(id=f"{i:04d}-{build}-{bots}", round=n + 1, variant=build, bots=bots,
                               mode=self.mode, map="gm_construct", platform="linux", scene=self.scene,
                               scenario_revision=JOB_REVISION if self.scene in FIXTURES else REVISION,
                               cpus=list(range(self.cpus)), warmup_s=self.warmup, seed=2718,
                               change_map=self.change, probe=True)


CASES = {
    "matrix": Case(LOADS, 12, 4, 1),
    "capacity": Case((80, 100), 18, 5, 5),
    "boundary": Case((128,), 30, 7, 5),
    "mixed": Case((64,), 20, 5, 5, "mixed"),
    "darkrp": Case((96,), 16, 5, 5, mode="darkrp"),
    "physics": Case((32,), 12, 4, 3, "physics"),
    "lua": Case((32,), 14, 4, 5, "lua"),
    "cluster": Case((80,), 14, 5, 1, "cluster"),
    "change": Case((8,), 6, 3, 3, change="gm_flatgrass"),
    "overhead": Case((0,), 12, 4, 5, variants=("vanilla", "turbo_safe", "turbo")),
    **{f"scale{n}": Case((96,), 12, 4, 1, cpus=n) for n in MASKS},
    "together": Case((32,), 9, 4, 1, "mixed", ("both_nofs",)),
    "spatial": Case((16,), 10, 4, 5, "spatial", JOBS),
    "checksum": Case((16,), 10, 4, 5, "checksum", JOBS),
}

TICKS = ("tick,interval_ms,thread_ms,cycles,lua_work_ms,awake,physics_ms,"
         "tick_then_think_ms,think_then_tick_ms,bot_span_ms")
REQUESTS = "job,fixture,request_ms,native_ms,worker_ms,response_ms,verify_ms"
ERRORS = set("""
affinity_failed bot_creation_failed bot_lost fixture_mismatch human_connected inactive_physics
incomplete_run insufficient_floor_space insufficient_slots invalid_intervals invalid_job_measurement
invalid_thread_counter job_drain_timeout job_expired job_cancelled job_not_accepted job_sequence job_worker
missing_holylib missing_job_result missing_jobs missing_probe missing_samples missing_turbo
physics_lost physics_unavailable probe_counter_reset prop_creation_failed prop_lost rss_limit
scenario_error server_lua_error sustained_stall tick_gap timeout_begin timeout_changed timeout_changing
timeout_end timeout_ready timeout_startup unclean_exit undrained_warmup unexpected_exit
unexpected_holylib unexpected_turbo worker_backlog wrong_bot_count wrong_environment
wrong_job_result wrong_map_or_mode wrong_second_map
""".split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(record, expected):
    for key, value in expected.items():
        actual = record.get(key)
        require(type(actual) is type(value) and actual == value, f"unexpected {key}")
        if isinstance(value, list):
            require(all(type(n) is int for n in actual), f"invalid {key}")


def number(x):
    require(type(x) in (float, int) and 0 <= x < 10**10, "invalid numeric field")
    return x


def numbers(record, names):
    return {key: number(record[key]) for key in names.split()}


def encode(data, indent=None):
    return (json.dumps(data, indent=indent, sort_keys=True, allow_nan=False) + "\n").encode("ascii")


def pack(data):
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, filename="", mode="wb", compresslevel=6, mtime=0) as stream:
        stream.write(data)
    return buffer.getvalue()


def read_trace(directory, name):
    raw, packed = directory / name, directory / (name + ".gz")
    require(raw.is_file() != packed.is_file(), f"expected one copy of {name}")
    return raw.read_bytes() if raw.is_file() else gzip.decompress(packed.read_bytes())


def table(data, header):
    # scenario.lua writes a fixed-width schema with no CSV quoting. Accept only
    # its numeric grammar so an extra column or a quoted string cannot escape.
    lines = data.decode("ascii").replace("\r\n", "\n").splitlines()
    require(len(lines) > 1 and lines[0] == header, "invalid CSV header")
    names = header.split(",")
    pattern = re.compile(r"-?\d{1,8}(?:\.\d{1,6})?")
    records = []
    for line in lines[1:]:
        fields = line.split(",")
        require(len(fields) == len(names) and all(pattern.fullmatch(x) for x in fields), "invalid CSV row")
        records.append(list(map(float, fields)))
    return dict(zip(names, zip(*records))), ("\n".join(lines) + "\n").encode("ascii")


def describe(metrics, key, values):
    ordered = sorted(values)
    require(ordered and ordered[0] >= 0, f"invalid {key} counter")
    for label, q in (("p50", .5), ("p95", .95), ("p99", .99), ("p999", .999), ("max", 1)):
        metrics[f"{key}_{label}_ms"] = ordered[math.ceil(q * len(ordered)) - 1]
    metrics[f"{key}_avg_ms"] = round(fmean(values), 6)


def tick_metrics(data, row, case):
    wall, cpu, ticks = data["interval_ms"], data["thread_ms"], data["tick"]
    n = len(wall)
    require(ticks[0].is_integer() and all(t == ticks[0] + i for i, t in enumerate(ticks)), "tick gap")
    require(min(wall) > 0 and abs(math.fsum(wall) / 1000 - row["seconds"]) <= .005, "invalid duration")
    if case.scene in FIXTURES:
        require(n == round(case.seconds * row["target_hz"]), "wrong job window")
    else:
        require(case.seconds <= row["seconds"] < case.seconds + wall[-1] / 1000 + .00001, "wrong window")
    budget = 1000 / row["target_hz"]
    metrics = dict(sample_count=n, actual_hz=round(1000 / fmean(wall), 5),
                   thread_pct=round(100 * math.fsum(cpu) / math.fsum(wall), 4),
                   thread_over_budget=sum(v > budget for v in cpu),
                   interval_over_budget=sum(v > budget for v in wall),
                   interval_over_1_5x=sum(v > 1.5 * budget for v in wall))
    metrics["interval_over_1_5x_pct"] = round(100 * metrics["interval_over_1_5x"] / n, 4)
    for limit in (50, 100, 250):
        metrics[f"over_{limit}ms"] = sum(v > limit for v in wall)
    describe(metrics, "interval", wall)
    describe(metrics, "thread", cpu)
    for key in ("physics", "bot_span", "think_then_tick", "tick_then_think"):
        values = [v for v in data[key + "_ms"] if v >= 0]
        if values:
            metrics[key + "_samples"] = len(values)
            describe(metrics, key, values)
    if case.scene in ("lua", "mixed"):
        describe(metrics, "lua_work", data["lua_work_ms"])
    return metrics


def job_metrics(data, row):
    n = len(data["job"])
    require(n == 2 * row["sample_count"], "missing jobs")
    for i, (job, fixture) in enumerate(zip(data["job"], data["fixture"])):
        require(job == i + 1 and fixture == i % 8 + 1, "invalid job order")
    require(all(a <= b for a, b in zip(data["request_ms"], data["response_ms"])), "invalid job latency")
    metrics = dict(jobs=n, jobs_per_s=round(n / (row["seconds"] + row["drain_ms"] / 1000), 3))
    for key in ("request", "response", "verify"):
        describe(metrics, key, data[key + "_ms"])
    if row["execution"] == "worker":
        require(row["worker_count"] and not row["queue_end"] and not row["dropped"], "worker backlog")
        require(all(a <= b for a, b in zip(data["worker_ms"], data["native_ms"])), "invalid worker latency")
        for key in ("native", "worker"):
            describe(metrics, key, data[key + "_ms"])
    return metrics


def host_metrics(data):
    samples = []
    for record in json.loads(data):
        sample = numbers(record, "seconds process_pct rss_mib")
        cpus = record["host_cpu_pct"]
        require(isinstance(cpus, list) and len(cpus) == 20 and all(number(n) <= 100 for n in cpus),
                "invalid host CPU series")
        sample["host_cpu_pct"] = cpus
        samples.append(sample)
    require(samples, "missing host samples")
    metrics = {key: round(fmean(s[key] for s in samples), 3) for key in ("process_pct", "rss_mib")}
    metrics["rss_peak_mib"] = max(s["rss_mib"] for s in samples)
    return metrics, encode(samples)


def validate(directory, case, expected, record, files):
    """Rebuild the public record from known fields and independent trace statistics."""
    check(record, expected)
    out = dict(expected)
    if record["status"] == "error":
        error = record.get("error")
        out.update(status="error", error=error if error in ERRORS else "other")
        for key in ("clean_exit", "shutdown_hook", "quit_delivered", "shutdown_timeout"):
            if type(record.get(key)) is bool:
                out[key] = record[key]
        return out

    variant = expected["variant"]
    turbo = variant in ("turbo", "turbo_safe", "both_nofs", "turbo_noguard")
    holy = variant in ("holy_nofs", "both_nofs")
    config = dict(status="ok", clean_exit=True, quit_delivered=True, exit_code=0,
                  turbo_version=RELEASE if turbo else "", holy_version="0.8" if holy else "",
                  game_version="261211", game_branch="x86-64", lua_version="LuaJIT 2.1.0-beta3",
                  slots=128, active_bots=expected["bots"], live_bots=expected["bots"],
                  props=48 if case.scene in ("mixed", "physics") else 0)
    if case.scene in FIXTURES:
        config["fixture_crc"] = FIXTURES[case.scene]
        config["execution"] = "worker" if turbo else ("lua_scan" if case.scene == "spatial" else "util_crc")
    check(record, config)
    out.update(config)
    require(type(record["shutdown_hook"]) is bool, "missing shutdown marker state")
    out["shutdown_hook"] = record["shutdown_hook"]
    out.update(numbers(record, "startup_s seconds target_hz moving_bots use_requests awake_peak entities "
                               "lua_work_sum heap_start_kib heap_end_kib"))
    require(abs(out["target_hz"] - 1000 / 15) < .00001, "unexpected tick rate")
    require(out["moving_bots"] <= out["bots"] and (not out["props"] or out["awake_peak"]), "invalid activity")
    if turbo:
        workers = 0 if variant == "turbo_safe" else min(2, case.cpus - 1)
        check(record, {"worker_count": workers})
        out.update(numbers(record, "worker_count queue_end queue_peak queue_samples dropped"))
    if case.change:
        out.update(numbers(record, "map_change_s"))

    name = expected["id"]
    ticks, clean = table(read_trace(directory, name + ".csv"), TICKS)
    metrics = tick_metrics(ticks, out, case)
    if turbo:
        require(out["queue_samples"] == math.ceil(metrics["sample_count"] / 67) + 1
                and out["queue_end"] <= out["queue_peak"], "invalid queue sampling")
    files[name + ".csv.gz"] = pack(clean)
    host, clean = host_metrics(read_trace(directory, name + ".host.json"))
    files[name + ".host.json.gz"] = pack(clean)
    metrics.update(host)
    if case.scene in FIXTURES:
        out.update(numbers(record, "drain_ms pending_peak"))
        jobs, clean = table(read_trace(directory, name + ".jobs.csv"), REQUESTS)
        files[name + ".jobs.csv.gz"] = pack(clean)
        metrics.update(job_metrics(jobs, {**out, **metrics}))
    for key, value in metrics.items():
        require(math.isclose(number(record[key]), value, rel_tol=0, abs_tol=1e-8), f"trace mismatch for {key}")
    out.update(metrics)
    return out


def collect(root, case):
    records = json.loads((root / "summary.json").read_text(encoding="utf-8-sig"))
    planned = list(case.launches())
    require(isinstance(records, list) and len(records) == len(planned), f"{root.name}: incomplete series")
    rows, files = [], {}
    for expected, record in zip(planned, records):
        try:
            rows.append(validate(root, case, expected, record, files))
        except (ValueError, KeyError, TypeError, OSError) as error:
            raise ValueError(f"{root.name}/{expected['id']}: {error}") from error
    files["summary.json"] = encode(rows, indent=2)
    return rows, files


NAMES = {**charts.NAMES, "turbo_safe": "Turbo Safe"}
SECTIONS = {
    "matrix": ("Sandbox bot sweep",
               "One launch per build at each load. The cadence check identifies candidates for repeat testing.",
               "thread_avg_ms actual_hz thread_p99_ms interval_p99_ms thread_pct rss_peak_mib load"),
    "capacity": ("Sandbox at 80 and 100 bots",
                 "These repeated measurements test two loads below the slot limit.",
                 "thread_avg_ms thread_p99_ms actual_hz"),
    "boundary": ("Sandbox at the slot limit",
                 "These longer runs test the full criterion at 128 bots. Loads above 128 were untested.",
                 "thread_p99_ms thread_avg_ms startup_s"),
    "mixed": ("Mixed load",
              "Each tick combines 48 physics fixtures with 16 batches of GLua queries.",
              "thread_avg_ms physics_avg_ms lua_work_avg_ms"),
    "darkrp": ("DarkRP movement",
               "Bots run the regular movement script in DarkRP. This excludes custom roleplay addons and player economies.",
               "thread_avg_ms thread_p99_ms"),
    "physics": ("Physics fixtures",
                "The harness periodically lifts 48 metal drums. Physics time comes from the engine’s last simulation report.",
                "physics_avg_ms thread_p99_ms"),
    "lua": ("GLua queries",
            "The timed loop runs 16 batches of proximity, class and player queries per tick. "
            "The same calls run on each build.",
            "lua_work_avg_ms thread_avg_ms"),
    "cluster": ("Clustered spawns",
                "The initial spacing falls from 128 to 45 units. Bots can move apart after spawning.",
                "bot_span_p99_ms thread_avg_ms"),
    "change": ("Map change",
               "After the tick window, the server changes from `gm_construct` to `gm_flatgrass`. "
               "Timing ends at the destination’s InitPostEntity marker.",
               "map_change_s startup_s"),
    "overhead": ("Empty server overhead",
                 "Hibernation thinking stays enabled. Safe disables workers and query wrappers. "
                 "The differences include the addon, its configuration and run-to-run noise.",
                 "thread_avg_ms rss_peak_mib"),
    "scaling": ("Processor allocation",
                "Each affinity mask contains the first N logical CPUs available to the Linux guest. "
                "This varies scheduler placement and the automatic worker limit. "
                "The host chooses physical cores, SMT siblings and P/E placement. "
                "Ordinary movement submits no synthetic jobs.",
                "thread_avg_ms thread_p99_ms actual_hz"),
    "together": ("Compatibility check",
                 "One launch combines Turbo and HolyLib with HolyLib’s filesystem module disabled. "
                 "This checks coexistence in the mixed scene.",
                 "thread_avg_ms"),
    "spatial": ("Synthetic spatial queries",
                "Each call returns counts and nearest indices for 128 spheres over 1,024 points. "
                "Vanilla scans the arrays in Lua. Turbo submits a snapshot to a worker.",
                "request_avg_ms response_avg_ms thread_avg_ms"),
    "checksum": ("Synthetic checksums",
                 "Each call computes a CRC for a 64 KiB payload. Vanilla calls `util.CRC` directly. "
                 "Turbo copies the payload to a worker.",
                 "request_avg_ms response_avg_ms thread_avg_ms"),
}


def plot(group, metric, case, rows):
    """Reuse the benchmark SVG renderer, keeping the series boundary explicit."""
    scaling = group == "scaling"
    title, unit, factor, note = charts.METRICS[metric]
    if scaling:
        title = charts.AFFINITY[metric]
    valid = [r for r in rows if r["status"] == "ok"]
    if not valid:
        return None
    parts = ["Linux (WSL2)", "DarkRP" if case.mode == "darkrp" else "Sandbox", "gm_construct"]
    if case.change:
        parts[-1] += " → " + case.change
    if case.scene != "game":
        parts.append(case.scene + (" · 48 props" if case.scene in ("physics", "mixed") else ""))
    parts += [f"{case.seconds} s", f"{case.warmup} s warm-up", f"{valid[0]['target_hz']:.2f} Hz target",
              f"{case.bots[0]} bots" if scaling else f"{case.cpus} vCPUs"]
    if metric == "load":
        values = charts.cadence(rows)
        labels, axis = {0: "highest passing load"}, ""
    else:
        values, labels = defaultdict(list), {}
        axis = "Logical CPUs" if scaling else "Bots"
        for row in valid:
            if metric in row:
                x = len(row["cpus"]) if scaling else row["bots"]
                variant = "Turbo Safe" if row["variant"] == "turbo_safe" else row["variant"]
                values[variant, x].append(row[metric] * factor)
                labels[x] = str(x)
    return charts.chart(title, unit, note, " · ".join(parts), values, axis, labels,
                        len(rows) - len(valid), metric != "load")


def values(rows, key, build=None):
    return [r[key] for r in rows if r["status"] == "ok" and key in r
            and (build is None or r["variant"] == build)]


def spread(series, places=3):
    if not series:
        return "—"
    mid = f"{median(series):.{places}f}"
    if len(series) == 1:
        return mid
    return mid + f"<br>{min(series):.{places}f}–{max(series):.{places}f}"


def comparison(results):
    lines = [
        "## Direct comparisons", "",
        "Each cell is the median across completed launches. The last column compares Turbo with Vanilla. "
        "Positive percentages mean Turbo took longer. Small differences may be noise.", "",
        "| Test | Measure | Vanilla | HolyLib (FS off) | Turbo | Turbo vs Vanilla |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for group, label, field in (
        ("boundary", "Mean CPU, ms", "thread_avg_ms"),
        ("boundary", "P99 CPU, ms", "thread_p99_ms"),
        ("boundary", "Startup, s", "startup_s"),
        ("mixed", "Mean CPU, ms", "thread_avg_ms"),
        ("darkrp", "Mean CPU, ms", "thread_avg_ms"),
        ("physics", "Physics, ms", "physics_avg_ms"),
        ("lua", "Query loop, ms", "lua_work_avg_ms"),
        ("change", "Map change, s", "map_change_s"),
    ):
        cells = [values(results[group], field, variant) for variant in STANDARD]
        base, holy, turbo = [median(v) if v else None for v in cells]
        delta = f"{(turbo / base - 1) * 100:+.2f}%" if base and turbo is not None else "—"
        numbers = " | ".join(f"{n:.4f}" if n is not None else "—" for n in (base, holy, turbo))
        lines.append(f"| {SECTIONS[group][0]} | {label} | {numbers} | {delta} |")
    return lines + [""]


def observations(group, case, rows):
    scaling = group == "scaling"
    columns = [("Mean CPU, ms", "thread_avg_ms", 4), ("P99 CPU, ms", "thread_p99_ms", 3),
               ("P99 interval, ms", "interval_p99_ms", 3), ("Rate, Hz", "actual_hz", 2)]
    if group in ("mixed", "physics", "together"):
        columns.append(("Physics, ms", "physics_avg_ms", 4))
    if group in ("mixed", "lua", "together"):
        columns.append(("GLua, ms", "lua_work_avg_ms", 4))
    if group in ("change", "boundary"):
        columns.append(("Startup, s", "startup_s", 3))
    if group == "change":
        columns.append(("Change, s", "map_change_s", 3))
    if group == "cluster":
        columns.append(("P99 movement, ms", "bot_span_p99_ms", 3))
    if group in ("overhead", "boundary"):
        columns.append(("Peak RSS, MiB", "rss_peak_mib", 2))
    if scaling:
        columns += [("Process CPU, %", "process_pct", 2), ("Workers", "worker_count", 0)]
    if group in FIXTURES:
        columns = [columns[0], ("Call, ms", "request_avg_ms", 4), ("Delivery, ms", "response_avg_ms", 4),
                   ("P99 delivery, ms", "response_p99_ms", 4), ("Worker, ms", "worker_avg_ms", 4),
                   ("Jobs/s", "jobs_per_s", 2)]
    axis = "vCPUs" if scaling else "Bots"
    lines = [f"| {axis} | Build | OK | " + " | ".join(c[0] for c in columns) + " |",
             "|---:|---|---:|" + "---:|" * len(columns)]
    for x in MASKS if scaling else case.bots:
        for variant in case.variants:
            subset = [r for r in rows if r["variant"] == variant and (len(r["cpus"]) if scaling else r["bots"]) == x]
            count = sum(r["status"] == "ok" for r in subset)
            cells = [spread(values(subset, key), places) for _, key, places in columns]
            lines.append(f"| {x} | {NAMES[variant]} | {count}/{len(subset)} | " + " | ".join(cells) + " |")
    return lines + [""]


def capacity(results, files):
    """Compare pass decisions across windows without pooling their timings."""
    lines = [
        "## Highest confirmed Sandbox load", "",
        "Each build had five launches at each load. Runs with 80 or 100 bots used 5 s of warm-up and 18 s of "
        "measurement. At 128 bots those windows were 7 s and 30 s. The single-launch sweep contributes no trials "
        "to this check. Each bar shows the highest tested count that passed all five times.", "",
        "For each bot, at least one pair of consecutive position samples must differ by two units or more. "
        "Spawn collisions or the paths bots take can affect this check. "
        "Differences in confirmed counts alone cannot establish CPU headroom. "
        "A pass at a higher load does not imply a pass at all lower loads.", "",
    ]
    rows = results["capacity"] + results["boundary"]
    confirmed = charts.cadence(rows, strict=True)
    missing = [NAMES[v] for v in STANDARD if (v, 0) not in confirmed]
    if confirmed:
        title, unit, _, _ = charts.METRICS["confirmed"]
        note = ("Five runs per load. No passing load for " + ", ".join(missing) + "." if missing else
                "Five runs per load. Every bot must move. Spawn collisions can affect this check.")
        svg = charts.chart(title, unit, note,
                           "Linux (WSL2) · Sandbox · gm_construct · 20 vCPUs · 66.67 Hz · 80/100 bots × 18 s · 128 bots × 30 s",
                           confirmed, "", {0: "highest passing load"},
                           sum(r["status"] == "error" for r in rows), repeats=False)
        path = "assets/bench/capacity/confirmed.svg"
        files[path] = svg.encode("utf-8")
        lines += [f"![{title}]({path})", ""]
    if missing:
        lines += ["No tested load passed the full check for " + ", ".join(missing) + ".", ""]
    lines += [
        "The extremes below cover completed launches. A failed launch disqualifies the whole setting. "
        "The following sections list individual exceptions.", "",
        "| Bots | Build | Min. moved | Lowest Hz | Highest P99 CPU, ms | Longest interval, ms | Full check |",
        "|---:|---|---:|---:|---:|---:|---|",
    ]
    for bots in CASES["capacity"].bots + CASES["boundary"].bots:
        trials = [r for r in rows if r["bots"] == bots]
        passed = charts.cadence(trials, strict=True)
        for variant in STANDARD:
            cells = []
            for key, fn, places in (("moving_bots", min, 0), ("actual_hz", min, 3),
                                    ("thread_p99_ms", max, 3), ("interval_max_ms", max, 3)):
                data = values(trials, key, variant)
                cells.append(f"{fn(data):.{places}f}" if data else "—")
            verdict = "Passed" if (variant, 0) in passed else "Unconfirmed"
            lines.append(f"| {bots} | {NAMES[variant]} | " + " | ".join(cells) + f" | {verdict} |")
    return lines + [""]


def overhead(rows):
    lines = []
    for build in ("turbo_safe", "turbo"):
        deltas = []
        for key, unit, factor in (("thread_avg_ms", "µs per tick", 1000), ("rss_peak_mib", "MiB peak RSS", 1)):
            v, b = values(rows, key, build), values(rows, key, "vanilla")
            if v and b:
                deltas.append(f"{(median(v) - median(b)) * factor:+.2f} {unit}")
        if deltas:
            lines.append(f"- {NAMES[build]} relative to Vanilla measured " + " and ".join(deltas) + ".")
    return lines + [""]


def section(group, results, files):
    names = [f"scale{n}" for n in MASKS] if group == "scaling" else [group]
    case = CASES[names[0]]
    rows = [r for name in names for r in results[name]]
    title, note, metrics = SECTIONS[group]
    heading = "###" if group in FIXTURES else "##"
    lines = [f"{heading} {title}", "", note, "",
             f"Warm-up {case.warmup} s · Measurement {case.seconds} s · "
             f"{case.repeat} launch{'es' if case.repeat > 1 else ''} per build and setting", ""]
    if group == "overhead":
        lines += overhead(rows)
    links = []
    for metric in metrics.split():
        svg = plot(group, metric, case, rows)
        if not svg:
            if metric == "load":
                lines += ["No bot count passed this check.", ""]
            continue
        prefix = "scaling-" if group == "scaling" else ""
        path = f"assets/bench/{group}/{prefix}{metric.replace('_', '-')}.svg"
        files[path] = svg.encode("utf-8")
        label = charts.AFFINITY[metric] if group == "scaling" else charts.METRICS[metric][0]
        link = f"[{label}]({path})"
        if metric == metrics.split()[0] or metric == "response_avg_ms" or (
                group == "matrix" and metric in ("actual_hz", "thread_p99_ms")):
            lines += ["!" + link, ""]
        else:
            links.append(link)
    if links:
        lines += [" · ".join(links), ""]
    lines += observations(group, case, rows)
    for name in names:
        for row in results[name]:
            issues = []
            if row["status"] == "error":
                issues.append(f"failed with `{row['error']}`")
            else:
                if row["moving_bots"] < row["bots"]:
                    issues.append(f"{row['moving_bots']} of {row['bots']} bots moved")
                if row["actual_hz"] < .98 * row["target_hz"]:
                    issues.append(f"rate fell to {row['actual_hz']:.2f} Hz")
                if row["over_250ms"]:
                    issues.append(f"{row['over_250ms']} intervals exceeded 250 ms")
                if row["thread_p99_ms"] > 1000 / row["target_hz"]:
                    issues.append(f"P99 CPU reached {row['thread_p99_ms']:.3f} ms")
                if not row["shutdown_hook"]:
                    issues.append("shutdown marker missing")
                if row.get("queue_end") or row.get("dropped"):
                    issues.append(f"{row['queue_end']} jobs pending and {row['dropped']} dropped")
            if issues:
                lines += [f"- `{name}/{row['id']}` " + ", ".join(issues) + "."]
    lines += ["", " · ".join(f"[{name} summary](results/{name}/summary.json) "
                             f"([traces](results/{name}/))" for name in names), ""]
    return lines


def report(results, files):
    rows = [row for series in results.values() for row in series]
    failed = sum(r["status"] == "error" for r in rows)
    lines = [
        "# Linux server measurements", "",
        f"**SRCDS Turbo {RELEASE}** · {len(rows)} attempted launches · {len(rows) - failed} completed · {failed} failed", "",
        "These measurements cover dedicated servers running inside WSL2 with local server bots on `gm_construct`. "
        "The [benchmark overview](../BENCHMARKS.md) describes the host, other platforms and client tests. "
        "Bot results cannot establish human player capacity.", "",
        "Vanilla includes the shared probe and scenario. HolyLib 0.8 ran with `-holylib_enable_filesystem 0`. "
        "Turbo used Balanced unless marked Safe. The game reported build 261211, x86-64 and LuaJIT 2.1.0-beta3. "
        "All runs used 128 slots, seed 2718 and 20 logical CPUs except the affinity sweep.", "",
    ]
    lines += comparison(results)
    lines += [
        "## Reading the results", "",
        "- **OK** counts successful launches out of attempts. The starting build rotates between rounds. "
        "A failed launch stays in its summary and disqualifies that setting from the load checks. "
        "It contributes no timings to medians or ranges.",
        "- **Median and range** describe separate launches. The second line in a cell and the chart whiskers "
        "give the observed minimum and maximum. A single result has no range. A dash means no measurement. "
        "The 12 s sweep, 18 s repeats and 30 s repeats remain separate.",
        "- **Mean CPU** and **P99 CPU** use the calling thread’s CPU clock between Tick callbacks. "
        "**P99 interval** uses elapsed wall time, including waits. Each launch uses nearest-rank P99. "
        "Rate equals the count of intervals divided by their total duration in seconds.",
        "- **Cadence** requires a clean run, input and movement for every bot, at least 98% of the "
        "66.67 Hz target and no interval above 250 ms. The **full check** also requires at least five launches, "
        "P99 CPU within the tick budget of about 15 ms in every launch, a shutdown marker and zero jobs "
        "left or dropped by Turbo. The highest passing count is a lower bound for the tested workload.",
        "- **Queue monitoring** adds work only to runs with Turbo. The harness calls `SRCDSTurboNative.stats()` "
        "every 67 ticks and at completion. Short spikes can fall between checks. The generator verifies zero "
        "workers in Safe and on one logical CPU, one worker on two CPUs and two on larger Balanced allocations.",
        "- **Startup** measures launch to InitPostEntity. External polling adds uncertainty to startup and map timing. "
        "The harness samples process memory and CPU about every 250 ms. Peak RSS may miss short spikes. "
        "100% CPU represents one logical processor.",
        "- **GLua**, **physics**, **call**, **delivery** and **worker** times use the arithmetic mean per launch "
        "unless marked P99. The [harness guide](../bench/README.md) documents the timing boundaries and counters.", "",
    ]
    for group in SECTIONS:
        if group == "capacity":
            lines += capacity(results, files)
        if group == "spatial":
            lines += [
                "## Opt-in addon workloads", "",
                "Both workloads issue two requests per tick for a fixed tick count based on the 10 s target. "
                "Eight fixtures rotate in a fixed order. The harness checks every answer. Call time ends when "
                "the function returns. Delivery includes callback scheduling, which can take another tick. "
                "Throughput includes the final drain. A shorter call may still mean a longer wait for the answer. "
                "Addons must use the worker API explicitly.", "",
            ]
        lines += section(group, results, files)
    lines += [
        "## Rebuild from the published data", "",
        "From the repository root, use Python 3.10 or newer. The report generator uses the standard library.", "",
        "```sh", "python -B bench/publish.py --input docs/results --output rebuilt", "```", "",
        "Each summary lists launches in execution order. For every completed launch, its local run label "
        "selects `.csv.gz` tick data, `.host.json.gz` host samples and, where applicable, `.jobs.csv.gz` request timings. "
        "Negative counters in CSV indicate unavailable samples. The generator validates the release plan, "
        "recomputes rates, distributions and sampled memory statistics, and checks them against the summaries. "
        "The [runner](../bench/README.md) can also record new experiments on other hardware. "
        "Use `bench/charts.py` to plot those separately.", "",
    ]
    return "\n".join(lines).replace("\n\n\n", "\n\n")


def publish(source, destination):
    # Validate all inputs before writing any publication files. Only paths
    # derived from the experiment plan can enter the output bundle.
    results, files = {}, {}
    for name, case in CASES.items():
        results[name], traces = collect(source / name, case)
        files.update({f"results/{name}/{label}": data for label, data in traces.items()})
    files["MEASUREMENTS.md"] = report(results, files).encode("utf-8")
    for path, data in files.items():
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    failed = sum(r["status"] == "error" for rows in results.values() for r in rows)
    print(f"{len(results)} series, {failed} failed launches, {len(files)} files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Release run folders or published results")
    parser.add_argument("--output", required=True, type=Path, help="Documentation directory")
    args = parser.parse_args()
    try:
        publish(args.input, args.output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
