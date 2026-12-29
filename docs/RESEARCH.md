# Where a dedicated server can save work

The key question is how much work **must finish before the next simulation step**. More worker threads help only when enough independent work can leave that path. An idle game server with spare CPU time may show the same tickrate after a useful optimization.

## Reading the tick

Valve's [Source SDK 2013](https://github.com/ValveSoftware/source-sdk-2013/tree/93cc9fd08e7fcf31c91429bedf205f4d369eadea) is a reference implementation. Facepunch publishes [game scripts](https://github.com/Facepunch/garrysmod/tree/48bccb31365af42b231b329ad0a53e94a6846790), while the dedicated executable has its own implementation. The following is a dependency model. Exact callback order and timing boundaries require measurement on the installed binary.

| Stage | Dependency | Decision |
|---|---|---|
| Commands and game events | Player state, current game mode, previous callbacks | Keep callback dispatch, return values and authoritative mutations on the game thread. |
| Entity thinking and physics | Current entity list, contacts, deferred removals, simulation clock | Inspect physics after a step. Avoid parallel calls into live objects. |
| Post-think and cleanup | Entities marked for deletion, queued effects and events | Invalidate cached reports when the world changes. Check the creation ID when an action outlives the current step. |
| Visibility and replication | Recipient state, references, visible areas, reliable ordering | Preserve engine transmission. Reuse identical immutable inputs to an addon codec. |
| Jobs on copied inputs | Owned bytes or positions plus an explicit query list | Independent workers can compute spatial results and checksums. A later tick delivers results to GLua. |
| Presentation | Finished statistics | A separate dashboard reads snapshots. Rendering does no work on the game thread. |

