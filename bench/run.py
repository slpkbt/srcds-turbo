"""Dedicated-server benchmark. Run only with disposable, offline SRCDS roots."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import csv
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import statistics
import subprocess
import sys
import time
import uuid

import psutil

HERE = Path(__file__).resolve().parent
WINDOWS = sys.platform == "win32"
PROBE = "gmsv_sstprobe_win64.dll" if WINDOWS else "gmsv_sstprobe_linux64.dll"
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")


def parse(arguments=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--server", action="append", required=True, metavar="LABEL=ROOT")
    ap.add_argument("--out", type=Path, required=True, help="New or empty results directory")
    ap.add_argument("--bots", default="0,8")
    ap.add_argument("--slots", type=int, default=128)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--seconds", type=int, default=15)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--seed", type=int, default=2718)
    ap.add_argument("--map", default="gm_construct")
    ap.add_argument("--change-map", default="")
    ap.add_argument("--mode", choices=("sandbox", "darkrp"), default="sandbox")
    ap.add_argument("--scene", choices=("game", "cluster", "physics", "lua", "mixed", "spatial", "checksum"),
                    default="game")
    ap.add_argument("--props", type=int, default=48)
    ap.add_argument("--cpus", default="all", help="Comma-separated logical CPU IDs, or all")
    ap.add_argument("--port", type=int, default=27941)
    ap.add_argument("--probe", type=Path, help="Path to the built neutral probe")
    ap.add_argument("--exe", default="srcds_win64.exe" if WINDOWS else "bin/linux64/srcds")
    ap.add_argument("--startup-timeout", type=int, default=90)
    ap.add_argument("--shutdown-timeout", type=int, default=20, help="Seconds to wait after normal quit")
    ap.add_argument("--continue-on-error", action="store_true")
    ap.add_argument("--record-precision", action="store_true",
                    help="Require a fresh Windows Turbo timer snapshot after every launch")
    args = ap.parse_args(arguments)
    try:
        args.bots = [int(x) for x in args.bots.split(",")]
        allowed = psutil.Process().cpu_affinity()
        args.cpus = allowed if args.cpus == "all" else [int(x) for x in args.cpus.split(",")]
    except ValueError:
        ap.error("bots and cpus must be comma-separated integers")
    if not set(args.cpus) <= set(allowed) or len(set(args.cpus)) != len(args.cpus):
        ap.error("CPU list must contain distinct, available logical processors")
    if not 2 <= args.slots <= 128 or not all(0 <= x <= args.slots for x in args.bots):
        ap.error("use 2..128 slots and 0..slots bots")
    if not (1 <= args.repeat <= 100 and 1 <= args.seconds <= 7200 and 0 <= args.warmup <= 300
            and 1 <= args.props <= 96 and 1024 <= args.port <= 65535 and 1 <= args.startup_timeout <= 600
            and 1 <= args.shutdown_timeout <= 300 and 0 <= args.seed < 2**31):
        ap.error("duration, repetitions, prop count, seed or port out of bounds")
    if not NAME.fullmatch(args.map) or (args.change_map and
                                       (not NAME.fullmatch(args.change_map) or args.map == args.change_map)):
        ap.error("expected distinct map names containing letters, digits, _ or -")
    executables = {"srcds_win64.exe", "srcds_console_win64.exe"} if WINDOWS else {"bin/linux64/srcds"}
    if args.exe not in executables:
        ap.error("expected a local SRCDS executable name")
    if args.probe and not args.probe.is_file():
        ap.error("probe not found")
    servers = {}
    for spec in args.server:
        label, _, folder = spec.partition("=")
        root = Path(folder).resolve()
        if not folder or not NAME.fullmatch(label) or label in servers:
            ap.error("use unique LABEL=ROOT pairs")
        if not (root / args.exe).is_file() or not (root / "garrysmod").is_dir():
            ap.error(f"{label} is missing the game or executable")
        servers[label] = root
    if args.record_precision and (not WINDOWS or args.change_map or any("turbo" not in x.lower() for x in servers)):
        ap.error("precision recording requires Windows Turbo roots and a single map")
    args.server = list(servers.items())
    args.scenario = (HERE / "scenario.lua").read_text(encoding="utf-8")
    if args.scene in ("spatial", "checksum"):
        if args.seconds > 300:
            ap.error("synthetic job scenes are limited to 300 seconds")
        args.scenario = (HERE / "synthetic.lua").read_text(encoding="utf-8") + "\n" + args.scenario
    args.scenario_hash = sha256(args.scenario.encode()).hexdigest()[:12]
    if args.out.exists() and any(args.out.iterdir()):
        ap.error("select an empty output directory")
    return args


def sequence(args):
    """Rotate starting variant each round, keeping bot counts adjacent."""
    for n in range(args.repeat):
        start = n % len(args.server)
        for bots in args.bots:
            for label, root in args.server[start:] + args.server[:start]:
                yield n + 1, bots, label, root


def save(path, data):
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def describe(result, values, name, unit=""):
    ordered = sorted(values)
    for label, p in (("p50", .5), ("p95", .95), ("p99", .99), ("p999", .999), ("max", 1)):
        result[f"{name}_{label}{unit}"] = ordered[math.ceil(len(values) * p) - 1]
    result[f"{name}_avg{unit}"] = round(statistics.fmean(values), 6)


def analyse(path, row, probe):
    with path.open(encoding="ascii", newline="") as source:
        rows = list(csv.DictReader(source))
    if not rows or len(rows) != row["sample_count"]:
        raise ValueError("missing_samples")
    ticks = [int(x["tick"]) for x in rows]
    if any(b != a + 1 for a, b in zip(ticks, ticks[1:])):
        raise ValueError("tick_gap")
    wall = [float(x["interval_ms"]) for x in rows]
    if min(wall) <= 0 or abs(sum(wall) / 1000 - row["seconds"]) > .005:
        raise ValueError("invalid_intervals")
    budget = 1000 / row["target_hz"]
    row["actual_hz"] = round(1000 / statistics.fmean(wall), 5)
    describe(row, wall, "interval", "_ms")
    for limit in (50, 100, 250):
        row[f"over_{limit}ms"] = sum(v > limit for v in wall)
    row["interval_over_budget"] = sum(v > budget for v in wall)
    row["interval_over_1_5x"] = sum(v > budget * 1.5 for v in wall)
    row["interval_over_1_5x_pct"] = round(100 * row["interval_over_1_5x"] / len(rows), 4)
    for measure in ("physics", "tick_then_think", "think_then_tick", "bot_span"):
        values = [float(x.get(measure + "_ms", "-1")) for x in rows]
        valid = [v for v in values if v >= 0]
        if valid:
            row[measure + "_samples"] = len(valid)
            describe(row, valid, measure, "_ms")
    if row["scene"] in ("lua", "mixed"):
        describe(row, [float(x["lua_work_ms"]) for x in rows], "lua_work", "_ms")
    if probe:
        cpu = [float(x["thread_ms"]) for x in rows]
        cycles = [int(x["cycles"]) for x in rows]
        if min(cpu) < 0:
            raise ValueError("invalid_thread_counter")
        row["thread_avg_ms"] = round(statistics.fmean(cpu), 6)
        row["thread_pct"] = round(100 * sum(cpu) / sum(wall), 4)
        if WINDOWS:
            # Windows GetThreadTimes is quantised. Never treat the CPU time
            # distribution or processor cycles as a wall-duration distribution.
            if min(cycles) < 0:
                raise ValueError("missing_cycle_counter")
            describe(row, cycles, "tick_cycles")
        else:
            describe(row, cpu, "thread", "_ms")
            row["thread_over_budget"] = sum(v > budget for v in cpu)
    if row["active_bots"] != row["bots"] or row["live_bots"] != row["bots"]:
        raise ValueError("wrong_bot_count")
    if row["props"] and not row["awake_peak"]:
        raise ValueError("inactive_physics")


def analyse_jobs(path, row):
    with path.open(encoding="ascii", newline="") as source:
        jobs = list(csv.DictReader(source))
    if not jobs or len(jobs) != row["sample_count"] * 2 or len(jobs) != row["jobs"]:
        raise ValueError("missing_jobs")
    if any(int(j["job"]) != i or int(j["fixture"]) != (i - 1) % 8 + 1 for i, j in enumerate(jobs, 1)):
        raise ValueError("job_sequence")
    fields = ["request", "response", "verify"]
    if row["execution"] == "worker":
        fields += ["native", "worker"]
        if row["queue_end"] or row["dropped"]:
            raise ValueError("worker_backlog")
    for metric in fields:
        values = [float(j[metric + "_ms"]) for j in jobs]
        if not all(math.isfinite(v) and v >= 0 for v in values):
            raise ValueError("invalid_job_measurement")
        describe(row, values, metric, "_ms")
    row["jobs_per_s"] = round(len(jobs) / (row["seconds"] + row["drain_ms"] * .001), 3)


def launch(root, opt, label="vanilla"):
    cmd = [str(root / opt.exe)]
    if label.lower() in ("holy_nofs", "both_nofs"):
        cmd += ["-holylib_enable_filesystem", "0"]
    cmd += ["-game", "garrysmod", "-console", "-insecure", "-nomaster", "-noworkshop",
            "-condebug", "-ip", "127.0.0.1", "-port", str(opt.port), "+maxplayers", str(opt.slots),
            "+sv_lan", "1", "+sv_hibernate_think", "1", "+gamemode", opt.mode, "+map", opt.map]
    kwargs = {}
    if WINDOWS:
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        kwargs.update(creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup)
    else:
        # Match the official srcds_run_x64 without profiling a shell parent.
        env = os.environ.copy()
        libs = [".", "bin/linux64", "linux64"]
        if env.get("LD_LIBRARY_PATH"):
            libs.append(env["LD_LIBRARY_PATH"])
        env["LD_LIBRARY_PATH"] = os.pathsep.join(libs)
        kwargs.update(stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                      start_new_session=True, env=env)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as test:
        test.bind(("127.0.0.1", opt.port))
    return psutil.Popen(cmd, cwd=root, **kwargs)


def close_server(proc, row, timeout=20):
    if proc.poll() is not None:
        return False
    if WINDOWS:
        sent = subprocess.run([sys.executable, str(HERE / "quit.py"), str(proc.pid)],
                              creationflags=subprocess.CREATE_NO_WINDOW, timeout=5, check=False)
        row["quit_delivered"] = sent.returncode == 0
    else:
        proc.stdin.write(b"quit\n")
        proc.stdin.flush()
        row["quit_delivered"] = True
    try:
        return proc.wait(timeout) == 0 and row["quit_delivered"]
    except psutil.TimeoutExpired:
        row["shutdown_timeout"] = True
        return False


def monitor(proc, opt, data, row, start):
    deadline = start + opt.startup_timeout
    events, samples = {}, []
    next_sample = 0
    while True:
        now = time.monotonic()
        if proc.poll() is not None:
            raise ValueError("unexpected_exit")
        for name in ("ready", "begin", "end", "changing", "changed", "error", "done"):
            if name not in events and (data / (name + ".txt")).exists():
                events[name] = now
                if name == "ready":
                    row["startup_s"] = round(now - start, 4)
                    deadline = now + opt.warmup + 45
                elif name == "begin":
                    deadline = now + opt.seconds + 15
                    psutil.cpu_percent(percpu=True)
                    proc.cpu_percent()
                    next_sample = now + .25
                elif name == "changing":
                    deadline = now + opt.startup_timeout
                elif name == "changed":
                    row["map_change_s"] = round(now - events["changing"], 4)
        if "error" in events:
            reason = (data / "error.txt").read_text(encoding="ascii").strip()
            raise ValueError(reason if NAME.fullmatch(reason) else "scenario_error")
        if "done" in events:
            if "begin" not in events or "end" not in events or (opt.change_map and "changed" not in events):
                raise ValueError("incomplete_run")
            break
        if now >= deadline:
            raise ValueError("timeout_" + (list(events)[-1] if events else "startup"))
        if now >= next_sample and "begin" in events and "end" not in events:
            ram = proc.memory_info()
            if ram.rss > 6 * 2**30:
                raise ValueError("rss_limit")
            item = {"seconds": round(now - events["begin"], 3), "process_pct": proc.cpu_percent(),
                    "rss_mib": round(ram.rss / 2**20, 3), "host_cpu_pct": psutil.cpu_percent(percpu=True)}
            if hasattr(ram, "private"):
                item["private_mib"] = round(ram.private / 2**20, 3)
            samples.append(item)
            next_sample = now + .25
        time.sleep(.02 if "begin" not in events or "end" in events else .05)
    if samples:
        for key in ("process_pct", "rss_mib", "private_mib"):
            if key in samples[0]:
                row[key] = round(statistics.fmean(s[key] for s in samples), 3)
        row["rss_peak_mib"] = max(s["rss_mib"] for s in samples)
    return samples


def timer_state(path, since, row):
    """Check the final snapshot after shutdown, outside the measured interval."""
    if path.stat().st_mtime_ns <= since:
        raise ValueError("stale_telemetry")
    state = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(state, dict) or any(state.get(k) != row[v] for k, v in (
        ("version", "turbo_version"), ("map", "map"), ("bots", "bots"),
        ("mode", "mode"), ("worker_count", "worker_count")
    )):
        raise ValueError("wrong_telemetry")
    modules = state.get("modules")
    if not isinstance(modules, dict) or type(modules.get("precision")) is not bool:
        raise ValueError("missing_precision")
    return modules["precision"]


def run(opt, root, row):
    game = root / "garrysmod"
    ident = "sst_" + uuid.uuid4().hex[:16]
    data = game / "data" / ident
    script = game / "lua" / "autorun" / "server" / "zz_sst_benchmark.lua"
    probe = game / "lua" / "bin" / PROBE
    label = row.get("variant", "").lower()
    cfg = dict(id=ident, map=opt.map, mode=opt.mode, change=opt.change_map, warmup=opt.warmup,
               holy="holy" in label or label in ("both", "both_nofs"),
               turbo="turbo" in label or label in ("both", "both_nofs"),
               seconds=opt.seconds, seed=opt.seed, props=opt.props, scene=opt.scene,
               bots=row["bots"], probe=bool(opt.probe))
    source = "local cfg = util.JSONToTable([[" + json.dumps(cfg) + "]])\n"
    source += opt.scenario
    # Each successful exclusive create owns one cleanup callback. ExitStack
    # runs them all, even if process shutdown or another unlink raises.
    with ExitStack() as cleanup:
        script.parent.mkdir(exist_ok=True, parents=True)
        with script.open("x", encoding="utf-8") as dest:
            cleanup.callback(script.unlink, missing_ok=True)
            dest.write(source)
        if opt.probe:
            probe.parent.mkdir(exist_ok=True, parents=True)
            with opt.probe.open("rb") as src, probe.open("xb") as dest:
                cleanup.callback(probe.unlink, missing_ok=True)
                shutil.copyfileobj(src, dest)
        if opt.record_precision:
            since = time.time_ns()
        start = time.monotonic()
        proc = launch(root, opt, label)
        try:
            proc.cpu_affinity(opt.cpus)
            if sorted(proc.cpu_affinity()) != sorted(opt.cpus):
                raise ValueError("affinity_failed")
            samples = monitor(proc, opt, data, row, start)
            save(opt.out / (row["id"] + ".host.json"), samples)
            ticks = opt.out / (row["id"] + ".csv")
            shutil.copyfile(data / "ticks.txt", ticks)
            row.update(json.loads((data / "stats.json").read_text(encoding="utf-8")))
            analyse(ticks, row, opt.probe)
            if opt.scene in ("spatial", "checksum"):
                jobs = opt.out / (row["id"] + ".jobs.csv")
                shutil.copyfile(data / "jobs.txt", jobs)
                analyse_jobs(jobs, row)
        finally:
            shutdown_started = time.monotonic()
            row["shutdown_limit_s"] = opt.shutdown_timeout
            try:
                row["clean_exit"] = close_server(proc, row, opt.shutdown_timeout)
            finally:
                row["shutdown_elapsed_s"] = round(time.monotonic() - shutdown_started, 4)
                if proc.poll() is None:
                    for child in proc.children(recursive=True):
                        try:
                            child.kill()
                        except psutil.NoSuchProcess:
                            pass
                    proc.kill()
                    proc.wait(10)
                row["exit_code"] = proc.poll()
                marker = data / "shutdown.txt"
                row["shutdown_hook"] = marker.exists() and marker.read_text().strip() == (opt.change_map or opt.map)
    if not row["clean_exit"]:
        raise ValueError("unclean_exit")
    if opt.record_precision:
        row["precision"] = timer_state(game / "data/srcds_turbo/stats.json", since, row)


def main():
    opt = parse()
    opt.out.mkdir(exist_ok=True, parents=True)
    summary = []
    for i, (rep, bots, label, root) in enumerate(sequence(opt), 1):
        tag = f"{i:04d}-{label}-{bots}"
        print(f"{tag}  {opt.map} / {opt.mode} / {opt.scene}", flush=True)
        row = dict(id=tag, round=rep, variant=label, bots=bots, mode=opt.mode, map=opt.map,
                   platform=sys.platform, scenario_revision=opt.scenario_hash,
                   scene=opt.scene, cpus=opt.cpus, warmup_s=opt.warmup, seed=opt.seed,
                   change_map=opt.change_map, probe=bool(opt.probe))
        try:
            run(opt, root, row)
            if "fixture_crc" in row and any(r.get("fixture_crc", row["fixture_crc"]) != row["fixture_crc"]
                                            for r in summary):
                raise ValueError("fixture_mismatch")
            row["status"] = "ok"
            print(f"  {row['actual_hz']:.2f} Hz, {row['moving_bots']} moved, "
                  f"p99 interval {row['interval_p99_ms']:.2f} ms", flush=True)
        except (ValueError, OSError, psutil.Error, subprocess.SubprocessError, KeyError) as exc:
            print(f"  Failed: {exc}", file=sys.stderr, flush=True)
            row["status"] = "error"
            row["error"] = str(exc) if isinstance(exc, ValueError) and NAME.fullmatch(str(exc)) else type(exc).__name__
        summary.append(row)
        save(opt.out / "summary.json", summary)
        if row["status"] == "error" and not opt.continue_on_error:
            break
    return int(any(r["status"] == "error" for r in summary))


if __name__ == "__main__":
    sys.exit(main())
