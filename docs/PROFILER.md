# Finding expensive GLua hooks

1. Set `"profiler": true` in `garrysmod/data/srcds_turbo/config.json` and run `srcds_turbo_reload` in the server console.
2. Reproduce the slow interaction. Allow two seconds for callbacks registered after startup to appear.
3. Run `srcds_turbo_top`. Check both total time and call count. For example, a cheap per-player callback can consume more time than a slow callback that runs only once.
4. Turn profiling off, reload, then repeat your benchmark. Each measured callback adds two clock reads, a Lua call frame and accounting. Leave diagnostics disabled for ordinary comparisons.

## Interpreting results

The profiler ranks up to ten live callbacks and ten source groups by cumulative **inclusive wall time**. The console shows total milliseconds, completed calls, event, hook ID and source. The full callback rows in `SRCDSTurbo.profiler.stats().top` also contain maximum and mean times. Nested calls can be counted in both parent and child. Waiting in a native function, disk I/O and GC can all appear in a callback's time. A row cannot establish CPU ownership by itself.

[Source information](https://wiki.facepunch.com/gmod/debug.getinfo) identifies addon or gamemode folders when GMod provides them. Paths under the virtual `lua/` root use the first directory as a fallback group. Several addons can share such a directory. Unknown or dynamically generated functions may have no useful path. Keep exported local reports private if hook IDs contain user data.

| Covered events | |
|---|---|
| Server and players | `Tick`, `Think`, `PlayerTick`, `PlayerPostThink`, `PlayerCanHearPlayersVoice` |
| Input and movement | `StartCommand`, `SetupMove`, `Move`, `FinishMove` |
| Entities and physics | `ShouldCollide`, `OnEntityCreated`, `EntityRemoved`, `EntityTakeDamage`, `PhysgunPickup` |

Only ordinary string-keyed Lua callbacks in the stock [hook table](https://wiki.facepunch.com/gmod/hook.GetTable) are eligible. Object-keyed callbacks, gamemode methods, arbitrary Lua functions, timers and native callbacks are outside its scope. Sampling stops at 512 live wrappers. A removed or replaced callback's totals leave the report on the next scan.

## Compatibility

The [stock dispatcher](https://github.com/Facepunch/garrysmod/blob/master/garrysmod/lua/includes/modules/hook.lua) looks up callbacks in a table for each event. The profiler replaces existing values in place, preserving keys and iteration order. Arguments and return values, including trailing nils, pass through unchanged. Errors propagate to the original caller and failed calls do not contribute timing. Stopping restores a slot only when it still holds this profiler's wrapper.

The wrapper is visible to identity comparisons, cached function references, stack inspection and other profilers. Calls through a previously cached original bypass timing. A copied hook table disables profiling, and buckets with custom metatables are skipped. Use one profiler at a time and keep this mode off for custom dispatchers. The VM's [debug hook](https://wiki.facepunch.com/gmod/debug.sethook), which may be used for loop detection, remains untouched.

Run `lua tests/profiler.lua` for the callback contract and lifecycle suite. To run both diagnostics suites on LuaJIT 2.1 with the optional Python package `lupa`, use `python tests/guard_profiler_luajit.py`.
