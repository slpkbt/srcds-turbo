# Choosing an optimization

Start with the workload that consumes a meaningful share of the tick. A high cache hit count is useful only when the avoided work costs more than lookup and copying.

| Mechanism | Potential benefit | Cost or failure mode |
|---|---|---|
| Repeated class queries | Avoid a second engine search for a class during the same cache epoch. | The first eligible call copies its result. Each hit returns a fresh array. Churn and large result sets reduce reuse. |
| Repeated player lists | Reuse the player snapshot across unrelated callbacks. | Copying a long list in Lua can cost more than a stock call. Addons able to use the native game iterator directly should also measure that route. |
| Compression reuse | Skip repeated compression of identical immutable strings. | Unique payloads still pay for lookup. Existing encoded bytes and inputs occupy memory. |
| Indexed point queries | Prune distant subsets during large batches of radius counts and nearest-point searches. | Construction, marshalling and delayed delivery make small or time-critical queries poor candidates. |
| Background CRC-32 | A large independent checksum can leave the current tick. | A short string rarely justifies copying and waiting for a callback. CRC-32 detects accidental changes only. |
| Snapshot writer | Keep normal dashboard file writes off the critical thread. | Serialization stays on the main thread. A slow write can occupy a worker. Unusual data mounts may require synchronous export. |
| Windows timer request | Improve wake-up granularity when the timer policy is the limiting factor. | Higher wake-up frequency may cost power. Scheduling jitter and simulation work remain. |

## Automatic reuse

[Query wrappers](../addon/lua/srcds_turbo/queries.lua) install only on eligible native functions. A pre-existing Lua wrapper takes precedence. Query reuse also requires the game's invalidation callback. Detection of HolyLib disables both query and compression reuse. Stopping Turbo only restores a wrapper that Turbo still owns.

- A class key must be a single string of 1–96 letters, digits or underscores. Cache at most 64 distinct keys with arrays of up to 256 results each per epoch. Wildcards pass through. The player path applies only to a zero-argument call.
- A simulation tick change or the game's entity invalidation callback retires the cached lists. If invalidation occurs during a call, the result is returned without caching. The cache does not change an entity's lifetime or guarantee that a reference remains valid after the call.
- Single-argument `util.Compress` calls on 128–65,536 byte strings are eligible. Keep up to 16 successful results of at most 65,536 bytes each in a circular cache. That bounds retained payload data to about 2 MiB before table and allocator overhead. Unique strings, changed arguments and unsuccessful results create no reusable hit.

To isolate a possible addon conflict, try the Safe profile. Next try Balanced with only `queries` or only `compression` disabled. Compare the actual return values and gameplay first, then measure the main thread on the same workload.

## Native spatial jobs

A batch with at least 128 points and 48 queries builds an array-backed balanced k-d tree. Median partitions rotate between three axes. The split coordinate is stored before partitioning children so later rearrangements cannot change the cut. Leaf ranges contain at most 24 points. When a sphere touches the plane, both sides remain eligible. Equal distances use original input order as the tiebreaker. Smaller batches scan the point array directly.

The tree is local to one job. A new snapshot cannot observe a partly rebuilt index. Search cost depends on distribution. Large overlapping radii can visit the entire tree. This API answers point queries, while engine sphere queries also account for entity bounds. See [examples and limits](API.md).

## What stays on the critical path

Movement, constraints, contact solving, script execution, replication, net messages, the physics survey and the cost of copying job inputs and outputs stay on the game thread. The worker count does not control these systems. A server with one runnable logical processor uses no automatic workers. Increasing process affinity need not shorten a mostly serial tick.

The project keeps the engine tickrate, player limits, timestep, collision rules, network update rates, memory allocator, collector policy and filesystem search order intact. [PhysicsGuard](PHYSICS.md) is an overload response with an observable gameplay trade-off. The default only observes.
