# PhysicsGuard

Start in **observe** mode. Check the simulation time, the conditions that preceded a warning and the two props identified in the event log. Contact is a clue. The engine does not tell this module how many milliseconds each prop cost.

## Operator controls

Edit these fields in `garrysmod/data/srcds_turbo/config.json` and run `srcds_turbo_reload` in the server console. Keep your other configuration fields.

| Field | Default | Meaning |
|---|---:|---|
| `guard` | `"observe"` | `"off"` removes the hooks. `"observe"` only measures and reports. `"protect"` also permits temporary damping. |
| `guard_trigger_pct` | 75 | Warning threshold as a percentage of the configured tick budget, 25–200. |
| `guard_ticks` | 8 | Consecutive high samples needed, 3–240. |
| `guard_hold_s` | 6 | Maximum damping duration in seconds, 1–30, checked on the next tick. |
| `guard_limit` | 2 | Maximum changes per incident, 1–4. |
| `guard_exempt` | `[]` | Exact model paths, case insensitive. A server addon can also set `ent.SRCDSTurboExempt = true`. |

Run `srcds_turbo_status` to check the module. **`srcds_turbo_undo`** releases active changes immediately. It blocks further intervention for that incident and suppresses new actions for at least ten seconds. Set the mode to `"observe"` and reload to keep protection off.

## What happens during an incident

1. **Watch.** Each [Tick](https://wiki.facepunch.com/gmod/GM:Tick) reads [the duration of the last simulation](https://wiki.facepunch.com/gmod/physenv.GetLastSimulationTime). A single high sample never changes a prop. There is no sampling while the server hibernates.
2. **Warn.** Sustained high samples trigger a server event. Warnings are spaced at least 30 seconds apart. A separate event identifies the first qualifying contact, with the CPPI owner or creator's session number when available. A creator can differ from the current owner. There is no automatic punishment.
3. **Limit locally.** Protect mode requires at least the entire tick budget spent on physics for a consecutive series. A moving, awake [penetrating](https://wiki.facepunch.com/gmod/PhysObj:IsPenetrating) prop must have the same prop contact in two consecutive surveys. Only this pair and props in direct contact with it qualify. The guard raises each [damping coefficient](https://wiki.facepunch.com/gmod/PhysObj:SetDamping) below 2.5 to 2.5, one body at a time, at least 250 ms apart. This changes how quickly a moving prop slows down. The guard leaves motion enabled, preserves collisions and never deletes objects.
4. **Recover.** Recovery needs twice as many consecutive low samples as warning needs high ones. The low threshold is the smaller of 65% of the warning level and 80% of a tick. Coefficients return in 250 ms steps. A time limit, pickup, manual override, module stop or map cleanup can end a change sooner.

The guard checks the [creation ID](https://wiki.facepunch.com/gmod/Entity:GetCreationID), physics handle and each applied coefficient before restoring. A replacement object or a coefficient changed by another addon keeps its current value. Restoring damping cannot reconstruct a prop's previous trajectory.

## Reading the counters

| Metric | Scope |
|---|---|
| `ms`, `peak_ms`, `avg_ms`, `trend_ms` | Last simulation, peak, moving average with weight 0.1 and change in that average. |
| `overruns` | Samples where physics alone exceeded the entire tick budget. |
| `props`, `active` | Valid `prop_physics` bodies in the last completed survey and how many were movable and awake. Vehicles, ragdolls and other entity classes are outside this count. |
| `constrained`, `links` | Props with constraint records and unique valid links seen. At most 32 records per prop are inspected. Stale records can conservatively exclude a prop. |
| `probed`, `contacts` | Friction snapshots and contact entries for eligible penetrating bodies during a warning. Zero in quiet scenes is expected. |
| `cost_us` | Moving average of the guard's Lua time, including engine calls, with weight 0.05. |
| `actions`, `limited` | Total changes since startup or cleanup and the number still active. |

Surveys start at most once a second under normal conditions and about every 150 ms under pressure. The class query still allocates one list. Inspection is spread across ticks, up to 16 props per tick when quiet and six under load. Large builds take longer to classify.

The guard skips map props, held objects, sleeping or frozen bodies, parented or constrained entities and multi-body props. Pickup checks use [IsPlayerHolding](https://wiki.facepunch.com/gmod/Entity:IsPlayerHolding) and the [player-held flag](https://wiki.facepunch.com/gmod/Enums/FVPHYSICS). Protect mode also tracks successful [physics gun](https://wiki.facepunch.com/gmod/GM:OnPhysgunPickup), [gravity gun](https://wiki.facepunch.com/gmod/GM:GravGunOnPickedUp) and [use key](https://wiki.facepunch.com/gmod/GM:OnPlayerPhysicsPickup) pickups by player slot and prop creation ID. This keeps a prop exempt when one player lets go and another still holds it ([#2046](https://github.com/Facepunch/garrysmod-issues/issues/2046)). It depends on seeing the pickup events. Reloading mid-grab, custom handlers or an undetected third-party constraint can defeat these checks. Use **observe** for custom contraptions and servers where motion must never change.

## Verification

Run `lua tests/guard.lua` from the repository root for simulated timing, contacts, exemptions, session resets, recovery, replacements and undo. The doubles cannot measure the real cost of [contact snapshots](https://wiki.facepunch.com/gmod/PhysObj:GetFrictionSnapshot) or show that damping improves a given scene.
