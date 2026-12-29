![SRCDS Turbo for Garry’s Mod Dedicated Server](docs/assets/brand/banner.svg)

[![Build and test](https://github.com/slpkbt/srcds-turbo/actions/workflows/ci.yml/badge.svg)](https://github.com/slpkbt/srcds-turbo/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-73ebc9)](LICENSE)
[![Server targets](https://img.shields.io/badge/server-Windows%20%7C%20Linux%20x64-7bcaff)](docs/INSTALL.md)

**SRCDS Turbo** helps Garry’s Mod server operators find expensive ticks and remove repeated work. A small C++ module and a server-only Lua addon cache common queries, run background jobs and track physics load. Players install nothing. HolyLib is optional.

[Releases](https://github.com/slpkbt/srcds-turbo/releases) · [Install](docs/INSTALL.md) · [Configuration](docs/CONFIGURATION.md) · [Reproduce the tests](bench/README.md)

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

1. Stop the dedicated server. Choose the **server's** x64 platform on the [releases page](https://github.com/slpkbt/srcds-turbo/releases). [Verify](docs/UPDATES.md#verify-a-download) the ZIP and extract it outside the server.
2. Open a terminal in the extracted `SRCDSTurbo` directory. Replace `SERVER` with the directory containing `garrysmod`. Use Python 3.10+ or `python3` on Linux.

```sh
python tools/manage.py install --root "SERVER"
```

3. Start SRCDS, load a map and run `srcds_turbo_status` at the server console. Edit `garrysmod/data/srcds_turbo/config.json` and run `srcds_turbo_reload` while idle to apply changes.

[Manual install and removal](docs/INSTALL.md) · [Updates, signatures and rollback](docs/UPDATES.md)

## Watch a live session

```sh
python dashboard/serve.py --root "SERVER"
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). The optional read-only monitor runs outside the game. Install `psutil` for process memory, CPU and host core charts. The dedicated server runs without an open browser.

[![English monitor showing a dedicated server session](docs/assets/brand/monitor.png)](docs/DASHBOARD.md)

[Russian screenshot](docs/assets/brand/monitor-ru.png) · [Reading the graphs](docs/DASHBOARD.md) · [Hook profiling](docs/PROFILER.md) · [PhysicsGuard](docs/PHYSICS.md)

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

[Engine research](docs/RESEARCH.md) · [Experiments](docs/EXPERIMENTS.md) · [Regression notes](docs/REGRESSIONS.md) · [Benchmark harness](bench/README.md)

## License and credits

Original code is available under the [MIT license](LICENSE). See [third-party notices](THIRD_PARTY.md) for runtime licenses. Thanks to [Facepunch](https://github.com/Facepunch/garrysmod) for Garry’s Mod and its public Lua sources, [Valve](https://github.com/ValveSoftware/source-sdk-2013) for the Source SDK reference, [RaphaelIT7 and contributors](https://github.com/RaphaelIT7/gmod-holylib) for HolyLib and [FPtje and contributors](https://github.com/FPtje/DarkRP) for DarkRP. [GMod Turbo](https://github.com/slpkbt/gmod-turbo) is the companion client project.

---

### Built entirely with AI

SRCDS Turbo was developed entirely by **OpenAI GPT-6** using Codex.

Every line of original code, from the native C++ architecture and multithreading system to the benchmarking framework, interface and documentation, was written by the model.

The development process included autonomous research, implementation, profiling, testing, debugging and iterative optimization.

Project direction and supervision by [slpkbt](https://github.com/slpkbt).
