# Runtime architecture

The server loads one module through `require("srcds_turbo")`. The [autorun](addon/lua/autorun/server/srcds_turbo.lua) checks the version and realm before installing any wrappers. The [binding](native/lua_api.hpp) resolves a small set of Lua 5.1 functions in the already loaded `lua_shared` library. The runtime assumes a single server Lua state. It does not replace LuaJIT, patch a game executable or require a second server plugin.

## A job across two ticks

```text
SRCDS game thread                        C++ pool (0–8 workers)
 ├─ Read world state
 ├─ Validate numbers or bytes
 ├─ Submit copied input ───────────────► Take one queued job
 ├─ Continue simulation                  ├─ Calculate without Lua references
 │                                       └─ Commit a completed result
 ├─ Poll on a later Tick ◄────────────── Completion ring
 ├─ Check expiry and cancellation
 └─ Run callback, validate game objects
```

The [pool](native/core.hpp) admits **16** outstanding public jobs in total, including results waiting to be read. A mutex protects queue indices, ownership transfer and counters. Workers sleep on a condition variable. Calculation and disk writes run outside the mutex. A single spatial batch uses one worker. Several independent batches may overlap. Results enter the completion ring in completion order. At most four are taken in a game tick.

A slow consumer cannot cause an unbounded queue. Submission can fail. A rejected call creates no retry loop. GLua keeps callbacks by numeric ID. The pool owns copied input, its scratch vectors and any numeric output. It receives no entity handles or Lua closures. A deadline limits the usefulness of a result but does not interrupt an active calculation. Callers still need to revalidate ownership and world state. See [the API](docs/API.md).

The separate snapshot slot allows at most one pending or active export. A new write while busy is skipped. A worker can take a waiting snapshot ahead of public jobs. Formatting the JSON remains on the game thread. File I/O uses a temporary file and a same-directory rename on standard server layouts. If native publication cannot operate, [the fallback](docs/CONFIGURATION.md#recovery-and-files) uses the game filesystem. Event messages still append synchronously.

## Lifecycle

| Event | Invariant |
|---|---|
| Module startup | Resolve the running VM and check the version. Workers start only after configuration. |
| World changes | Invalidate eligible lookup results through the existing entity cache callback. Also expire them on a new tick. |
| Map cleanup | Drop callbacks, reject submissions during cleanup and drain abandoned results on later ticks. |
| Cancellation | Discard the Lua callback. The permit becomes available after polling the completion. |
| Configuration reload | Stop the current modules and wait for workers. Restart with new settings. Invalid configuration keeps the previous runtime. |
| Lua refresh | Retire the old public API. A callback that loads a new autorun cannot consume the new pool's results on return. |
| Shutdown | Restore owned wrappers, release active guard changes and the timer request, join workers and discard pending state. Native close also resets the pool. |

Joining still waits for an in-progress job or filesystem operation. Keep the data path local. Do maintenance while the server is empty.

## Costs and visibility

The [native observer](native/module.cpp) records monotonic intervals and calling-thread CPU deltas. On Linux the CPU clock is precise enough to report its percentiles. The Windows observer reports wall-clock interval percentiles and the mean from quantized thread accounting. A 15 ms wall interval on a 66.67 Hz server can include substantial waiting. Neither counter can identify a blocking addon alone.

Measurements are aggregated roughly once a second on the game thread. The optional [hook profiler](docs/PROFILER.md) records eligible Lua callbacks. [PhysicsGuard](docs/PHYSICS.md) keeps a separate account of simulation load. These views overlap. Summing columns will double-count work. The local dashboard reads files, keeps its own history and optionally samples process counters. The game never waits for a dashboard connection.

For cross-build experiments the [benchmark](bench/README.md) uses the same external runner, GLua workload and native counter probe for every server. It can time a vanilla server without loading Turbo. The probe is excluded from both release packages.
