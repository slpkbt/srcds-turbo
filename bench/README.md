# Dedicated server benchmark

Use disposable copies of the same [SRCDS build](https://wiki.facepunch.com/gmod/Downloading_a_Dedicated_Server). Keep Steam, Workshop subscriptions and production data out of these directories. Each run launches a fresh process bound to loopback with LAN mode, no master server, no Workshop and no VAC. The driver stops if a human joins. Do client QA separately.

## Prepare

Use Python 3.10+ with `python -m pip install psutil`. Run commands from the repository root. Set up these installations with matching maps, gamemodes, configuration and slot limits.

| Label | Installation |
| --- | --- |
| `vanilla` | Unmodified game with the shared measurement harness |
| `holylib` | [HolyLib's dedicated build](https://github.com/RaphaelIT7/gmod-holylib#how-to-install-windows-dedicated) and its matching plugin descriptor |
| `turbo` | SRCDS Turbo from the release package |
| `both` | Optional compatibility check with both installed |
| `holy_nofs` | HolyLib with `-holylib_enable_filesystem 0` |
| `both_nofs` | Both installed with `-holylib_enable_filesystem 0` for HolyLib |

Only the last two labels pass the filesystem override. They are compatibility configurations. Keep them separate from stock HolyLib, state the override in published results and check HolyLib's module startup report.

The runner checks `_HOLYLIB` and `SRCDSTurbo.version` in the running game. A label containing `turbo` or `holy` requires its corresponding module. A plain label expects neither. A missing marker fails the comparison even if a file was installed. Verify module logs separately, including the enabled feature set. Configure each profile in its own copy before launching.

### Build the neutral probe

This small, optional module reads only CPU counters on the calling thread. Use the same build in each arm. The installer for SRCDS Turbo does not include it.

Windows with Zig

```powershell
zig c++ -std=c++20 -shared -O2 -s -o gmsv_sstprobe_win64.dll bench/probe.cpp
```

Linux with GCC

```sh
g++ -std=c++20 -shared -fPIC -O2 -o gmsv_sstprobe_linux64.dll bench/probe.cpp -ldl
```

The [Linux module](https://wiki.facepunch.com/gmod/Creating_Binary_Modules%3A_CMake) is an ELF shared object with the filename expected by Garry’s Mod. Omit `--probe` for a run without game-thread CPU counters.

## Run

First try a short baseline with a fresh output directory.

```sh
python bench/run.py --server vanilla=lab/vanilla --out results/smoke --bots 0,8 --seconds 6 --warmup 3
```

Example comparison for Linux

```sh
python bench/run.py --server vanilla=lab/vanilla --server holylib=lab/holylib --server turbo=lab/turbo --probe gmsv_sstprobe_linux64.dll --out results/matrix --bots 0,8,16,24,32,48,64,80,96,100,128 --slots 128 --repeat 5 --warmup 10 --seconds 60 --scene game --map gm_construct --mode sandbox --continue-on-error
```

On Windows change the probe filename to `gmsv_sstprobe_win64.dll`. Windows starts `srcds_win64.exe` with a dedicated hidden console. Linux runs `bin/linux64/srcds` with the library path from `srcds_run_x64` so CPU and RSS come from the server process. Use an unprivileged account and ensure the executable bit is set. For DarkRP install [the same revision](https://github.com/FPtje/DarkRP) in each server's `garrysmod/gamemodes/darkrp` and pass `--mode darkrp`.

- Set `--cpus 0,2,4,6` to bind one test process to specific logical CPUs. Check the host topology first. CPU IDs alone cannot establish physical core count, SMT pairing or P/E class. Repeat runs in separate directories for each affinity.
- Set `--change-map gm_flatgrass` to time one map change after the measured scene. The destination must differ from the starting map.
- Use `--port` to choose an unused loopback port. Use `--startup-timeout` for slower hosts. Run the comparisons serially. Avoid unrelated CPU and disk benchmarks while recording.
- `--continue-on-error` keeps failed trials in the run index and proceeds with the remaining trials. Errors still produce a nonzero exit status. By default the first failure ends the run.
- The runner creates a temporary `garrysmod/lua/autorun/server/zz_sst_benchmark.lua` and, with `--probe`, a module in `garrysmod/lua/bin/`. Existing files at those names prevent launch. It removes its own copies on exit. Raw data stays under `garrysmod/data/sst_*/` in each disposable installation as well as in the output directory. A forced interruption may leave a stale script or probe in the lab.

## Workloads

Each run creates at most one [server bot](https://wiki.facepunch.com/gmod/player.CreateNextBot) per simulation tick. Bots receive deterministic movement, turning, use and jump commands through [StartCommand](https://wiki.facepunch.com/gmod/GM:StartCommand). The default seed is 2718. The seed controls input patterns. Physics, server scheduling and gamemode internals can still vary. Positions come from a grid near the map’s first start, with a floor trace and fallback to the game spawn. A use request does not guarantee a successful interaction.

| Scene | Added work |
| --- | --- |
| `game` | Normal gamemode processing and bot movement. Zero bots measures the empty server with hibernation thinking enabled. |
| `cluster` | Tighter initial grid, 45 units between slots instead of 128. |
| `physics` | 48 metal drums by default, adjustable from 1 to 96 with `--props`. A small vertical velocity is applied to each movable body every 41 ticks, staggered by index. Damage is blocked only for the test fixtures. A lost fixture fails the run. |
| `lua` | 16 batches per tick of `ents.FindInSphere`, two `ents.FindByClass` calls and `player.GetAll`. |
| `mixed` | Both the physics fixtures and the GLua batches. |
| `spatial` | Synthetic addon requests over 1,024 points and 128 spheres. Compare a synchronous Lua scan with the opt-in Turbo API. |
| `checksum` | Synthetic 64 KiB payloads processed by stock [util.CRC](https://wiki.facepunch.com/gmod/util.CRC) or the opt-in Turbo API. |

The last two scenes submit two independent jobs per measured tick, using eight deterministic fixtures. A fixed number of ticks is calculated from the requested duration and actual tick interval. Each result is checked against its reference, including point counts, nearest input indices, ties, boundary points and empty spheres. A worker run needs at least one enabled worker. A rejected submission, invalid answer, dropped job, expired request or unfinished queue fails the run. At the end, normal ticks continue while the last callbacks arrive. No worker join occurs inside the workload.

A synchronous call produces its result immediately. Asynchronous calls can return quickly while deferring delivery for a full tick or more. Compare request cost **and** response time. A faster submission cannot establish a faster end-to-end result. Existing addons must explicitly adopt the async API to see these effects.

## Measurements

`summary.json` contains one object per attempted launch. Starting order rotates between repetitions. Per-tick CSV, `.host.json` samples and synthetic `.jobs.csv` files share the run ID. The output excludes server paths, Steam IDs and console logs. Keep raw local logs private.

| Field | Meaning |
| --- | --- |
| `target_hz`, `actual_hz` | Reciprocal of [engine.TickInterval](https://wiki.facepunch.com/gmod/engine.TickInterval) and observed [Tick](https://wiki.facepunch.com/gmod/GM:Tick) intervals divided into elapsed wall time. |
| `interval_*_ms` | [SysTime](https://wiki.facepunch.com/gmod/Global.SysTime) between consecutive Tick callbacks, including sleep, contention and in-process work. Intervals over budget can reflect normal scheduling jitter. `interval_over_1_5x_pct` records larger deviations. |
| `thread_*_ms` | CPU charged to the thread executing server Lua between samples. Includes other work on that thread. Linux uses [CLOCK_THREAD_CPUTIME_ID](https://man7.org/linux/man-pages/man3/clock_gettime.3.html). Windows [GetThreadTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes) is coarse, so only the mean is reported there. |
| `tick_cycles_*` | Windows [QueryThreadCycleTime](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-querythreadcycletime) deltas. Hardware cycles stay in their original unit. |
| `physics_*_ms` | [Last reported physics simulation duration](https://wiki.facepunch.com/gmod/physenv.GetLastSimulationTime). `awake` counts awake fixture bodies only. |
| `bot_span_*_ms` | First bot input to last [FinishMove](https://wiki.facepunch.com/gmod/GM:FinishMove) in the same engine tick. Covers intervening work. |
| `tick_then_think_*_ms`, `think_then_tick_*_ms` | Wall time between matched hooks within the same tick, grouped by callback order. [Think can be skipped](https://wiki.facepunch.com/gmod/GM:Think). Neither span covers the complete engine pipeline. |
| `request_ms`, `response_ms` | Time until the workload call returns and time until its result is available. Verification is recorded separately. |
| `native_ms`, `worker_ms` | Turbo enqueue through completion and worker computation respectively. Neither includes callback scheduling in GLua. The workload rate includes the final drain. |
| `process_pct`, `thread_pct` | CPU percent measured against one logical CPU. In host samples `host_cpu_pct` covers all activity per logical CPU on the machine. |
| `rss_peak_mib`, `private_mib` | Highest sampled RSS and mean private bytes where available, in MiB. Host polling runs about every 250 ms and may miss brief peaks. |
| `startup_s`, `map_change_s` | Process launch to InitPostEntity and map change request to the next InitPostEntity, both measured by external marker polling. Expect tens of milliseconds of polling uncertainty. |
| `active_bots`, `moving_bots` | Bots given input during the sample and bots observed changing position by at least two units between checks. These are server bots with no real network clients. |
| `queue_peak`, `queue_end`, `dropped` | Turbo permits in use sampled every 67 ticks and at completion, plus the cumulative rejected job count. Short spikes can fall between samples. |

Negative CSV values denote unavailable counters or unmatched phases. Percentiles use nearest rank. Short runs give unstable tail estimates. A 99.9th percentile with fewer than 1,000 samples is effectively the maximum. The driver rejects non-consecutive tick numbers, missing samples, server Lua errors, wrong modules, invalid bot counts and unclean process exits. It stops on a single interval over two seconds, five consecutive intervals over 100 ms, a sampled RSS above 6 GiB or a timeout. The driver sends a normal console `quit` and treats a forced cleanup after 20 seconds as a failure. Use `--shutdown-timeout` to diagnose slow exits separately. The elapsed shutdown metric starts at the quit request and excludes any forced cleanup. Keep the timeout identical for compared installations.

## Reproduce the charts

```sh
python bench/charts.py --cases results/matrix --out results/charts
python bench/charts.py --scaling results/p1 results/p2 results/p4 results/all --out results/scaling
```

Use a separate command and output directory per workload. Inputs may be result directories, JSON arrays or gzip-compressed JSON arrays. Multiple compatible series merge by variant and bot count. For different masks of the same size, pass `--cpu-label 0,2=P2 --cpu-label 12,13=E2` using labels verified on your own machine. Client QA records can be charted separately with `--clients` using rows with `platform`, `mode`, `map`, `variant`, `status` and `connect_s`.

Each chart uses medians across successful launches at each tested setting. Whiskers show the full observed range. Bot counts and processor allocations are ordered categories. Failed trials remain in the run index. The cadence chart requires every trial at that setting to complete cleanly, show motion and input for all requested bots, achieve 98% of the target rate and have no interval over 250 ms. The stricter chart additionally requires at least five trials, P99 thread CPU time within budget, a final shutdown hook and zero remaining or dropped jobs for Turbo. A missing counter prevents confirmation. The highest passing count is a lower bound for this workload. Human capacity and network performance require independent client testing.

## Offline checks

```sh
python -B bench/test_run.py
lua bench/test_cancel.lua
```

The second command uses a mock completion queue to exercise cancellation, map cleanup and expiry in the server-side Lua driver. The independent C++ tests in [native_tests.cpp](../tests/native_tests.cpp) compare indexed spatial results against a linear scan and exercise pool capacity, restart and shutdown.

## Full Linux game comparison

[The release matrix](../BENCHMARKS.md) uses five independent server directories. Under a parent named `lab`, prepare `vanilla`, `holy`, `turbo`, `safe` and `both`. Put HolyLib 0.8 in holy and both. Install Turbo into turbo, safe and both. Set the safe copy's [profile](../docs/CONFIGURATION.md) to `safe`. Use Balanced defaults for the other two. Install the same DarkRP revision in each copy. Use 20 available logical CPUs numbered 0–19 to match the release plan.

Print the full commands before launching anything.

```sh
python3 -B bench/suite.py --lab lab --probe gmsv_sstprobe_linux64.dll --out results/full
```

Append `--execute` to launch the complete series. Use a new output directory each time. The plan fixes bot counts, repetitions, timings and CPU masks. Groups run sequentially. Their outer order can differ from the published campaign. The driver keeps a failed trial and exits with an error after completing the schedule. Review all errors before drawing conclusions. For a different topology, use individual `run.py` commands with valid masks.

Run `python3 -B bench/publish.py --input results/full --output rebuilt` on a matching release setup. The generator requires the recorded game and module versions, trace headers, workload fingerprints and processor layout. It checks that counters, percentile summaries and expected repetitions match the raw trials.

## Two servers sharing a CPU allocation

[Two-instance measurements](../docs/DENSITY.md) use two fresh server processes on a shared Linux affinity mask. This is a separate experiment. Keep other benchmark runs stopped.

Use four independent, disposable SRCDS trees on the same local Linux filesystem. Each needs its own writable `garrysmod` directories, including `lua` and `data`. Use the same game build in all four. Leave two copies unmodified and install the same Turbo release with Balanced defaults into the other two. Build the [Linux probe](#build-the-neutral-probe), install `psutil` and run as an unprivileged account with logical CPUs 0 and 1 available.

```sh
python3 -B bench/density.py measure --vanilla lab/vanilla lab/vanilla2 --turbo lab/turbo lab/turbo2 --probe gmsv_sstprobe_linux64.dll --out results/density
```

The two workers use separate loopback ports. Supply `--ports 27971 27981` with different available numbers to override them. The driver launches two copies of the same build behind a start barrier. Each process runs the normal mixed scenario with 64 server bots, a six-second warm-up and 18 seconds of measurements. The lead build alternates across three rounds. Results retain all twelve attempted launches. An error or insufficient overlap returns a nonzero status.

The driver compares the modification times of each fresh pair of `begin.txt` and `end.txt` markers. Each span must agree with the measured server duration within 100 ms. At least 90% of the longer measurement must overlap. The driver records only offsets from the earliest start in each pair. Use a local filesystem with subsecond timestamp precision and no clock adjustments during the test.

```sh
python3 -B bench/density.py report --input results/density --output rebuilt
python3 -B bench/test_density.py
```

The offline report generator targets [the published release experiment](../docs/MEASUREMENTS.md), including its game version, module version, scenario revision and host CPU count. To regenerate the report from the public data, replace the input with `docs/results/density`. Other hosts can still record trials with `measure` and inspect `summary.json` and the per-process traces. Three pairs at one fixed load cannot establish a hosting capacity limit.

Add `--extended` to both commands for the [42-second follow-up](../docs/DENSITY_42.md). Use a new result directory. The first release series had one pair below 90% shared time. Both the measurement and report commands return 1 for that series and retain its data.

## One-hour exercise with a connected client

[soak.lua](soak.lua) contains the server workload from the [continuous session](../docs/SOAK.md) with additional startup checks. It spawns 16 moving server bots and 12 physics props, respawns the player on death and submits two jobs per second. It overwrites `garrysmod/data/soak_sst.txt` once at the start. Use a disposable Windows dedicated server with no other experiments running. A test server should be password protected and excluded from the public server list.

1. Install the Windows release with Balanced defaults. Set up Sandbox on gm_flatgrass with 32 slots, `-nomaster`, `-noworkshop`, `+sv_lan 1` and `+sv_hibernate_think 1`.
2. With the server stopped, copy the fixture to `garrysmod/lua/autorun/server/` and create an empty `garrysmod/data/enable_sst_soak.txt` marker. Start the server and join with one matching client from the same machine. Keep other players out.
3. The load starts nine seconds after the first player spawns. Move in a circle and keep the client connected for at least 3,620 seconds. Check the one-minute JSON lines marked `[SOAK]` and the dashboard. Disconnect after the 60th complete window and wait for the partial window to be written. Quit the server and retire the test copy.
4. Inspect the JSON lines for missing bots, job errors and long tick intervals. The optional `stats` output gives point observations of server traffic.

This manual run reproduces the server workload. The published experiment also automated the initial tool inputs and circular movement, recorded local host counters about once per second and parsed both game logs. The raw logs can contain user identifiers. Only sanitized observations are included here. To regenerate the published chart and table from those observations, run `python -B bench/soak_report.py --input docs/results/soak.json --output rebuilt` at the repository root.
