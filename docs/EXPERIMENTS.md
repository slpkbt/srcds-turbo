# 48 hypotheses for dedicated server performance

These are engineering questions and ways to reject them. **Implemented** identifies a mechanism in the source. **Probe** identifies a candidate experiment. **Avoid** records a reason to leave a global change out of the product. None of these labels implies a measured speedup.

For each A/B test, change one factor, alternate run order, keep gameplay checks and report every run. Record wall time, main-thread CPU, P99, output equality and extra memory. Charge setup, copying, queueing and completion to the path that uses them. An optimization that changes a required result fails even if its timing improves.

## Entity queries

The [stock iterators](https://github.com/Facepunch/garrysmod/blob/48bccb31365af42b231b329ad0a53e94a6846790/garrysmod/lua/includes/extensions/entity_iter.lua) and [Turbo query code](../addon/lua/srcds_turbo/queries.lua) have different ownership contracts. [#6392](https://github.com/Facepunch/garrysmod-issues/issues/6392) gives a reason to measure repeated enumeration separately.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 1 | Repeating the same exact class query can justify keeping a copy for one tick. | **Implemented.** Sweep queries per class from 1 to 64. Locate the crossover after copying. |
| 2 | An empty result may be cheaper to reuse than a full one. | **Probe.** Vary match density and add a matching prop halfway through a tick. Require immediate visibility. |
| 3 | Deferring cache admission until the second request could cut single-use allocation. | **Probe.** Replay a mixture of one-off and frequent keys. Compare allocations, misses and P99. |
| 4 | Invalidating all class results on unrelated entity churn may waste hits. | **Probe.** Spawn unrelated entities and compare full invalidation with a class-aware oracle. Reject any stale result during creation. |
| 5 | Sharing an array across callers saves a copy but exposes mutations. | **Avoid.** Sort and remove entries in the first result. Verify the next caller sees the original ordered set. |
| 6 | Wildcards make exact per-name invalidation ambiguous. | **Avoid.** Compare wildcard, exact and mixed-case patterns against the engine during entity reuse. |

## Native job scheduling

The [pool](../native/core.hpp) owns inputs and results. The [Lua bridge](../native/module.cpp) pays for both argument extraction and result conversion.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 7 | Counting unread results against queue capacity bounds retained bytes under a slow consumer. | **Implemented.** Pause polling, fill the queue, check rejection and memory, drain and verify admission resumes. |
| 8 | Checking for a permit before copying arguments can lower overload cost. | **Probe.** Submit maximum-size requests to a full queue. Compare rejected-call CPU and retained memory. |
| 9 | Rotating the starting slot during polling could prevent a ready result from waiting behind younger jobs. | **Probe.** Sustain arrivals while polling one item at a time. Bound the oldest completed item's age. |
| 10 | Small checksum jobs might wait behind large spatial batches. | **Probe.** Mix both at a fixed rate. Compare FIFO and weighted queues, including worst spatial delay. |
| 11 | A callback time budget could outperform a fixed completion count when result sizes vary. | **Probe.** Alternate one-row and large result sets. Measure P99 and outstanding age together. |
| 12 | Work stealing adds little for short jobs drawn from one shared queue. | **Probe.** Compare one queue to per-worker deques at fixed CPU counts. Include idle wakeups and lock wait. |

## Spatial work

[Engine spheres use entity bounds](https://wiki.facepunch.com/gmod/ents.FindInSphere). Turbo's [point index](../native/core.hpp) can answer independent questions on an explicit snapshot.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 13 | Small batches spend more building an index than scanning points. | **Implemented.** Compare both algorithms around the switch point, charging tree construction. |
| 14 | An index can lose on huge radii because both branches remain reachable. | **Probe.** Compare radii covering 1%, 50% and 100% of a fixed scene. Require identical counts and nearest indices. |
| 15 | Choosing the widest axis could reduce wasted splits in flat maps. | **Probe.** Compare floors, corridors and a uniform cube at equal point counts. Include split cost. |
| 16 | A regular grid may beat the tree for uniform player-radius checks. | **Probe.** Reuse the same grid width in open and crowded rooms. Count candidate pairs and empty-cell visits. |
| 17 | A shared snapshot could amortize Lua extraction across independent consumers. | **Probe.** Share one immutable batch between two and eight consumers. Reject results after an epoch change. |
| 18 | Substituting point distance for stock sphere queries changes gameplay. | **Avoid.** Query the edge of a long prop whose center falls outside the sphere. Compare engine and point results. |

## GLua and network preparation

[DarkRP variable delivery](https://github.com/FPtje/DarkRP/blob/b73f60e9fae982ce11c18e7cb27dc560f76b4c5b/gamemode/modules/base/sv_entityvars.lua#L33-L105), [Wiremod tick processing](https://github.com/wiremod/wire/blob/873dda0a527f3f9345dd65670780db546e4c32c6/lua/entities/gmod_wire_expression2/core/gametick.lua#L31-L48) and the [stock codec](https://wiki.facepunch.com/gmod/util.Compress) have distinct semantics.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 19 | Repeated immutable payloads can bypass repeated compression work. | **Implemented.** Compare cold, repeated and all-unique byte strings with embedded zeros. Check byte equality and decompression. |
| 20 | A fixed cache can cycle through one more key than its capacity and miss every time. | **Probe.** Replay capacity minus one, capacity and capacity plus one keys. Compare FIFO with frequency-based admission. |
| 21 | Replacing a codec could shrink time while breaking existing decoders. | **Avoid.** Decode on an unmodified client and compare original payloads and byte counts. |
| 22 | Identical DarkRP values can target distinct recipient sets. | **Avoid.** Send equal values to disjoint recipients in a controlled test. Check hook order and who actually received them. |
| 23 | A single Wiremod hook can hide a small number of expensive chips. | **Probe.** Fix the chip count and vary active chips. Correlate hook time with chip-level accounting. |
| 24 | Human voice checks can dominate a crowded room even when a bot-only test looks cheap. | **Probe.** Compare the [human-only grid](https://github.com/FPtje/DarkRP/blob/b73f60e9fae982ce11c18e7cb27dc560f76b4c5b/gamemode/modules/base/sv_gamemode_functions.lua#L340-L426) with spread-out clients. Count traces and validate hearing permissions. |

## Physics and stability

The [physics timing API](https://wiki.facepunch.com/gmod/physenv.GetLastSimulationTime) is global. The [guard](PHYSICS.md) has to gather local evidence separately.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 25 | Limiting bodies inspected per tick should reduce inspection spikes. | **Implemented.** Sweep scene sizes. Measure worst inspection cost and age of the oldest observation. Include list creation. |
| 26 | Examining contact snapshots only during warnings can cut quiet-scene allocation. | **Implemented.** Compare snapshot counts and Lua memory under quiet and active motion. |
| 27 | Requiring repeated contact with the same peer can reject short impacts. | **Implemented.** Alternate peers in the controller fixture. No change should occur until evidence persists. |
| 28 | Independent pickup records can handle [multiple holders](https://github.com/Facepunch/garrysmod-issues/issues/2046). | **Implemented.** Simulate an early drop, stale drop and disconnect with the global held flag false. Verify exemption until the last release. |
| 29 | Staggered recovery may reduce repeated alarms. | **Implemented.** Feed matched pressure traces with oscillation around the threshold. Count transitions and outstanding changes. |
| 30 | Restoring every saved coefficient can overwrite a later addon edit. | **Avoid.** Change just one coefficient during a lease. Check that undo preserves it and restores the untouched one. |

## Measurement and operations

The [hook profiler](PROFILER.md) reports inclusive time. [Per-thread CPU accounting](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes) and [tick intervals](https://wiki.facepunch.com/gmod/GM:Tick) answer different questions.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 31 | Clock quantization can make short CPU percentiles misleading. | **Probe.** Histogram nonzero deltas and compare their sum with thread CPU over a much longer interval. |
| 32 | Exporting metrics can create a periodic tail spike. | **Probe.** Compare export on and off. Align long ticks with the snapshot sequence and measure file-write time. |
| 33 | Rapid growth in queue age can precede a tick deadline miss. | **Probe.** Track oldest unfinished work against future misses. Evaluate false alarms on independent runs. |
| 34 | Combining per-window P99 values loses tail information. | **Avoid.** Concatenate raw samples from unequal windows and compare the true P99 to an average of window percentiles. |
| 35 | Separating source groups can identify a single hot addon sooner. | **Implemented.** Add a known-cost hook and a nested hook. Verify rank and account for double counting. |
| 36 | High-cardinality Prometheus labels can cost more memory than the exported values. | **Probe.** Convert saved snapshots offline using stable module labels only. Compare series counts with per-hook labels in a local Grafana test. |

## Storage, maps and memory

[Map shutdown](https://wiki.facepunch.com/gmod/GM:ShutDown), [asynchronous reads](https://wiki.facepunch.com/gmod/file.AsyncRead), [SQLite transactions](https://wiki.facepunch.com/gmod/sql.Begin) and [userdata collection](https://github.com/Facepunch/garrysmod-issues/issues/7131) each have distinct lifetime constraints.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 37 | Residual memory growth can be distinguished from warming caches by repeating the same two maps. | **Probe.** Fit a trend to post-settle private bytes after discarding the first map pair. Compare handles and Lua memory. |
| 38 | Explicit disconnect cleanup may bound session tables more effectively than weak entity keys. | **Implemented.** Repeat pickup and disconnect cycles in the guard fixture. Check that no removed session keeps a prop exempt. |
| 39 | Async reads help only when results can arrive later. | **Probe.** Queue independent local reads and measure time to first required result, callback age and total throughput. |
| 40 | Grouping independent SQLite writes can reduce transaction stalls. | **Probe.** Use a disposable database, compare row-by-row commits to batches, then verify rollback and ordering. |
| 41 | Negative file lookup caches risk stale misses after remount. | **Avoid.** Compare identical paths across separate mount roots, then add and remove one source. Require exact stock precedence. |
| 42 | Reusing temporary numeric buffers might reduce userdata collection pauses. | **Probe.** Run a matched geometric calculation with temporary vectors and scalar arrays. Include conversion cost and object retention. |

## Host density

The [worker limit](../native/module.cpp) and [Windows timer period](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timebeginperiod) affect the process as well as the individual job. Keep the map, game mode, bot script, tickrate and warm-up identical in both instances. Run isolated servers with separate data directories. Count aggregate stable load only when **each** instance passes the same latency and correctness criteria.

| # | Hypothesis and basis | Decision and discriminating test |
|---:|---|---|
| 43 | Separate physical cores may serve two busy game threads better than sibling logical CPUs. | **Probe.** Compare SMT siblings with distinct cores on the same processor. Record both instances' P99 and CPU. |
| 44 | Background work on efficiency cores could free performance cores for simulation. | **Probe.** Map CPU topology first. Compare matched affinity sets, callback delay and main-thread CPU at equal offered load. |
| 45 | More workers may reduce total throughput when two instances compete. | **Probe.** Sweep worker limits on each server. Plot the worse P99 alongside combined completed jobs. |
| 46 | Synchronized status writes may align slow ticks. | **Probe.** Compare aligned and staggered telemetry at fixed frequency. Check whether stalls coincide across processes. |
| 47 | Docker CPU quotas can constrain throughput more than affinity masks suggest. | **Probe.** Compare a cpuset-only container to the same set under a CPU quota. Record throttled time and task backlog. |
| 48 | A shorter Windows timer period may improve waiting accuracy on an idle host yet add contention at density. | **Probe.** Repeat one- and two-instance tests with the setting on and off. Compare achieved rate, CPU and missed deadlines per instance. |
