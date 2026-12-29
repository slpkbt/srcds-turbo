# Server configuration

The server creates `garrysmod/data/srcds_turbo/config.json` on its first load. Start with the generated file. Use a JSON object and keep a copy of changes. Run `srcds_turbo_reload` in the dedicated server console. Changes apply on that Lua state. A reload clears caches, resets the statistics window, joins the current workers and abandons pending callbacks. Schedule it while idle. Replace binary files only with the server stopped.

## Profiles

| Profile | Behaviour |
|---|---|
| `balanced` | Default. Uses automatic sizing up to two workers. Respects individual overrides. |
| `safe` | Disables query wrappers, compression memoization, timer changes, the hook profiler and workers. Allows observation or disables the guard. The telemetry file uses the game filesystem. |
| `performance` | Raises the **automatic** worker ceiling to four. Useful when independent jobs regularly overlap. Measure the effect on the same hardware. |
| `diagnostics` | Forces hook timing on. Uses normal worker sizing. |
| `custom` | Uses explicit fields with the Balanced defaults for omitted settings. |

Switching the profile does not rewrite the other settings. For example, a positive manual worker count still applies in Performance. A server without job submissions has little reason to raise it.

## Fields

| Setting | Default | Effect |
|---|---|---|
| `profile` | `"balanced"` | Choose a profile from the table. |
| `language` | `"en"` | Set `"ru"` for Russian operator messages. The dashboard language is independent. |
| `workers` | `-1` | A negative value selects automatic sizing. Zero disables workers. A positive limit is capped at eight and at the process CPU count. |
| `precision` | `true` | Windows only. Request a 1 ms timer period while the module is active. This can increase wakeups and power use. It does not change the simulation rate. |
| `queries` | `true` | Reuse eligible exact-class and player-list queries within a tick, with fresh caller-owned arrays. Disable when testing unusual entity lifecycles. |
| `compression` | `true` | Reuse successful single-string compression results with identical inputs, up to 16 entries. |
| `telemetry` | `true` | Publish a dashboard snapshot roughly once per second while the server is ticking. Disabling the file leaves status and event reporting available. |
| `async_export` | `true` | Dispatch snapshot writes to the native pool when available. Set to `false` for nonstandard data mounts or multiple instances sharing a working directory. |
| `profiler` | `false` | Instrument supported Lua hook callbacks. See [scope and cost](PROFILER.md). |
| `guard` | `"observe"` | Choose `"off"`, `"observe"` or `"protect"`. Read [PhysicsGuard](PHYSICS.md) before enabling protection. |

The remaining settings cover physics thresholds, exemptions and recovery. The generated defaults are in [PhysicsGuard](PHYSICS.md#operator-controls). Unknown keys have no effect. A field with an unexpected type uses its default.

With automatic sizing, the pool leaves at least one logical processor outside its worker count. It uses the process affinity seen at module load. On one logical processor this means zero workers. No thread is pinned by the addon. Keep a synchronous fallback for addons using optional jobs.

## Recovery and files

An invalid JSON document or an unknown profile keeps the previous configuration on reload. At startup the module instead uses a conservative fallback. The invalid file stays intact. To regenerate defaults, stop the server, rename the file to `config.before-reset.json` and start again. A managed upgrade keeps a separate configuration backup.

| File under `garrysmod/data/srcds_turbo/` | Use |
|---|---|
| `config.json` | Operator settings |
| `stats.json` | Latest snapshot. A paused or empty server can report stale data. |
| `stats.pending` | Temporary file for native publication |
| `events.txt` | Startup, compatibility, guard and error events |
| `events.previous.txt` | One previous log after rotation at approximately 256 KiB |

The native writer looks for the conventional data directory relative to the server process working directory and checks for the config file. It falls back to the game's DATA mount if the directory is unavailable or a write fails. After a failure the fallback stays active until reload. A busy writer skips a new snapshot. The counters `snapshots`, `skipped_exports`, `write_errors` and `write_ms` are cumulative since worker startup. The monitor never sends server commands.

## Console

| Server console command | Effect |
|---|---|
| `srcds_turbo_status` | Version, profile, cadence, P99 timing source, mean thread CPU, cache hits, queue and module states |
| `srcds_turbo_top` | Highest cumulative time among currently profiled callbacks |
| `srcds_turbo_undo` | Release active temporary damping changes. Select observe mode to prevent new changes. |
| `srcds_turbo_reload` | Read the configuration and rebuild the selected modules |

Player-issued commands are ignored. No RCON port, admin service or new network messages are required.