In the SDK, [GameFrame](https://github.com/ValveSoftware/source-sdk-2013/blob/93cc9fd08e7fcf31c91429bedf205f4d369eadea/src/game/server/gameinterface.cpp#L1197-L1260) runs pre-think work, simulation, post-think, events and entity cleanup. [Physics_RunThinkFunctions](https://github.com/ValveSoftware/source-sdk-2013/blob/93cc9fd08e7fcf31c91429bedf205f4d369eadea/src/game/server/physics_main.cpp#L2030-L2088) copies the work list and restores shared simulation time for each entity. This pattern gives a stable iteration list while the entities themselves still interact. [CheckTransmit](https://github.com/ValveSoftware/source-sdk-2013/blob/93cc9fd08e7fcf31c91429bedf205f4d369eadea/src/game/server/gameinterface.cpp#L2480-L2524) also needs each recipient's context. See Valve's [networking overview](https://developer.valvesoftware.com/wiki/Source_Multiplayer_Networking) for background terminology.

## Measuring the right quantity

- **Cadence.** [Tick](https://wiki.facepunch.com/gmod/GM:Tick) fires once per tick. [Think](https://wiki.facepunch.com/gmod/GM:Think) can run once per processed frame during lag. A timer around successive ticks includes waiting, descheduling and work outside the hook. Empty servers can hibernate. Keep that setting identical when comparing runs.
- **CPU time.** [GetThreadTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes) reports accumulated user and kernel time. Its 100 ns representation promises no equivalent sampling resolution. Linux offers a [per-thread CPU clock](https://man7.org/linux/man-pages/man3/clock_gettime.3.html). A delta between two callbacks covers all execution by that thread between them. It omits stalls off CPU.
- **Simulation.** [physenv.GetLastSimulationTime](https://wiki.facepunch.com/gmod/physenv.GetLastSimulationTime) gives one global duration. A contact list contains no reliable attribution of time to individual props. [PhysicsGuard](PHYSICS.md) requires repeated local evidence and defaults to observation.
- **Scripting.** [SysTime](https://wiki.facepunch.com/gmod/Global.SysTime) is suitable for measuring short intervals. The [hook profiler](PROFILER.md) measures inclusive duration. A hot callback may spend time in traces, disk access or collection. [LuaJIT's profiler notes](https://luajit.org/ext_profiler.html) explain the ambiguities introduced by inlining. A standalone LuaJIT facility may be unavailable in the game's embedded VM.
- **Scheduling.** A [Windows timer resolution request](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timebeginperiod) can affect wait precision and energy use. It cannot reduce the cost of entity simulation. Evaluate the distribution of wake delays and CPU time separately.

## Real addon behavior

### Sandbox

The [stock iterator implementation](https://github.com/Facepunch/garrysmod/blob/48bccb31365af42b231b329ad0a53e94a6846790/garrysmod/lua/includes/extensions/entity_iter.lua) already caches entity and player arrays. Its invalidation callback runs before creation hooks and after removal hooks. Existing code that expects a mutable [player.GetAll](https://wiki.facepunch.com/gmod/player.GetAll) table still needs a fresh array. Test same-tick creation, removal and caller edits when reusing results.

The [widget library](https://github.com/Facepunch/garrysmod/blob/48bccb31365af42b231b329ad0a53e94a6846790/garrysmod/lua/includes/modules/widget.lua#L134-L166) registers player processing when a widget appears and removes it when the last one goes away. Disabling the hook globally would break active widgets. [Facepunch's optimization guide](https://wiki.facepunch.com/gmod/optimizationTips) covers cached iteration, memory churn and reducing redundant work.

### DarkRP

The [voice radius timer](https://github.com/FPtje/DarkRP/blob/b73f60e9fae982ce11c18e7cb27dc560f76b4c5b/gamemode/modules/base/sv_gamemode_functions.lua#L299-L426) uses a spatial grid and [human players](https://wiki.facepunch.com/gmod/player.GetHumans). A bot-only run misses this proximity workload. The grid already narrows candidates, while actual room traces require current game geometry.

The [variable replication path](https://github.com/FPtje/DarkRP/blob/b73f60e9fae982ce11c18e7cb27dc560f76b4c5b/gamemode/modules/base/sv_entityvars.lua#L33-L105) has observable hooks and optional recipient lists. Equal values can have different recipients and side effects. Caching an encoded string is easier to validate than suppressing a call to that path.

### Wiremod

Expression 2's [tick dispatcher](https://github.com/wiremod/wire/blob/873dda0a527f3f9345dd65670780db546e4c32c6/lua/entities/gmod_wire_expression2/core/gametick.lua#L31-L48) runs registered chips and dispatches a tick event. The [find library](https://github.com/wiremod/wire/blob/873dda0a527f3f9345dd65670780db546e4c32c6/lua/entities/gmod_wire_expression2/core/find.lua#L382-L446) applies chip-specific filtering. Stock [sphere queries](https://wiki.facepunch.com/gmod/ents.FindInSphere) check entity bounds. A point query can miss the edge of a large prop, so the worker API accepts explicit points and has separate semantics. Reviewing this path establishes a test case. It does not certify Wiremod compatibility.

## Choosing a parallel boundary

A bounded queue handles bursts without making GLua wait on a worker at the end of each tick. Completion order can differ from submission order. Keep callbacks small, enforce deadlines and validate object identity before applying a result. A single large job still occupies one worker. Splitting it adds scheduling, fan-in and cancellation costs. Compare end-to-end latency and main-thread time including snapshot creation.

Small sets favor direct scans. Many queries over one immutable point set can amortize the cost of building a spatial index. Benchmark clustered and uniform data, large radii and degenerate distributions. Use a brute-force oracle for exact counts, nearest-index ties and boundary points.

The server owns the Lua state, virtual filesystem and [SQLite API](https://wiki.facepunch.com/gmod/sql.Query). A worker cannot assume it can reuse the game's connections. [SQLite threading modes](https://www.sqlite.org/threadsafe.html) depend on how the library and connection were configured. Independent file reads may benefit from [file.AsyncRead](https://wiki.facepunch.com/gmod/file.AsyncRead) where the caller accepts asynchronous delivery.

## What carried over from related projects

[GMod Turbo 7.0](https://github.com/slpkbt/gmod-turbo/tree/v7.0.0) separates profiles, measurements and recovery from the optimizations. Its renderer and client loading path operate in a different process. Client FPS results cannot predict SRCDS capacity. [HolyLib](HOLYLIB_COMPARISON.md) provides deeper engine integrations with explicit per-platform limits. This project uses its own module, lifecycle, workers and GLua code.

See the [issue catalog](REGRESSIONS.md) and [testable hypotheses](EXPERIMENTS.md) for follow-up experiments.
