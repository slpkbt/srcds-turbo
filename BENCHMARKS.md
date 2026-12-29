# SRCDS Turbo 1.0.0 benchmarks

**The repeated GLua query loop got cheaper. Vanilla still won some of the plain gameplay tests.** With 32 bots the query loop cost 0.321 ms on Turbo and 0.412 ms on Vanilla. Across the whole tick the difference was 0.044 ms. On a clean DarkRP installation with 96 bots, Vanilla used slightly less CPU per tick. The measured results do not support a general 20–40% reduction in tick cost.

[Linux measurements](docs/MEASUREMENTS.md) · [Windows measurements](docs/WINDOWS.md) · [Real client](docs/CLIENT_QA.md) · [Raw results](docs/results/) · [Runner](bench/README.md)

## Windows tick intervals

In [five trials per build](docs/WINDOWS_THREE.md) with 64 moving bots, the median P99 time between ticks was 28.385 ms on Vanilla, 28.393 ms with HolyLib 0.8 (filesystem disabled) and 15.392 ms on SRCDS Turbo. Turbo used 10.065 million cycles per tick and Vanilla 9.613 million. The interval comparison includes waiting and gives no evidence of a similar change in computation time.

A [timer-only test](docs/TIMER.md) changed just the Windows precision setting. The median P99 interval across clean exits was 15.489 ms with it on and 28.695 ms with it off. The first timer-on trial had one 662 ms interval. One timer-off process failed to exit within 60 seconds. The [follow-up](docs/TIMER_REPEAT.md) used the same installations. All ten runs exited normally and the median P99 intervals were 15.385 and 28.551 ms respectively. See the [shutdown investigation](docs/SHUTDOWN.md).

![Windows tick intervals](docs/assets/bench/windows3/interval-p99-ms.svg)

## Linux game-thread CPU

Median of five launches per build, milliseconds per tick. Lower is better. The two timings for each scene come from the same launches. HolyLib 0.8 runs with its filesystem module disabled.

| Load | Vanilla mean / P99 | HolyLib mean / P99 | Turbo mean / P99 |
|---|---:|---:|---:|
| Sandbox, 80 bots | 2.399 / 3.454 | 2.422 / 3.544 | 2.405 / 3.459 |
| Sandbox, 100 bots | 2.950 / 4.141 | 3.052 / 4.272 | 2.928 / 4.092 |
| Sandbox, 128 bots | 3.950 / 5.655 | 4.051 / 5.697 | 4.014 / 5.619 |
| DarkRP, 96 bots | 3.403 / 4.892 | 3.569 / 4.930 | 3.441 / 4.774 |
| Mixed props and queries, 64 bots | 3.378 / 5.194 | 3.394 / 5.110 | 3.139 / 4.962 |
| Repeated queries, 32 bots | 1.484 / 2.418 | 1.540 / 2.573 | 1.440 / 2.372 |

![CPU per tick at eleven loads](docs/assets/bench/matrix/thread-avg-ms.svg)

