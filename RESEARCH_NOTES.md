# Game-thread experiments on app 4020

These are development results from an isolated Windows 11 host with an i5-13600KF and Ubuntu 24.04 under WSL2. The measurements concern the Linux x86-64 server build 27328237, game 261211. The first series used [the movement experiment](bench/experiments/README.md). The next two series used [new C++ modules and guarded server callbacks](bench/experiments/direct/README.md). This work has not qualified for release. See [the test definition](PERFORMANCE_TARGETS.md), [all recorded attempts](BENCHMARK_HISTORY.json) and [the experiment log](EXPERIMENT_LOG.md).

## BLOCKED · movement, VPhysics and PostThink

The latest [simulation experiments](bench/experiments/simulation/README.md) use the same three workloads. The standalone candidate links C++ UpdateAnimation and GrabEarAnimation bodies to the existing guarded movement and activity addon. Every candidate process reported all three paths active. The alternative physics and movement implementations ran in separate diagnostics with the game still authoritative.

| Scene | Vanilla ms/tick | Candidate ms/tick | Whole-tick change | Target |
|---|---:|---:|---:|---:|
| Sandbox 128 | 4.10137 | 4.10286 | −0.04% | +50% |
| DarkRP 96 | 4.51237 | 4.38029 | +3.02% | +50% |
| Mixed 64 + 48 props | 4.59148 | 4.52996 | +1.36% | +50% |

These are exploratory ratios of means across two pairs per scene with the order reversed. Each fresh process ran 334 warm-up steps and 600 measured steps. Seeds were 1559 and 3678. All six pairs passed the workload checks, including command counts, activity and empty queues. There were no differences in the three extra outcome counters tracked by the harness. This is insufficient to establish identical gameplay or statistically confirm any small improvement. No confirmatory, stability or release claim follows from this screen.

### What direct engine access buys

Separate observations on the same game-thread CPU clock covered 300 populated ticks per scene. SourceHook entered and exited the real GameMovement001::ProcessMovement and active VPhysics031 environment's Simulate once per command and step respectively. Timing was inclusive, with zero unbalanced windows or counter errors.

| Scene | Instrumented tick ms | Movement ms | Physics ms | Combined share | Hypothetical speedup at zero cost |
|---|---:|---:|---:|---:|---:|
| Sandbox | 5.425 | 1.351 | 0.394 | 32.17% | 1.474× |
| DarkRP | 4.724 | 0.950 | 0.354 | 27.59% | 1.381× |
| Mixed | 4.834 | 0.762 | 0.550 | 27.14% | 1.373× |

For a share f, replacing both regions at speed s with no integration overhead gives 1 / (1 − f + f/s). Even s approaching infinity leaves these observed samples below 1.50×. At 4× the necessary share rises to 44.44%. These limits apply to these instrumented windows. They do not bound all engine work. The observer costs CPU, so merging these times with the paired screen or adding independent callback fractions would be misleading.

### Movement

