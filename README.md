![SRCDS Turbo for Garry’s Mod Dedicated Server](docs/assets/brand/banner.svg)

[![Build and test](https://github.com/slpkbt/srcds-turbo/actions/workflows/ci.yml/badge.svg)](https://github.com/slpkbt/srcds-turbo/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-73ebc9)](LICENSE)
[![Server targets](https://img.shields.io/badge/server-Windows%20%7C%20Linux%20x64-7bcaff)](docs/INSTALL.md)

**SRCDS Turbo** helps Garry’s Mod server operators find expensive ticks and remove repeated work. A small C++ module and a server-only Lua addon cache common queries, run background jobs and track physics load. Players install nothing. HolyLib is optional.

[**Download 1.0.0**](https://github.com/slpkbt/srcds-turbo/releases/tag/v1.0.0) · [Install](docs/INSTALL.md) · [Configuration](docs/CONFIGURATION.md) · [Benchmarks](BENCHMARKS.md) · [Changelog](CHANGELOG.md)

On [Windows with 64 bots](docs/WINDOWS_THREE.md), the P99 interval between ticks fell from **28.38 to 15.39 ms** with Turbo. This includes waiting. On [Linux under WSL2](docs/MEASUREMENTS.md), repeated GLua queries took **22% less time**, saving **3% CPU across the whole tick** in that scene. In plain Sandbox with 128 bots, Turbo used 1.6% more game-thread time than Vanilla.

## What changes on a server?

| Work | Behaviour with Balanced defaults |
|---|---|
| Repeated lookups | Eligible class and player queries can reuse results within a tick. Each caller gets its own array. |
| Repeated compression | Identical eligible strings can reuse the engine's compressed bytes. Unique inputs still pay for compression. |
| Server timing | On Windows, request a 1 ms timer period. On both platforms, track actual cadence and game-thread CPU time separately. |
| Disk writes | A worker writes completed dashboard snapshots on standard directory layouts. |
| Physics | Observe simulation costs and report sustained pressure. Temporary damping requires an explicit opt-in. |
| Addon jobs | Submit independent point searches or checksums from GLua. Receive the result on a later tick. |

[HolyLib](docs/HOLYLIB_COMPARISON.md) exposes additional engine APIs and platform-specific optimizations. Turbo runs independently. When it detects HolyLib, it disables its query and compression wrappers to avoid overlap.

## Install

**[Windows x64](https://github.com/slpkbt/srcds-turbo/releases/download/v1.0.0/SRCDSTurbo-win64.zip)** · **[Linux x86-64](https://github.com/slpkbt/srcds-turbo/releases/download/v1.0.0/SRCDSTurbo-linux64.zip)** · [Checksums and signatures](https://github.com/slpkbt/srcds-turbo/releases/tag/v1.0.0)

1. Stop the dedicated server. Choose the **server's** x64 platform on the [releases page](https://github.com/slpkbt/srcds-turbo/releases). [Verify](docs/UPDATES.md#verify-a-download) the ZIP and extract it outside the server.
2. Open a terminal in the extracted `SRCDSTurbo` directory. Replace `SERVER` with the directory containing `garrysmod`. Use Python 3.10+ or `python3` on Linux.

```sh
python tools/manage.py install --root "SERVER"
```

3. Start SRCDS, load a map and run `srcds_turbo_status` at the server console. Edit `garrysmod/data/srcds_turbo/config.json` and run `srcds_turbo_reload` while idle to apply changes.

[Manual install and removal](docs/INSTALL.md) · [Updates, signatures and rollback](docs/UPDATES.md)

## How much time does it save?

### Windows cadence

With 64 moving bots in Sandbox, the median P99 interval was **28.385 ms** on Vanilla, **28.393 ms** with HolyLib 0.8 (filesystem disabled) and **15.392 ms** with Turbo. All three averaged close to 66.67 Hz. Turbo used more mean game-thread cycles than Vanilla. This test measures consistency between ticks. [Five runs per build](docs/WINDOWS_THREE.md) · [Timer on and off](docs/TIMER.md).

[![P99 tick interval on Windows](docs/assets/bench/windows3/interval-p99-ms.svg)](docs/WINDOWS_THREE.md)

### Linux CPU time

The first release comparison covers **198 Linux dedicated-server launches**. These figures are medians of five launches on an i5-13600KF under WSL2. Lower is better. HolyLib 0.8 required its filesystem module to be disabled on this host.

| Time in milliseconds | Vanilla | HolyLib · FS off | SRCDS Turbo |
|---|---:|---:|---:|
| GLua query loop alone · 32 bots | 0.412 | 0.437 | **0.321** |
| Whole tick CPU in that scene | 1.484 | 1.540 | **1.440** |
| Mixed physics and GLua · 64 bots | 3.378 | 3.394 | **3.139** |
| DarkRP tick CPU · 96 bots | **3.403** | 3.569 | 3.441 |
| Sandbox tick CPU · 128 bots | **3.950** | 4.051 | 4.014 |
| Sandbox P99 CPU · 128 bots | 5.655 | 5.697 | **5.619** |

Small differences can fall within run-to-run variation. Movement varied across the mixed and high-load scenes. All 128 bots moved in each of Turbo's five slot-limit trials. Some bots stayed in place on other builds and in a separate 100-bot Turbo trial. The CPU budget was ample throughout. These tests cannot predict a human player limit.

[![Measured tick CPU from zero to 128 bots](docs/assets/bench/matrix/thread-avg-ms.svg)](docs/MEASUREMENTS.md#sandbox-bot-sweep)

The sweep above uses one launch per point. For repeated comparisons, inspect the [full tables and ranges](docs/MEASUREMENTS.md). The separate [physics test](docs/GUARD_COST.md) found that observing physics can add work. The [native throughput test](docs/POOL.md) measures multiple independent requests in flight. A worker result can take an extra tick to reach Lua.

[Windows core placement](docs/WINDOWS.md) · [One hour with a real client](docs/SOAK.md) · [Client joins and FPS](docs/CLIENT_QA.md) · [Two simultaneous servers](docs/DENSITY_42.md) · [Raw data](docs/results/) · [Run your own tests](bench/README.md)

## Watch a live session

```sh
python dashboard/serve.py --root "SERVER"
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). The optional read-only monitor runs outside the game. Install `psutil` for process memory, CPU and host core charts. The dedicated server runs without an open browser.

[![English monitor showing a dedicated server session](docs/assets/brand/monitor.png)](docs/DASHBOARD.md)

[Russian screenshot](docs/assets/brand/monitor-ru.png) · [Reading the graphs](docs/DASHBOARD.md) · [Hook profiling](docs/PROFILER.md) · [PhysicsGuard](docs/PHYSICS.md)

## Compatibility and limits

**Windows hosts with hybrid CPUs** should leave the normal process affinity in place. With SRCDS restricted to the eight efficiency cores, both Vanilla and Turbo sometimes hung after `quit`. With all processors available both exited cleanly in five matched repeats. A separate experiment with the timer turned off also had an exit timeout at full affinity. Its first timer-on trial recorded a 662 ms interval. [Details and raw observations](docs/SHUTDOWN.md).

Use a dedicated x64 process. The Linux build targets glibc 2.28. Windows and Linux use different game branches in parts of the test campaign. Review the [tested builds](docs/COMPATIBILITY.md), [Windows topology data](docs/WINDOWS.md) and [long session](docs/SOAK.md) before rollout. A hosting plan must permit native server modules. Custom hooks and entity lifecycles can affect caching and profiling.

## FAQ

**Will this help an empty or lightly scripted server?**

Instrumentation costs CPU and memory. A server already hitting its target rate with little repeated work may see no improvement. Compare the same map and addons under load before changing worker counts.

**Does it run physics or Lua on all cores?**

The game thread owns the VM, entities and simulation. Workers handle immutable snapshots. [The addon API](docs/API.md) explains the queue limits, cancellation and the cost of waiting for a later tick.

**Can I use it on a rented server?**

The host must allow native x64 server modules. The dashboard is optional. The console supports configuration reloads, status, profiling and undo without an external administration service.

**Does it change the game?**

The runtime preserves tickrate, network update settings, simulation steps and slot count. [Protect mode](docs/PHYSICS.md) can temporarily change damping on qualifying props. It is off by default.

## Development

Use Zig 0.17.1 with Python 3.10+ and run `python tools/build.py`. See [building and testing](docs/BUILD.md) for CMake, native differential tests, LuaJIT tests and live server checks.

[Architecture](ARCHITECTURE.md) · [Optimization choices](docs/OPTIMIZATIONS.md) · [Engine research](docs/RESEARCH.md) · [Experiments](docs/EXPERIMENTS.md) · [Regression notes](docs/REGRESSIONS.md) · [Benchmark harness](bench/README.md)

## License and credits

Original code is available under the [MIT license](LICENSE). See [third-party notices](THIRD_PARTY.md) for runtime licenses. Thanks to [Facepunch](https://github.com/Facepunch/garrysmod) for Garry’s Mod and its public Lua sources, [Valve](https://github.com/ValveSoftware/source-sdk-2013) for the Source SDK reference, [RaphaelIT7 and contributors](https://github.com/RaphaelIT7/gmod-holylib) for HolyLib and [FPtje and contributors](https://github.com/FPtje/DarkRP) for DarkRP. [GMod Turbo](https://github.com/slpkbt/gmod-turbo) is the companion client project.

---

### Built entirely with AI

SRCDS Turbo was developed entirely by **OpenAI GPT-6** using Codex.

Every line of original code, from the native C++ architecture and multithreading system to the benchmarking framework, interface and documentation, was written by the model.

The development process included autonomous research, implementation, profiling, testing, debugging and iterative optimization.

Project direction and supervision by [slpkbt](https://github.com/slpkbt).
