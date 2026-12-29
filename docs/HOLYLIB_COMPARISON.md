# Vanilla, HolyLib and SRCDS Turbo

Use **Vanilla** as the control. Consider **HolyLib** when an addon needs deep engine interfaces or a specific supported engine optimization. **SRCDS Turbo** adds bounded native jobs, repeated-query and compression caches, diagnostics and optional local damping without requiring HolyLib. A feature comparison cannot establish which setup runs faster on a particular server.

## Comparing the same product version

This review pins [HolyLib Release 0.8](https://github.com/RaphaelIT7/gmod-holylib/releases/tag/Release0.8), commit `baf31d3`. Its release notes require the April 2026 network compatibility update and warn about the filesystem module on 64-bit builds. [Upstream's platform notes](https://github.com/RaphaelIT7/gmod-holylib/tree/Release0.8#windows--linux) prioritize Linux dedicated servers. Development builds follow a different game branch. Their performance and compatibility must be recorded separately.

| Workload | Stock SRCDS | HolyLib 0.8 | SRCDS Turbo |
|---|---|---|---|
| Entity lists | [Cached iteration](https://wiki.facepunch.com/gmod/ents.Iterator), engine queries | [Native lists](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/entitylist.cpp) updated by entity lifecycle events | Short-lived copies for repeated eligible queries. Caller-owned tables. |
| Spatial queries | [Sphere vs entity bounds](https://wiki.facepunch.com/gmod/ents.FindInSphere) | Can build on entity lists | Worker-side point queries on explicit snapshots. Different geometry and result type. |
| Physics | [Simulation duration](https://wiki.facepunch.com/gmod/physenv.GetLastSimulationTime) and per-object controls | [Physics validation and lag callbacks](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/physenv.cpp) on Linux | [PhysicsGuard](PHYSICS.md) samples load and can temporarily damp a small group of touching props. |
| GLua timing | [SysTime](https://wiki.facepunch.com/gmod/Global.SysTime), basic profiling by the addon | [VProf integration](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/vprof.cpp) on Linux and Win32 | [Hook timings](PROFILER.md) grouped by source, optional. |
| GC and LuaJIT | Game-supplied VM and GC | [GC diagnostics](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/luagc.cpp), optional [Linux VM replacement](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/luajit.cpp#L31-L32) disabled by default | Retains the game's VM and collection policy. |
| Background work | Selected APIs such as [file.AsyncRead](https://wiki.facepunch.com/gmod/file.AsyncRead) | [Threaded Lua tasks](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/luathreads.cpp#L19) on Linux32, separate async utilities | Native jobs on copied inputs. GLua callbacks stay on the game thread. |
| File search | Game search paths and mounted content | [Path lookup and search caches](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/filesystem.cpp#L35-L68), subject to release warning | Keeps engine mount order and lookup functions. |
| Data compression | [LZMA via util.Compress](https://wiki.facepunch.com/gmod/util.Compress) | [LZ4 and JSON utilities](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/util.cpp) | Reuses exact compressed bytes for repeated eligible inputs. Cold misses use the engine codec. |
| Transmission | Per-recipient replication | [Transmit and packing optimizations](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/networking.cpp#L1442-L1466) with platform gates | Keeps engine replication and update rates. |

### What the executable can actually use

The [module manager](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/module.cpp#L104-L148) checks platform masks and defaults before configuration and command-line overrides. A registered module can still fail to initialize a feature.

- **Windows x64.** The Release 0.8 registration log enabled `entitylist`, `filesystem`, `luagc` and `util`. It classified `physenv`, `networking`, `networkthreading`, `luathreads`, `luajit`, `vprof` and `cvars` as incompatible.
- **Linux x64.** The source permits `physenv`, `networking` and `vprof`. The [networking initialization path](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/networking.cpp#L1454-L1466) sets up change-frame allocation before a 64-bit guard that skips the rest by default.
- **Linux x86.** The [network input thread](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/source/modules/networkthreading.cpp#L18-L34) and Lua threads target this architecture. Neither is evidence for multicore scaling on x64.

## Windows compatibility observations

The dedicated [VDF](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/holylib_win_64.vdf) pointed to `lua/bin/gmsv_holylib_win64.dll`. The binary under test had SHA-256 `118a6d11900e2e6674856fda6d5a138a7f996b91a075eb1b97c403f8517ab37f`.

| App 4020, Windows x64 | Observed with stock plugin settings | Interpretation |
|---|---|---|
| Public, build 27128718 | The loader rejected the DLL. The runner reported `missing_holylib`. | Unavailable. A server that continues without the plugin cannot count as a HolyLib run. |
| x86-64, build 27328237 | Modules registered. Several engine functions including filesystem lookups were unavailable. The plugin logged completion, then the process produced a dump before a benchmark result. | Startup failure on this setup. The log alone cannot attribute a cause. |

These attempts at stock settings contribute **no timing samples**. A missing bar means unavailable. A working build on another platform needs an independent result with its own server version, loaded modules and settings.

### Windows compatibility run

With `-holylib_enable_filesystem 0` on the Windows x86-64 branch, the same Release 0.8 binary reported its marker, completed an eight-bot Sandbox trial and exited with code 0. All eight bots moved. This is a different configuration from the failed default attempt. See the [Windows comparison](WINDOWS_THREE.md) for repeated runs. The game client tests used the separate public branch.

## Linux x86-64 compatibility observations

The comparison can run on the x86-64 branch of App 4020, build **27328237**, with one compatibility adjustment to stable HolyLib. The test isolated the plugin from Turbo and used the [Linux x64 VDF](https://github.com/RaphaelIT7/gmod-holylib/blob/Release0.8/holylib_linux_64.vdf).

| Variant | Observation | Use in comparisons |
|---|---|---|
| Release 0.8, defaults | Startup and orderly shutdown both timed out. Lua did not report a completed run. | Retain as a failed compatibility attempt. |
| Release 0.8 with `-holylib_enable_filesystem 0` | Lua reported 0.8. Eight bots moved in Sandbox on gm_construct. The shutdown hook ran and the process exited with code 0. | Working comparison configuration. Label the disabled filesystem module on every series. |
| [Development workflow 52372892892](https://github.com/RaphaelIT7/gmod-holylib/actions/runs/52372892892) | The loader rejected the plugin. Its dependencies included `libtier0_srv.so` and `libvstdlib_srv.so`. The tested game supplied `libtier0.so` and `libvstdlib.so`. | Unavailable on this install. No library substitutions. |

The working launch kept the crash handler enabled. The startup log marked `entitylist`, `networking`, `physenv` and `vprof` enabled. Several function lookups still failed and the plugin reported incomplete cleanup of the frame snapshot manager during shutdown. This test established basic functionality and process exit, with no guarantee that every optimization ran. The filesystem change follows the [upstream compatibility warning](https://github.com/RaphaelIT7/gmod-holylib/releases/tag/Release0.8). A successful retry alone cannot prove why the initial launch timed out.

Asset fingerprints for `gmsv_holylib_linux64.so` (SHA-256)

| Build | Digest |
|---|---|
| Release 0.8 | `e995edafd246de85aba5c9cb470e0303f66acae3b854ca042134abac833523b7` |
| Development workflow 52372892892 | `ffb57a2fe83c4bc6b8bbe7f160440103654cbf65704d75f3f4b37f60482c4794` |

## Fair retest

1. Start from independent clean installs of the same dedicated build. Match CPU affinity, slots, game content, map, rate, warm-up, scenario and runner version.
2. Record the plugin tag, asset hash and startup output. Require a working server and the expected Lua marker in each run. Keep default, tuned and development builds in separate series.
3. Measure cold and warm file lookup separately. Compare repeated and unique compression inputs. Validate round trips and compare equivalent wire formats. Lower output size and lower CPU time answer different questions.
4. Use both sparse and clustered bot scenes for simulation. Include independent clients for visibility, packet volume and join time. Bots cannot establish the value of a transmission optimization.
5. Keep adverse runs and startup failures in the report. Include a correctness check for map changes, player disconnects and entity reuse.

**Coexistence.** Turbo checks `_HOLYLIB` at configuration, initialization and on subsequent ticks. It disables its query and compression caches when the marker appears. This precaution does not certify that every combination of plugins, platforms and addons is supported. Always evaluate standalone builds first.
