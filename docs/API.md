# Background jobs for server addons

Use the worker API for data that can be consumed on a **later tick**. The engine, its Lua VM and all game objects stay on the server thread. The API is available in the server realm through `SRCDSTurbo`. Check it at the point of submission. Avoid retaining the table across Lua refreshes.

## Radius counts and nearest points

```lua
local turbo = SRCDSTurbo
if not turbo then return end

-- Two points and two spheres, in world units.
local points = {100, 0, 0, 160, 0, 0}
local spheres = {110, 0, 0, 64, 300, 0, 0, 16}
local job = turbo.Spatial(points, spheres, function(pairs, reason, elapsedMs, computeMs)
    if reason then return end
    print(pairs[1], pairs[2]) -- 2 hits, point 1 is nearest
    print(pairs[3], pairs[4]) -- 0 hits, index 0
end, 0.25)
if not job then
    -- Use a synchronous path or skip this optional observation.
end
```

- Points are dense numeric triples `x, y, z`. Supply at most 4,096. Sphere queries are groups of four `x, y, z, radius`. Supply one to 2,048 queries. Use finite coordinates of magnitude at most one billion and nonnegative radii within the same limit.
- The callback receives a flat array of `count, nearestIndex` pairs. Indices start at one. Ties prefer the earlier input. A point on the boundary counts.
- These are world-space points. The engine's [ents.FindInSphere](https://wiki.facepunch.com/gmod/ents.FindInSphere) uses entity bounds. Preserve that call for gameplay requiring its exact geometry or result order.

One large batch uses one worker. Independent submissions can overlap. Building arrays, copying them into native memory and constructing the result table all cost game-thread time. If you have a handful of distances or need the answer now, do the arithmetic directly.

## Checksum of a copied byte string

```lua
local turbo = SRCDSTurbo
if not turbo then return end
local job = turbo.Checksum("123456789", function(crc, reason)
    if not reason then print(crc) end -- 3421780262
end)
```

Input can contain NULs. Limit one MiB per call. The result is an unsigned IEEE CRC-32 represented as a Lua number. Use this to detect accidental data changes. Signed updates use a different mechanism described in [Updates](UPDATES.md).

## Ownership, expiry and failure

A successful submission returns a numeric job ID. An absent ID indicates disabled workers, invalid arguments or no available slot. There is no automatic retry. The pool admits up to 16 public jobs, including running and completed jobs awaiting delivery. Reserve synchronous logic for decisions that must happen within the current tick.

Callbacks run on the **game thread**, up to four results per Tick. Completion order may differ from submission order. The optional last argument is the result lifetime in seconds, clamped to 0.01–30 with a one-second default. The callback receives `result, reason, elapsedMs, computeMs`. A failure yields a nil result and either `"expired"` or `"worker"`. Elapsed time covers native queueing and computation. It excludes the wait for a delivery tick.

Use `SRCDSTurbo.Cancel(job)` to discard a callback. The underlying calculation may finish. Expiry is checked on delivery. Map cleanup, shutdown and configuration reload discard the old callbacks. New submissions are refused between pre- and post-cleanup. Revalidate any entity with both `IsValid` and its captured `GetCreationID()` before using an answer. For player-owned tasks, cancel on disconnect and verify the new result still applies. No automatic job can reliably infer whether a moving target is still relevant.

See the [benchmark workloads](../bench/synthetic.lua) for batch checks against a synchronous reference. The internal `SRCDSTurboNative` table belongs to the runtime. Calling it directly can consume a different addon's results or reset the pool.