- The public SDK view of CMoveData disagreed with public getters in all 1,024 userdata checks. Reading the actual function argument while the command was active also failed the 27-field comparison for 18,432 of 18,432 commands at full population, plus a 512-command control. The probe never wrote through that representation. [GM:Move](https://wiki.facepunch.com/gmod/GM:Move) ran inside the observed boundary, FinishMove outside it.
- Of 320,130 real movement traces, only three had repeated geometry and mask within a command. Grouping adjacent ground queries using a leaf and entity list on the original rays gave 5, 15 and 0 mismatches in 65,195, 40,953 and 27,346 eligible calls. Rechecking all 15,459 positive answers fixed the sampled differences, with extra list and retry costs. CPU sums for list preparation, calls and retries exceeded the repeated reference in the diagnostic. Timing includes per-call clock overhead. No engine call was suppressed.
- The public ray flags disagreed with the geometry on all 133,494 moving boxes in that observation. In a separate zero-initialized direct comparison the SDK-created ray returned zero world hits in Sandbox where the reference returned 8,595. Replacing that path with an engine-created sweep over a temporary ICollideable matched the reference on all 136,187 solver-generated queries across the three scenes, including contact normals. This corrects the earlier synthetic evidence below.
- With identical inputs and query counts the C++ solver using that box instead of calling Lua for each query went from 3.623 to 0.733 ms/tick in Sandbox, 2.595 to 0.518 in DarkRP and 1.838 to 0.427 in Mixed. This measures calculation only. It excludes reading inputs, committing outputs, gameplay callbacks and the rest of the tick. Engine motion remained authoritative.
- Mode 16 used the same residual-time multiplication in walking and air after impact. Two 600-step sets matched all 153,600 Sandbox and 115,200 DarkRP commands. Mixed still had 18 mismatches in 76,800 commands. Re-evaluating friction before gravity on externally moved players matched all Mixed positions and velocities in those two sets, leaving nine wish-velocity discrepancies. A broader friction retry on solid paths introduced position errors. Extending ground checks to quadrants and accounting for the previous blocked path matched all 38,400 Mixed commands for seed 3678. This did not generalize to other seeds. The same mode 22 checked on five Mixed seeds matched 191,992 out of 192,000 commands, with errors on four seeds. The maximum absolute coordinate difference was about 0.32 units and the maximum velocity-component difference about 40.74 units/s. Its 600-step Sandbox and DarkRP controls on seed 6382 matched all 76,800 and 57,600 commands respectively. The final Mixed-only test, mode 23, applied friction during the full rising arc. It matched 191,993 / 192,000 commands on the same five seeds. Differences included a velocity-component error of 40.74 units/s. A seed fixes the scripted inputs, not the full prop trajectory. One extra matching command across separate launches does not establish superiority. These checks are one-step predictions from stock state. No solver in this series committed player state, emitted touches or replaced the engine's movement callbacks.

### Physics and PostThink

The [physics experiment](bench/experiments/simulation/physics/README.md) read the active environment and exercised C++ broadphase, swept bounds, contact graphs, drag, rotation, impulses and a numerical prediction. On 96 Mixed snapshots, sweep-and-prune reduced a local box scan from 1.744 to 0.749 ms total, while capture took 12.212 ms. Strict boxes missed 442 of 835 active-body contacts. The revised rotational envelope found all 762 future prop pairs in four eligible recordings. One additional rejected recording set still exposed a miss. Only 346 of 18,240 predicted prop positions matched exactly. Maximum error reached 66.37 units. The interface does not accept precomputed islands as inputs to Simulate. The predictor lacks the authoritative constraint and contact response.

The [callback experiments](bench/experiments/simulation/post/README.md) tested three implementations and independent timing controls. The measured [PlayerPostThink notification](https://wiki.facepunch.com/gmod/GM:PlayerPostThink) cost about 0.040, 0.033 and 0.021 ms per tick across all players. UpdateAnimation accounted for 0.201, 0.162 and 0.102 ms. The wider window from FinishMove exit to UpdateAnimation exit includes multiple stages. Its timing cannot be attributed entirely to native PostThink. No validated replacement boundary for CBasePlayer::PostThink was available on this build. The [next integration](NEXT_STEPS.md) requires an authoritative command and contact interface and a separate native post-think measurement.

## Earlier results · direct native integration

Direct access to Source entities, collision properties and the trace interface worked. None of the fresh experiments qualified. The following are whole-game-thread CPU means from clean, alternating, matched processes. Each comparison has its own contemporaneous Vanilla control. A target means the control divided by 1.5. Do not pool these series or add their gains.

### Direct C++ sphere queries plus the existing movement changes

Three independent pairs per case, six seconds of warm-up and 934 ticks per process. The live sphere wrapper was enabled in every candidate. All nine pairs were eligible. The 95% ranges below are exploratory resampling of just three pairs.

| Scene | Vanilla ms | Candidate ms | Speedup | 95% range | Target ms | Still needed ms |
|---|---:|---:|---:|---:|---:|---:|
| Sandbox 128 | 5.3455 | 5.5355 | 0.966× | 0.879–1.033× | 3.5636 | 1.9718 |
| DarkRP 96 | 5.2366 | 5.0225 | 1.043× | 0.991–1.091× | 3.4911 | 1.5314 |
| Mixed 64 | 4.6847 | 4.4263 | 1.058× | 1.037–1.082× | 3.1231 | 1.3032 |

| Scene | Mean P99 Vanilla / candidate ms | Mean P99.9 Vanilla / candidate ms |
|---|---:|---:|
| Sandbox | 8.568 / 9.891 | 13.578 / 13.940 |
| DarkRP | 8.920 / 9.326 | 14.609 / 16.284 |
| Mixed | 7.956 / 6.989 | 10.664 / 8.621 |

The CPU tails worsened in two of the three screens. No claim about stable tail behavior is possible from so few extreme samples. Query ordering passed a separate 222 comparisons with the live integrated module, including shutdown, fallback and reload. That evidence is limited to the tested mutations and maps.

### Direct C++ with guarded animation and dispatch specialization

Two eligible pairs per scene, opposite orders, five seconds of warm-up and 600 ticks per process. Eight Mixed launches produced two valid and two rejected pairs. The full configuration including both additions was measured together. Timing is exploratory. This shorter series used its own Vanilla processes. Comparing it with the preceding table cannot isolate a single feature.

| Scene | Vanilla ms | Candidate ms | Speedup | 95% range | Target ms | Still needed ms |
|---|---:|---:|---:|---:|---:|---:|
| Sandbox 128 | 5.0307 | 5.0377 | 0.999× | 0.995–1.002× | 3.3538 | 1.6839 |
| DarkRP 96 | 5.0359 | 5.0437 | 0.998× | 0.978–1.019× | 3.3573 | 1.6864 |
| Mixed 64 | 4.9727 | 5.0605 | 0.983× | 0.967–0.998× | 3.3151 | 1.7454 |

| Scene | Mean P99 Vanilla / candidate ms | Mean P99.9 Vanilla / candidate ms |
|---|---:|---:|
| Sandbox | 6.935 / 7.041 | 11.570 / 10.707 |
| DarkRP | 7.683 / 7.545 | 11.917 / 14.750 |
| Mixed | 7.888 / 8.576 | 9.856 / 9.610 |

Both candidates and their separate controls are preserved. No variant demonstrated a repeatable advantage across all scenes. No distribution, deployment or version change is justified by these results.

### What the game thread can actually save

The Vanilla command timer ran on the game thread for 400 active ticks. A rotating index sampled one command in eight between the return of GM Move and the FinishMove hook. CPU includes the callback boundary and time reads. No subtraction of calibration overhead. The value per tick extrapolates from the sampled commands. Treat the last column as a counterfactual holding all other CPU fixed.

| Workload | Commands | Sampled | Window ms/tick | Share | Ideal speedup if the entire window were free |
|---|---:|---:|---:|---:|---:|
| Sandbox | 51,200 | 6,400 | 1.426 | 23.70% | 1.311× |
| DarkRP | 38,400 | 4,800 | 0.909 | 19.07% | 1.236× |
| Mixed | 25,600 | 3,200 | 0.764 | 15.08% | 1.178× |

Doubling Sandbox sampling gave 23.95% and 1.315×. The original timer started while players were joining and remains in the ledger separately. At the 1-in-8 estimates, even a free movement window would need another 9.63, 14.26 and 18.25 percentage points of game-thread CPU savings respectively. A 4× optimization instead requires 44.44% total coverage plus any new coordination cost. This does not bound all possible future native work.

The built-in VProf runs each sampled 214 frames. The table uses **inclusive elapsed** milliseconds with instrumentation. Nested rows overlap. These values identify regions to investigate and cannot be combined with the CPU measurements above.

| Region | Sandbox | DarkRP | Mixed |
|---|---:|---:|---:|
| SV_Frame | 8.364 | 8.089 | 6.447 |
| Player PhysicsSimulate | 6.455 | 6.284 | 3.046 |
| ProcessMovement | 2.096 | 1.628 | 1.021 |
| TracePlayerBBox inside movement | 0.856 | 0.669 | 0.449 |
| RunPostThink | 1.600 | 2.328 | 0.839 |
| Player animation update | 0.993 | 1.032 | 0.480 |
| Physics frame | 0.834 | 0.719 | 0.963 |

The tested [movement API](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/game/shared/igamemovement.h) has no supported input for an existing collision list. The [trace API](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/public/engine/IEngineTrace.h) accepts lists only on explicit trace calls. Precomputing a second answer leaves the native solve on the critical path. The [hybrid experiment](bench/experiments/direct/trace/hybrid) repaired 228 internal mismatches in 82,944 synthetic sweeps by repeating positive or ambiguous results. **Superseded as a correctness or cost reference.** Both sides used the same SDK ray representation, which subsequently missed real world hits. Time for the inner groups improved by 17.87%, 17.55% and 0.76%. Actual player movement did not use them. An alternative list missed 186 hits after retries. The [continuation](NEXT_STEPS.md) requires authoritative integration and simultaneous coverage of additional native work.

## Earlier movement-only study

Three short matched pairs per workload, each with 6 seconds of warm-up and 934 measured ticks (about 14 seconds). Times are milliseconds of CPU on the game thread per tick, averaged over the launches. The target column uses the new Vanilla time divided by 1.5. The last column is the additional time the current build would have to save.

| Scene | Vanilla | Candidate | Ratio | Exploratory 95% band | Target | Gap |
|---|---:|---:|---:|---:|---:|---:|
| Sandbox 128 | 5.9642 | 5.8953 | 1.012× | 0.945–1.077× | 3.9761 | 1.9192 |
| DarkRP 96 | 6.4617 | 5.8788 | 1.099× | 1.008–1.259× | 4.3078 | 1.5711 |
| Mixed 64 | 4.6536 | 4.3291 | 1.075× | 1.021–1.126× | 3.1024 | 1.2267 |

The interval resamples whole pairs 10,000 times with seed 2718. With only three pairs, endpoints are essentially the extreme single-pair ratios. Launch order, machine load and seeds can change the results. No result qualifies. The Sandbox interval includes a slowdown. These measurements do not use any run from the published 1.0.0 report.

| Mean of per-launch metrics, Vanilla / candidate | P99 ms | P99.9 ms | Process CPU, % of one core | Peak RSS MiB | Intervals above 1.5 budgets, total |
|---|---:|---:|---:|---:|---:|
| Sandbox | 11.41 / 11.31 | 18.63 / 19.31 | 40.87 / 40.33 | 296.54 / 298.00 | 0 / 2 |
| DarkRP | 21.55 / 15.75 | 30.00 / 24.07 | 44.51 / 40.17 | 327.79 / 329.39 | 27 / 14 |
| Mixed | 7.86 / 6.80 | 11.59 / 8.76 | 31.96 / 29.79 | 249.35 / 250.87 | 0 / 0 |

The Sandbox P99.9 increase and two separate regressions with 1,000 sleeping props require investigation. The short runs give very few observations of the extreme tail. In the latter experiment both launch orders favored stock, including both mean CPU and P99. See [the failure log](EXPERIMENT_LOG.md).

Each measured process delivered 119,552, 89,664 or 59,776 player commands respectively. Mixed also delivered 1,095 impulses and 59,776 queries across 48 props per launch. The paired aggregate query results and awake counts matched. This does not prove ordered entity identity or prediction parity. All primary pairs used the same server binary, default rate, map, stock gamemode sources and neutral probe. The experimental package digest across the timed runs was 71b87c8a2ab8905187a58c4273ed7befe3b6f614e3333dff627d3c216a1c5ded.

## Technical boundary

An improvement of 1.50× requires removing at least 33.33% of Vanilla game-thread CPU. With a finite 4× speedup of a region, it must represent at least 44.44% of that CPU before accounting for synchronization. The [instrumented Vanilla profiles](bench/profile/phase64/RESULTS.md) give an optimistic sensitivity estimate for work reachable on Lua call stacks.

| Scope | Visible Lua stacks | Upper band including unmapped frames | Idealized ratio if that entire upper estimate disappeared |
|---|---:|---:|---:|
| Sandbox | 17.89% | 24.60% | 1.326× |
| DarkRP | 22.14% | 29.93% | 1.427× |
| Mixed | 39.08% | 43.06% | 1.756× |

Each estimate uses the 97.5th percentile of 4,000 resamples of one-second blocks from a single diagnostic run. Kernel CPU and the remaining native work are held fixed. The estimate includes synchronous engine calls below Lua and gives full credit to every stack with an unmapped frame. It cannot account for future changes in native work caused by an engine integration. This conditional calculation does not prove a universal limit for every addon or platform.

Two independent obstacles remain. First, the tested interfaces cannot export the native movement, physics and contact dependencies as equivalent independent jobs. Calling the same solver on the game thread after running an approximation on workers leaves the original cost. Second, the box-based substitute for the expensive Mixed spatial query returned different entities on all 704 comparisons. The corrected collision snapshot matched the ordered results on a new 704-query trial, but its capture alone took 1.95 times the stock batch time. The scripted queries alone occupy 27.06% of Mixed, implying at most 1.371× even if free in that profile. The [next experiment](NEXT_STEPS.md) requires access to exact simulation inputs, query semantics and ordered commits. Additional worker threads alone do not supply those inputs.

## Where CPU time goes

The [deep sampler](bench/profile/README.md) reported 18,848 user CPU samples from three independent diagnostic processes. [Per-scene timing data](bench/profile/phase64/summary.csv) include fractions of total game-thread CPU estimated with the user/system split, time per tick and within-run variability. These are distinct from the speed comparisons. These intervals have no guaranteed one-to-one relationship with specific private functions.

| Region or call | Estimated CPU | Frequency in diagnostic run | Reuse or parallelism | Limit and validation risk |
|---|---|---|---|---|
| Sandbox Move to FinishMove | 23.14%, 1.32 ms | Approximately one window per player per tick | Requires the movement solver, stable world queries and ordered contact delivery | Even eliminating the full interval yields 1.30×. High cost and risk to contact order and prediction |
| Sandbox after the last UpdateAnimation until Think | 16.29%, 0.93 ms | Once per frame with visible markers | Needs native phase boundaries | Includes 8.10 percentage points in VPhysics. Eliminating this entire region yields 1.19×. Simulation remains mandatory |
| Sandbox player class dispatch | 0.230 ms, 3.81% | 384 calls/tick | Shorten known cached class lookups on the game thread | At most 1.040× alone. Preserve class replacement, drive behavior and return values |
| DarkRP activity selection | 0.194 ms, 3.59% | 96 calls/tick | Fast path only for unmodified handlers | At most 1.037× alone. Gestures and animation transitions require differential replay |
| DarkRP SetupMove | 0.142 ms, 2.63% | 96 calls/tick | Avoid redundant lookups | At most 1.027× alone. Addon overrides require immediate fallback |
| DarkRP PlayerTick / PlayerPostThink | 7.4 / 8.5 µs inclusive | 96 calls each per tick | Must retain every callback | Each less than 0.2% |
| DarkRP Think / Tick | 1.9 / 0.4 µs inclusive | One each in sampled steady state | Keep execution order | Each less than 0.04% |
| Mixed scripted lookups | 27.06%, 1.31 ms | 16 groups of four calls/tick | Repeated classes and player arrays can reuse isolated copies | Eliminating all four calls would violate the workload and still yield only 1.37× |
| Mixed FindInSphere | 0.855 ms, 18.34% | 16 calls/tick | Requires exact geometry, entity universe, order and mutation generation | At most 1.225× alone. Candidate broadphase failed live equivalence |
| Mixed FindByClass / player.GetAll | 0.349 / 0.052 ms | 32 / 16 calls/tick | Cold-cache bypass with renewed admission on bursts | 1.081× / 1.011× if free. Returning a shared mutable table is invalid |
| Known allocation / lock symbols in Sandbox | 0.389% / 0.144% | Counted as samples, call rates unknown | Compare allocators separately, do not parallelize the VM | Data exclude inlined and unnamed work. CPU time cannot measure a blocked thread |

Nested hook and method timings came from separate sampling launches with calibrated per-thread clocks. They include called code, and must never be summed with the phase percentages. Replacing the global hook.Call after startup observed zero engine dispatches in that diagnostic. It cannot support a claim of zero dispatch cost. The test's StartCommand listener itself spent approximately 187 µs per Sandbox tick. Its inputs remain identical. The bot server does not establish the cost of real-player visibility or bandwidth.

## What can move to workers

The [public Source server plugin API](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/public/engine/iserverplugin.h) offers frame callbacks. The [SDK server implementation](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/game/server/gameinterface.cpp) and [physics interface](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/public/vphysics_interface.h) describe work ordered around shared state. They do not establish a thread-safe, equivalent, replaceable GMod simulation primitive. SDK 2013 is a reference and does not identify instructions in the tested binary.

[SetupMove](https://wiki.facepunch.com/gmod/GM:SetupMove), [Move](https://wiki.facepunch.com/gmod/GM:Move) and [FinishMove](https://wiki.facepunch.com/gmod/GM:FinishMove) allow synchronous interaction with movement. To suppress native processing one would have to reproduce all of it. Neither an addon worker queue nor [Metamod:Source](https://github.com/alliedmodders/metamod-source) or [SourceMod](https://github.com/alliedmodders/sourcemod) proves independence between players touching shared props. [HolyLib](https://github.com/RaphaelIT7/gmod-holylib) remains a comparison only. The [client project](https://github.com/slpkbt/gmod-turbo/releases/tag/v7.0.0) does not supply evidence of server simulation savings.

[FindInSphere](https://wiki.facepunch.com/gmod/ents.FindInSphere) tests entity bounds. [FindInBox](https://wiki.facepunch.com/gmod/ents.FindInBox) uses the spatial partition. The [ordered oracle](bench/experiments/oracle.lua) rejected the box, local-space and world-space variants. Capturing every entity from GLua was more expensive than the original batch in a diagnostic trial, even before dispatch, synchronization, delivery or applying effects. Sharing last-tick results would change semantics. Pure numeric arrays are safe inputs to the existing worker pool, but no supplied baseline server caller requests that API.

[Task systems with fibers](https://www.gdcvault.com/play/1022186/Parallelizing-the-Naughty-Dog-Engine) are relevant when the engine exposes partitionable jobs and dependency barriers. This test found no such contract for the expensive phases. More consumers, work stealing or double buffering would still require a valid producer and an ordered merge. A useful next experiment needs a symbolized, instrumentable server build or a supported native interface for a read-only generation of collision and player state, exact queries and an ordered write-back barrier. Measure copy, merge, synchronization and cross-thread CPU before considering a different scheduler.

### Corrected collision bounds and the cost of obtaining them

The [SDK collision-space rule](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/game/shared/collisionproperty.h#L308-L312) distinguishes world-aligned bounds from boxes rotated with the entity. The [alignment flags](https://wiki.facepunch.com/gmod/Enums/FSOLID) and [server-only flag](https://wiki.facepunch.com/gmod/Enums/EFL) explain two sources of disagreement. Weapons missing in the box search cannot be recovered by further filtering. The [second oracle](bench/experiments/collision_oracle.lua) therefore enumerates the full world, applies the alignment rule, skips server-only entities and compares actual references with multiplicity and order.

In the first additional process all 44 networked, aligned queries matched. Without excluding server-only objects the same test added 45 hint entities across 44 queries. Reconstructing results from collision bounds took 670.1 µs per query against 93.3 µs for the direct repeat in that process. A separate process then checked **704 of 704** live reconstructions and **704 of 704** snapshot reconstructions with no mismatches in the sampled scene. This does not cover every map, mutation, parent, trigger, lifetime or exact tangency.

| Mean game-thread cost in the second process | Time per group of 16 |
|---|---:|
| Original queries in one burst | 0.810 ms |
| Capture 1,484 entities, retain 1,338 sets of bounds | 1.576 ms |
| Evaluation of captured values in GLua, excluding capture | 8.293 ms |
| Repeated live reconstruction including enumeration | 14.415 ms |

Even zero-cost worker execution, dispatch and delivery could not repay the capture time at this batch size. This favorable test assumes all 16 inputs are known together and the world remains stable. Real independent callers expect immediate results, with mutations possible between them. No replacement is enabled.

The SDK illustrates a native route via [engine edicts](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/public/eiface.h), [collideables](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/public/engine/ICollideable.h) and [server tools](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/public/toolframework/itoolentity.h). The [GMod Lua module interface](https://github.com/Facepunch/gmod-module-base/blob/master/include/GarrysMod/Lua/LuaBase.h) provides no documented guarantee of these particular SDK layouts, the engine's enumeration order or a valid read barrier. The experiment uses documented Lua calls only. A native implementation would still need equivalent order, mutation detection and a measured total cost below the original path.

## Increasing player count

One pair per level, 334 measured steps after warmup. All players moved, all ten pairs completed and no interval exceeded 1.5 times the tick budget. Server slot capacity was reached before the simulation saturated. At 128 bots both arms processed roughly 8,534 bot commands per second. This does not estimate real client capacity. An additional proximity-load sweep holds the slot count constant.

| Bots | Vanilla ms | Candidate ms |
|---:|---:|---:|
| 0 | 0.509 | 0.480 |
| 8 | 0.821 | 0.845 |
| 16 | 1.149 | 1.277 |
| 32 | 1.884 | 1.760 |
| 48 | 2.446 | 2.256 |
| 64 | 2.930 | 3.134 |
| 80 | 3.654 | 3.855 |
| 96 | 4.144 | 4.186 |
| 100 | 4.254 | 3.861 |
| 128 | 5.448 | 4.829 |

## Behavioral checks

The candidate completed all 88 equipment switches with 173 price and 173 job eligibility checks on DarkRP. Sandbox recorded 253 hits on bots in the combat fixture. Dynamic churn created and removed 736 entities. Three map cleanups removed all 48 designated fixtures. The first map changed from gm_construct to gm_flatgrass and shutdown was observed. Groups of 8, 32 and 64 citizens all moved. Fifty welds remained valid. No Lua errors were reported for these cases.

The message workload generated 6,400 messages and counted 1,289,504 logical bytes. The independent GLua workload completed 6,400 proximity batches and round-trip compression checks. These counts describe the harness. They do not measure wire traffic. See [scene semantics](bench/SCENES.md).

## Capacity under rising subscription cost

A separate overload screen kept 128 moving bots, 400 measured steps, 51,200 commands and the same number of subscription batches in both arms. Each batch asks for nearby entities, a class list and a player list. The scenario also updates a scoreboard. These are whole game-thread CPU observations of the **additional** GLua workload. They do not count towards the three primary requirements.

| Batches per tick | Vanilla ms | Candidate ms | Ratio | Vanilla Hz | Candidate Hz | CPU over 15 ms, V / C |
|---:|---:|---:|---:|---:|---:|---:|
| 16 | 7.879 | 7.115 | 1.107× | 66.67 | 66.67 | 2 / 0 |
| 64 | 13.584 | 12.263 | 1.108× | 66.68 | 66.67 | 49 / 28 |
| 96 | 16.458 | 14.912 | 1.104× | 60.75 | 66.69 | 306 / 137 |
| 128 | 20.897 | 17.371 | 1.203× | 47.85 | 57.56 | 400 / 387 |

At 128 batches, observed throughput was approximately 6,125 and 7,368 groups/s. Keeping average tickrate at 96 batches did not prevent 137 CPU deadline overruns in the candidate. P99 at 96 batches was 25.58 ms in Vanilla and 25.94 ms in the candidate. These single pairs locate onset of saturation only coarsely.

## Scheduler observations

Separate runs used the neutral clock, per-thread perf switches and randomized Linux wait channel polls. All three workload pairs had full bot movement. The timer-sleep proxy passed its quality checks on both Sandbox arms only. Mean measured game-thread CPU was 4.300 / 4.454 ms, time scheduled on a CPU was 4.230 / 4.380 ms, and elapsed less estimated timer sleep was 4.357 / 4.462 ms. Conservative bounds using two observations of the same sleep covered almost none of the short waits. The DarkRP candidate and both Mixed traces needed statistical capping, so their adjusted elapsed figures are excluded. Nothing in this test establishes the exact internal simulation frame boundary or proves the absence of all waits.
