# Compatibility

SRCDS Turbo 1.0.0 targets a **64-bit Garry’s Mod dedicated server**. Match the server executable, game branch and operating system when comparing results. Desktop architecture alone is insufficient.

| Platform | Scope of evidence |
|---|---|
| Linux x86-64, App 4020 x86-64 branch 27328237 | Dedicated server on Ubuntu 24.04 under WSL2. Sandbox, DarkRP, active bots, synthetic jobs and map transitions. See [measurements](MEASUREMENTS.md). |
| Windows x64, App 4020 public 27128718 | Private LAN session with the matching game client. See [client checks](CLIENT_QA.md). |
| Windows x64, App 4020 x86-64 branch 27328237 | Dedicated server CPU affinity experiments. See [Windows observations](WINDOWS.md). |
| Linux on bare metal, other branches and future updates | Retest on the target host. WSL2 and a specific Steam build do not establish every hosting environment. |
| 32-bit servers, ARM, listen servers and other Source games | Unsupported. |

The Linux package targets glibc 2.28 on x86-64. The game and its other libraries can impose newer requirements. Use the original launcher and loader paths. Keep the Linux module's `.dll` suffix. Binary modules need a host that allows files in `garrysmod/lua/bin`. An addon-only hosting panel or Workshop subscription cannot install this package.

### Windows process affinity

Leave the process on its normal CPU set. The eight-efficiency-core-only mask on the i5-13600KF **failed shutdown validation** on the x86-64 branch. Affected runs reached the Lua shutdown hook and still needed forced cleanup. Both Vanilla and Turbo showed the issue. A separate experiment also recorded one timeout on the full mask with the Windows timer request disabled. Neither the addon nor its installer sets process affinity. A manual worker limit controls only the size of the pool. See [the controlled retest](SHUTDOWN.md).

## Other addons

- **HolyLib.** Independent operation is the usual setup. Detection of `_HOLYLIB` disables the player, class and compression caches. The native queue, diagnostics and guard remain available. The Linux coexistence check used HolyLib 0.8 with its filesystem module disabled. See [compatibility observations](HOLYLIB_COMPARISON.md). Check each plugin’s actual feature set before combining them.
- **GMod Turbo.** Client and server versions have independent installers, lifecycles and update policies. No client binary, client Lua download or matching client version is required by the server module.
- **Hook libraries.** The optional [profiler](PROFILER.md) needs a compatible hook table. Custom dispatch, stack inspection, cached function identities or direct table edits can make attribution incomplete. Keep profiling off during normal performance comparisons.
- **Custom entity lifecycles.** Use `"queries": false` in the configuration if other code changes class identity in place, interferes with the iterator invalidation callback or relies on a custom native replacement. To bypass a suspected compression conflict, set the compression flag to false. See [configuration](CONFIGURATION.md).
- **Physics and ownership.** [PhysicsGuard](PHYSICS.md) starts in observe mode. Test protections on the same ownership and constraint addons before enabling them. The guard never infers a disciplinary action from a pressure sample.

## Deployment checks

1. Stage the same game branch, gamemode and content in a private copy. Keep log files and the data directory separate for each instance.
2. Load a map, run `srcds_turbo_status`, then check the version, selected profile, detected modules and worker count. Make sure `stats.json` updates during play.
3. Join, spawn, move and interact with the map. Test the addons that create, remove and enumerate entities. Reconnect, clean up and change maps.
4. Compare timing on the same scenario. If a problem appears, start with Safe. Re-enable one feature at a time. A profile change waits for current workers and discards pending callbacks.
5. Stop the server before [removal](INSTALL.md#removing-the-runtime) or [rollback](UPDATES.md#rollback). If the game no longer exposes the expected Lua ABI after an update, use a compatible module build.

For separate server instances, use a private working directory and data path per process. If a hosting panel launches all copies in a shared working directory, set `"async_export": false`. For containers, limit the CPU set explicitly or choose a manual worker count. CPU quotas and scheduler weights can be narrower than the affinity mask seen by the process.