The plot uses a **separate single-launch sweep**. All three servers held the target rate in the repeated slot-limit test. Turbo passed the full activity rule at 128, Vanilla at 100 and HolyLib at 80. These are the highest settings observed passing all five times. At 128 the other builds missed the movement rule, with as few as 124 and 126 bots moving. Turbo also missed it in one or more 100-bot trials. No build exhausted its CPU budget in those comparisons. [All nine confirmation checks](docs/MEASUREMENTS.md#highest-confirmed-sandbox-load) show why these results cannot establish increased player capacity.

On the mixed workload some trials had as few as 62 moving bots with Turbo, 63 with HolyLib and 64 with Vanilla. The 7.09% difference in mean CPU between Turbo and Vanilla includes variation in world state. The GLua-only scene had all 32 bots moving on all builds.

## Results by subsystem

| Question | Evidence |
|---|---|
| What happens to the tick tail, rate, main thread and memory? | [Sweep from zero to 128](docs/MEASUREMENTS.md#sandbox-bot-sweep) with CPU, rate, interval and RSS charts |
| How expensive is the optimizer? | [Idle, Safe and Balanced](docs/MEASUREMENTS.md#empty-server-overhead). Balanced added about 5.4 µs per tick and 0.63 MiB of peak RSS relative to Vanilla in this test. |
| Does it speed up VPhysics? | [Drum fixtures](docs/MEASUREMENTS.md#physics-fixtures) and a [separate guard comparison](docs/GUARD_COST.md). The engine solver stays in charge. The three-run physics sample had slightly higher simulation time on Turbo. |
| Where do queries benefit? | [Repeated GLua calls](docs/MEASUREMENTS.md#glua-queries) and [mixed work](docs/MEASUREMENTS.md#mixed-load) |
| Does loading get faster? | [Startup](docs/MEASUREMENTS.md#sandbox-at-the-slot-limit) and [changelevel](docs/MEASUREMENTS.md#map-change). Startup varied substantially and all median level changes were within 26 ms of each other. |
| Do additional cores help? | [WSL2 vCPU limits](docs/MEASUREMENTS.md#processor-allocation), [Windows P/E and SMT placement](docs/WINDOWS.md) and a [shutdown retest](docs/SHUTDOWN.md). Mean tick CPU for Turbo in the WSL2 sweep ranged from 2.826 to 2.878 ms. |
| What about two servers? | [First run](docs/DENSITY.md) and [extended windows](docs/DENSITY_42.md). One initial pair had too little overlap to compare. |
| Can both modules load? | [HolyLib coexistence](docs/MEASUREMENTS.md#compatibility-check). The marker was present and the query and compression caches were off. |

## Synthetic and opt-in work

The [GLua job tests](docs/MEASUREMENTS.md#opt-in-addon-workloads) submit two requests per tick and validate all answers. In the spatial example the main thread used 0.826 ms per tick with Turbo and 1.037 ms with the direct Lua scan. The median launch's mean response time rose from 0.169 to 14.909 ms. Calculation moved off the tick, but delivery still had to wait for a game callback. Compare both timings before adopting the API.

The [standalone native benchmark](docs/POOL.md) compares the same C++ calculation on one driver thread and in the worker pool. Median throughput rose from 1,614 to 12,106 jobs per second with eight workers and many independent jobs in flight. That result is specific to batched point queries. It does not estimate an SRCDS tick speedup.

## Real client

[Connection, rejoin, FPS, traffic and gameplay](docs/CLIENT_QA.md) were measured with stock and GMod Turbo 7.0.0 clients on Windows. Initial connections to the two servers were within 0.02 s of each other for the same client. Both clients ran near the configured frame cap. The [continuous play session](docs/SOAK.md) ran for 3,620 s with one real client, 16 bots and 12 props. It averaged 66.666 Hz with five tick intervals over 50 ms, none over 100 ms and 7,222 successful job callbacks. RSS rose by 4.00 MiB between the first and last five-minute medians. This session used a different frame cap and workload and is a stability test only.

![Time to the first client InitPostEntity](docs/assets/bench/client/first-join.svg)

## What the numbers mean

The primary comparison uses a neutral native counter probe on **all three** servers. A fresh process launches for every trial. Wall-clock cadence and main-thread CPU time answer different questions. At 66.67 Hz a server has roughly 15 ms per tick. It can spend 4 ms working and the rest waiting while maintaining the same rate as one that works for 6 ms. CPU time between game ticks includes work on that thread outside the simulation callback. Subtracting CPU from elapsed time also captures blocking and descheduling. It cannot recover intentional sleep exactly.

| Part of the test | Environment |
|---|---|
| Processor | Intel Core i5-13600KF, six performance cores with SMT plus eight efficiency cores, 14 physical cores, 20 logical processors |
| Memory and GPU | 32 GiB DDR4, configured at 2400 MT/s. GeForce RTX 5060 |
| Host | Windows 11 Pro, build 22631. One desktop with background applications and a running Steam session. No exclusive CPU reservation. |
| Primary server | Linux x86-64 under Ubuntu 24.04 on WSL2. Steam App 4020 x86-64 branch, build 27328237, game 261211, LuaJIT 2.1.0-beta3 |
| Cross-checks | Native Windows x64 on the same CPU. Public build 27128718 for connections to the matching game client. Windows topology runs use the x86-64 branch. |
| Maps | gm_construct by default. The level transition ends on gm_flatgrass. |
| Gamemodes | Sandbox and [DarkRP at b73f60e](https://github.com/FPtje/DarkRP/tree/b73f60e9fae982ce11c18e7cb27dc560f76b4c5b), no Workshop packs |
| Server configuration | 128 slots for bot trials, default tick interval, LAN mode, hibernation thinking enabled. No tickrate or simulation changes. |
| Vanilla | Game, selected gamemode, shared measurement fixture and CPU probe |
| HolyLib | [Release 0.8](https://github.com/RaphaelIT7/gmod-holylib/releases/tag/Release0.8), **filesystem disabled** with `-holylib_enable_filesystem 0`. Other settings unchanged. |
| SRCDS Turbo | 1.0.0, Balanced, two automatic workers at full affinity, PhysicsGuard observing, telemetry on, profiler off. Safe, compatibility and CPU limits are separate tests. |

The HolyLib configuration follows a documented compatibility warning. Its defaults failed to complete a run on this Linux setup. The Windows default plugin either failed to load or exited before a timing result. The [Windows three-way follow-up](docs/WINDOWS_THREE.md) uses the same filesystem override as Linux. We kept those observations separate. See [plugin versions, fingerprints and module compatibility](docs/HOLYLIB_COMPARISON.md). The comparison does not establish the performance of every HolyLib module or of a different game branch.

The runner uses `-game garrysmod -console -insecure -nomaster -noworkshop -condebug`, binds to loopback and specifies `+maxplayers 128 +sv_lan 1 +sv_hibernate_think 1`, gamemode and map. These are isolated lab settings. Do not copy them to a public server. Client tests require their own connection settings.

## Experimental design

The [runner](bench/README.md) adds at most one bot per tick. Input patterns use seed 2718. Each bot receives turn, move, jump and use commands. Starting positions come from a traced grid with a fallback to the gamemode spawn. Crowding and spawn collisions can keep a bot from moving. Server bots do not generate a human player's traffic, frame rate, voice or addon behavior. The upper bound here is the test's 128 slots.

The strict rule for a confirmed load requires **every trial** at that count on a given build to meet all of the following.

- At least five launches, correct modules, correct level, no reported scenario or server Lua errors, shutdown hook present and clean process exit.
- Every requested bot receives input and changes position by at least two world units between observations.
- Average rate at least 98% of target and P99 calling-thread CPU time at most one tick budget.
- No wall-clock gap over 250 ms. Turbo must finish without rejected or outstanding public jobs.

One failed movement check rules out confirmation even when CPU time is comfortably within budget. Passing a higher count does not retroactively certify a lower count. An unconfirmed result is insufficient evidence for the tested setting. A higher confirmed bot count alone cannot establish a higher human player limit.

| Linux series | Bots | Warm-up + sample per launch | Repeats per build |
|---|---|---|---|
| Sandbox sweep | 0, 8, 16, 24, 32, 48, 64, 80, 96, 100, 128 | 4 + 12 s | 1 |
| Sandbox confirmation | 80 and 100 | 5 + 18 s | 5 |
| Sandbox at the slot ceiling | 128 | 7 + 30 s | 5 |
| Mixed physics and GLua | 64 | 5 + 20 s | 5 |
| DarkRP | 96 | 5 + 16 s | 5 |
| Physics with 48 drum fixtures | 32 | 4 + 12 s | 3 |
| Repeated GLua queries | 32 | 4 + 14 s | 5 |
| Crowded spawn | 80 | 5 + 14 s | 1 |
| Map change | 8 | 3 + 6 s before the change | 3 |
| Idle cost, Vanilla, Safe and Balanced | 0 | 4 + 12 s | 5 |
| CPU affinity, 1, 2, 4, 6, 8 and 20 logical processors | 96 | 4 + 12 s | 1 per mask |
| Spatial and checksum requests, synchronous and worker API | 16 | 4 + 10 s | 5 per scene |
| HolyLib and Turbo together | 32 | 4 + 9 s | 1 compatibility check |

The initial 128-bot series included incomplete movement. We added the 80- and 100-bot confirmation series without changing the pass criteria. Repeated series rotate which variant starts a round. At five repeats and three variants, each build does not lead the same number of times. A single sweep, CPU mask or client map change is exploratory. Page caches were not flushed between launches. Startup and map markers include polling uncertainty. No independent cold-boot experiment was run.

Every chart uses actual measurements. Typical values are medians of per-run summaries. Whiskers show observed ranges where applicable. A small difference inside overlapping ranges is weak evidence. A 99.9th percentile in a short run can be the maximum. Read the [counter definitions](bench/README.md) and inspect the per-launch CSV traces before attributing an effect.

## Measurement gaps

Physics cost is the engine's last reported simulation duration. Awake fixture counts refer only to benchmark objects. The GLua workload timer covers the injected work. Hook instrumentation sees only supported hooks. These metrics overlap with whole-thread measurements. Neither the server nor the harness can separately attribute all time spent in networking, GC, engine internals, the scheduler or each addon. VM heap samples do not establish allocation rates. Process polling can miss short CPU or memory peaks.

WSL2 logical CPUs are scheduled by the host. They do not identify the physical core type. Both real-client processes share the same host. Network loss and ping are point samples. Wire bytes, packet choke, a separate remote client, production populations and heavily customized RP installations remain unmeasured.

## Reproduction

Run `python -B bench/replay.py` from a checkout to check the generated reports against the published samples. It uses the Python standard library and launches no games. It compares unpacked traces, charts and tables in a temporary directory. The manually documented CPU topology and shutdown studies are outside this command.

To collect new data, use isolated dedicated servers and run the [benchmark guide](bench/README.md) first. The release report pins the fixture revisions, launch inventory and platform. Its validation step recomputes measurements from traces. New experiments on different machines can use the general-purpose runner and chart commands.

```sh
python -B bench/publish.py --input docs/results --output rebuilt
python -B bench/client_report.py --input docs/results/clients.json --output rebuilt
python -B bench/density.py report --input docs/results/density-42 --output rebuilt --extended
python -B bench/guard_report.py --input docs/results/guardcost --output rebuilt
python -B bench/soak_report.py --input docs/results/soak.json --output rebuilt
python -B bench/pool_report.py --input docs/results/pool.csv --output rebuilt
python -B bench/windows_three.py --input docs/results/win3 --output rebuilt
python -B bench/windows_three.py --input docs/results/timer --output rebuilt --timer
python -B bench/windows_three.py --input docs/results/timer-repeat --output rebuilt --timer --confirmation
```

To replay the initial two-server experiment, use `python -B bench/density.py report --input docs/results/density --output rebuilt`. This writes the report and returns 1 because of the original overlap failure.

The [raw data](docs/results/) omits account names, IP addresses, Steam IDs, process IDs and local paths. Files are grouped by experiment. The report retains failed launches with their reason codes. The final game payload was frozen before the published measurements. Earlier exploratory runs and the superseded pre-refresh sweep are outside this data set.
