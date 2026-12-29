# Linux server measurements

**SRCDS Turbo 1.0.0** · 198 attempted launches · 198 completed · 0 failed

These measurements cover dedicated servers running inside WSL2 with local server bots on `gm_construct`. The [benchmark overview](../BENCHMARKS.md) describes the host, other platforms and client tests. Bot results cannot establish human player capacity.

Vanilla includes the shared probe and scenario. HolyLib 0.8 ran with `-holylib_enable_filesystem 0`. Turbo used Balanced unless marked Safe. The game reported build 261211, x86-64 and LuaJIT 2.1.0-beta3. All runs used 128 slots, seed 2718 and 20 logical CPUs except the affinity sweep.

## Direct comparisons

Each cell is the median across completed launches. The last column compares Turbo with Vanilla. Positive percentages mean Turbo took longer. Small differences may be noise.

| Test | Measure | Vanilla | HolyLib (FS off) | Turbo | Turbo vs Vanilla |
|---|---|---:|---:|---:|---:|
| Sandbox at the slot limit | Mean CPU, ms | 3.9502 | 4.0509 | 4.0142 | +1.62% |
| Sandbox at the slot limit | P99 CPU, ms | 5.6549 | 5.6970 | 5.6190 | -0.63% |
| Sandbox at the slot limit | Startup, s | 1.2112 | 1.5964 | 0.8564 | -29.29% |
| Mixed load | Mean CPU, ms | 3.3780 | 3.3939 | 3.1386 | -7.09% |
| DarkRP movement | Mean CPU, ms | 3.4029 | 3.5693 | 3.4407 | +1.11% |
| Physics fixtures | Physics, ms | 0.3259 | 0.3329 | 0.3355 | +2.94% |
| GLua queries | Query loop, ms | 0.4120 | 0.4366 | 0.3213 | -22.01% |
| Map change | Map change, s | 0.2016 | 0.2067 | 0.1816 | -9.92% |

## Reading the results

- **OK** counts successful launches out of attempts. The starting build rotates between rounds. A failed launch stays in its summary and disqualifies that setting from the load checks. It contributes no timings to medians or ranges.
- **Median and range** describe separate launches. The second line in a cell and the chart whiskers give the observed minimum and maximum. A single result has no range. A dash means no measurement. The 12 s sweep, 18 s repeats and 30 s repeats remain separate.
- **Mean CPU** and **P99 CPU** use the calling thread’s CPU clock between Tick callbacks. **P99 interval** uses elapsed wall time, including waits. Each launch uses nearest-rank P99. Rate equals the count of intervals divided by their total duration in seconds.
- **Cadence** requires a clean run, input and movement for every bot, at least 98% of the 66.67 Hz target and no interval above 250 ms. The **full check** also requires at least five launches, P99 CPU within the tick budget of about 15 ms in every launch, a shutdown marker and zero jobs left or dropped by Turbo. The highest passing count is a lower bound for the tested workload.
- **Queue monitoring** adds work only to runs with Turbo. The harness calls `SRCDSTurboNative.stats()` every 67 ticks and at completion. Short spikes can fall between checks. The generator verifies zero workers in Safe and on one logical CPU, one worker on two CPUs and two on larger Balanced allocations.
- **Startup** measures launch to InitPostEntity. External polling adds uncertainty to startup and map timing. The harness samples process memory and CPU about every 250 ms. Peak RSS may miss short spikes. 100% CPU represents one logical processor.
- **GLua**, **physics**, **call**, **delivery** and **worker** times use the arithmetic mean per launch unless marked P99. The [harness guide](../bench/README.md) documents the timing boundaries and counters.

## Sandbox bot sweep

One launch per build at each load. The cadence check identifies candidates for repeat testing.

Warm-up 4 s · Measurement 12 s · 1 launch per build and setting

![Game thread CPU time per tick](assets/bench/matrix/thread-avg-ms.svg)

![Observed tick rate](assets/bench/matrix/actual-hz.svg)

![P99 game thread CPU time](assets/bench/matrix/thread-p99-ms.svg)

[P99 tick interval](assets/bench/matrix/interval-p99-ms.svg) · [Game thread CPU utilization](assets/bench/matrix/thread-pct.svg) · [Peak sampled working set](assets/bench/matrix/rss-peak-mib.svg) · [Highest bot load passing the cadence check](assets/bench/matrix/load.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz |
|---:|---|---:|---:|---:|---:|---:|
| 0 | Vanilla | 1/1 | 0.2292 | 0.380 | 15.271 | 66.67 |
| 0 | HolyLib (FS off) | 1/1 | 0.2710 | 0.512 | 15.367 | 66.67 |
| 0 | SRCDS Turbo | 1/1 | 0.2490 | 0.440 | 15.203 | 66.67 |
| 8 | Vanilla | 1/1 | 0.5142 | 0.841 | 15.161 | 66.67 |
| 8 | HolyLib (FS off) | 1/1 | 0.5450 | 0.954 | 15.119 | 66.67 |
| 8 | SRCDS Turbo | 1/1 | 0.5354 | 0.945 | 15.147 | 66.67 |
| 16 | Vanilla | 1/1 | 0.6981 | 1.140 | 15.117 | 66.67 |
| 16 | HolyLib (FS off) | 1/1 | 0.6993 | 1.152 | 15.136 | 66.67 |
| 16 | SRCDS Turbo | 1/1 | 0.7253 | 1.187 | 15.134 | 66.67 |
| 24 | Vanilla | 1/1 | 0.9059 | 1.476 | 15.168 | 66.67 |
| 24 | HolyLib (FS off) | 1/1 | 0.9143 | 1.388 | 15.141 | 66.67 |
| 24 | SRCDS Turbo | 1/1 | 0.8832 | 1.447 | 15.137 | 66.67 |
| 32 | Vanilla | 1/1 | 1.0955 | 1.655 | 15.306 | 66.67 |
| 32 | HolyLib (FS off) | 1/1 | 1.1267 | 1.786 | 15.244 | 66.67 |
| 32 | SRCDS Turbo | 1/1 | 1.0868 | 1.652 | 15.129 | 66.67 |
| 48 | Vanilla | 1/1 | 1.4935 | 2.289 | 15.134 | 66.67 |
| 48 | HolyLib (FS off) | 1/1 | 1.6108 | 2.491 | 15.206 | 66.67 |
| 48 | SRCDS Turbo | 1/1 | 1.5244 | 2.231 | 15.217 | 66.67 |
| 64 | Vanilla | 1/1 | 1.9330 | 2.793 | 15.180 | 66.67 |
| 64 | HolyLib (FS off) | 1/1 | 2.0180 | 2.886 | 15.271 | 66.67 |
| 64 | SRCDS Turbo | 1/1 | 1.9260 | 2.775 | 15.268 | 66.67 |
| 80 | Vanilla | 1/1 | 2.3623 | 3.330 | 15.159 | 66.67 |
| 80 | HolyLib (FS off) | 1/1 | 2.4146 | 3.352 | 15.194 | 66.67 |
| 80 | SRCDS Turbo | 1/1 | 2.3711 | 3.339 | 15.237 | 66.67 |
| 96 | Vanilla | 1/1 | 2.8796 | 4.084 | 15.228 | 66.67 |
| 96 | HolyLib (FS off) | 1/1 | 2.9391 | 4.176 | 15.148 | 66.67 |
| 96 | SRCDS Turbo | 1/1 | 2.8185 | 4.254 | 15.219 | 66.67 |
| 100 | Vanilla | 1/1 | 2.9301 | 4.075 | 15.196 | 66.67 |
| 100 | HolyLib (FS off) | 1/1 | 2.9875 | 4.150 | 15.223 | 66.67 |
| 100 | SRCDS Turbo | 1/1 | 2.9420 | 4.393 | 15.252 | 66.67 |
| 128 | Vanilla | 1/1 | 3.8128 | 5.209 | 15.242 | 66.67 |
| 128 | HolyLib (FS off) | 1/1 | 3.8403 | 5.403 | 15.284 | 66.67 |
| 128 | SRCDS Turbo | 1/1 | 3.8200 | 5.638 | 15.308 | 66.67 |

[matrix summary](results/matrix/summary.json) ([traces](results/matrix/))

## Highest confirmed Sandbox load

Each build had five launches at each load. Runs with 80 or 100 bots used 5 s of warm-up and 18 s of measurement. At 128 bots those windows were 7 s and 30 s. The single-launch sweep contributes no trials to this check. Each bar shows the highest tested count that passed all five times.

For each bot, at least one pair of consecutive position samples must differ by two units or more. Spawn collisions or the paths bots take can affect this check. Differences in confirmed counts alone cannot establish CPU headroom. A pass at a higher load does not imply a pass at all lower loads.

![Highest bot load passing the full check](assets/bench/capacity/confirmed.svg)

The extremes below cover completed launches. A failed launch disqualifies the whole setting. The following sections list individual exceptions.

| Bots | Build | Min. moved | Lowest Hz | Highest P99 CPU, ms | Longest interval, ms | Full check |
|---:|---|---:|---:|---:|---:|---|
| 80 | Vanilla | 80 | 66.666 | 3.890 | 19.837 | Passed |
| 80 | HolyLib (FS off) | 80 | 66.667 | 3.615 | 20.182 | Passed |
| 80 | SRCDS Turbo | 80 | 66.667 | 3.546 | 20.209 | Passed |
| 100 | Vanilla | 100 | 66.667 | 4.423 | 19.324 | Passed |
| 100 | HolyLib (FS off) | 98 | 66.667 | 4.358 | 20.157 | Unconfirmed |
| 100 | SRCDS Turbo | 98 | 66.667 | 4.298 | 19.570 | Unconfirmed |
| 128 | Vanilla | 124 | 66.667 | 5.706 | 20.057 | Unconfirmed |
| 128 | HolyLib (FS off) | 126 | 66.667 | 6.048 | 20.319 | Unconfirmed |
| 128 | SRCDS Turbo | 128 | 66.666 | 5.943 | 20.163 | Passed |

## Sandbox at 80 and 100 bots

These repeated measurements test two loads below the slot limit.

Warm-up 5 s · Measurement 18 s · 5 launches per build and setting

![Game thread CPU time per tick](assets/bench/capacity/thread-avg-ms.svg)

[P99 game thread CPU time](assets/bench/capacity/thread-p99-ms.svg) · [Observed tick rate](assets/bench/capacity/actual-hz.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz |
|---:|---|---:|---:|---:|---:|---:|
| 80 | Vanilla | 5/5 | 2.3993<br>2.3519–2.4907 | 3.454<br>3.273–3.890 | 15.228<br>15.199–15.408 | 66.67<br>66.67–66.67 |
| 80 | HolyLib (FS off) | 5/5 | 2.4216<br>2.4159–2.4808 | 3.544<br>3.347–3.615 | 15.225<br>15.216–15.268 | 66.67<br>66.67–66.67 |
| 80 | SRCDS Turbo | 5/5 | 2.4045<br>2.3657–2.4462 | 3.459<br>3.289–3.546 | 15.228<br>15.221–15.325 | 66.67<br>66.67–66.67 |
| 100 | Vanilla | 5/5 | 2.9502<br>2.8734–3.0093 | 4.141<br>3.857–4.423 | 15.248<br>15.221–15.262 | 66.67<br>66.67–66.67 |
| 100 | HolyLib (FS off) | 5/5 | 3.0525<br>3.0108–3.1069 | 4.272<br>4.212–4.358 | 15.230<br>15.202–15.319 | 66.67<br>66.67–66.67 |
| 100 | SRCDS Turbo | 5/5 | 2.9280<br>2.9132–2.9404 | 4.092<br>3.981–4.298 | 15.257<br>15.219–15.291 | 66.67<br>66.67–66.67 |

- `capacity/0005-holy_nofs-100` 98 of 100 bots moved.
- `capacity/0029-turbo-100` 98 of 100 bots moved.

[capacity summary](results/capacity/summary.json) ([traces](results/capacity/))

## Sandbox at the slot limit

These longer runs test the full criterion at 128 bots. Loads above 128 were untested.

Warm-up 7 s · Measurement 30 s · 5 launches per build and setting

![P99 game thread CPU time](assets/bench/boundary/thread-p99-ms.svg)

[Game thread CPU time per tick](assets/bench/boundary/thread-avg-ms.svg) · [Server startup](assets/bench/boundary/startup-s.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | Startup, s | Peak RSS, MiB |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 128 | Vanilla | 5/5 | 3.9502<br>3.9088–3.9663 | 5.655<br>5.546–5.706 | 15.324<br>15.305–15.369 | 66.67<br>66.67–66.67 | 1.211<br>0.829–2.322 | 296.89<br>296.52–297.07 |
| 128 | HolyLib (FS off) | 5/5 | 4.0509<br>3.9403–4.1504 | 5.697<br>5.452–6.048 | 15.325<br>15.254–15.352 | 66.67<br>66.67–66.67 | 1.596<br>0.893–2.946 | 313.77<br>313.48–313.88 |
| 128 | SRCDS Turbo | 5/5 | 4.0142<br>3.8922–4.0757 | 5.619<br>5.580–5.943 | 15.333<br>15.289–15.347 | 66.67<br>66.67–66.67 | 0.856<br>0.588–3.536 | 297.63<br>297.43–297.67 |

- `boundary/0004-holy_nofs-128` 126 of 128 bots moved.
- `boundary/0008-vanilla-128` 124 of 128 bots moved.
- `boundary/0009-holy_nofs-128` 126 of 128 bots moved.
- `boundary/0015-vanilla-128` 126 of 128 bots moved.

[boundary summary](results/boundary/summary.json) ([traces](results/boundary/))

## Mixed load

Each tick combines 48 physics fixtures with 16 batches of GLua queries.

Warm-up 5 s · Measurement 20 s · 5 launches per build and setting

![Game thread CPU time per tick](assets/bench/mixed/thread-avg-ms.svg)

[Physics simulation time](assets/bench/mixed/physics-avg-ms.svg) · [Scripted GLua query workload](assets/bench/mixed/lua-work-avg-ms.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | Physics, ms | GLua, ms |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 64 | Vanilla | 5/5 | 3.3780<br>3.3383–3.3944 | 5.194<br>5.080–5.311 | 15.198<br>15.168–15.253 | 66.67<br>66.67–66.67 | 0.4616<br>0.4451–0.4645 | 0.9949<br>0.9715–0.9988 |
| 64 | HolyLib (FS off) | 5/5 | 3.3939<br>3.3696–3.4640 | 5.110<br>5.028–5.395 | 15.189<br>15.178–15.200 | 66.67<br>66.67–66.67 | 0.4470<br>0.4421–0.4653 | 0.9864<br>0.9632–1.0008 |
| 64 | SRCDS Turbo | 5/5 | 3.1386<br>3.0614–3.2029 | 4.962<br>4.701–5.107 | 15.261<br>15.199–15.322 | 66.67<br>66.67–66.67 | 0.4602<br>0.4440–0.4656 | 0.7357<br>0.7154–0.7550 |

- `mixed/0003-turbo-64` 62 of 64 bots moved.
- `mixed/0013-holy_nofs-64` 63 of 64 bots moved.

[mixed summary](results/mixed/summary.json) ([traces](results/mixed/))

## DarkRP movement

Bots run the regular movement script in DarkRP. This excludes custom roleplay addons and player economies.

Warm-up 5 s · Measurement 16 s · 5 launches per build and setting

![Game thread CPU time per tick](assets/bench/darkrp/thread-avg-ms.svg)

[P99 game thread CPU time](assets/bench/darkrp/thread-p99-ms.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz |
|---:|---|---:|---:|---:|---:|---:|
| 96 | Vanilla | 5/5 | 3.4029<br>3.3973–3.4657 | 4.892<br>4.470–5.009 | 15.223<br>15.166–15.412 | 66.67<br>66.67–66.67 |
| 96 | HolyLib (FS off) | 5/5 | 3.5693<br>3.4977–3.6388 | 4.930<br>4.896–5.049 | 15.236<br>15.204–15.272 | 66.67<br>66.67–66.67 |
| 96 | SRCDS Turbo | 5/5 | 3.4407<br>3.3952–3.5494 | 4.774<br>4.642–5.121 | 15.209<br>15.185–15.226 | 66.67<br>66.67–66.67 |

[darkrp summary](results/darkrp/summary.json) ([traces](results/darkrp/))

## Physics fixtures

The harness periodically lifts 48 metal drums. Physics time comes from the engine’s last simulation report.

Warm-up 4 s · Measurement 12 s · 3 launches per build and setting

![Physics simulation time](assets/bench/physics/physics-avg-ms.svg)

[P99 game thread CPU time](assets/bench/physics/thread-p99-ms.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | Physics, ms |
|---:|---|---:|---:|---:|---:|---:|---:|
| 32 | Vanilla | 3/3 | 1.4419<br>1.4014–1.5063 | 2.190<br>2.108–2.213 | 15.154<br>15.152–15.297 | 66.67<br>66.67–66.67 | 0.3259<br>0.3145–0.3340 |
| 32 | HolyLib (FS off) | 3/3 | 1.5102<br>1.4683–1.5422 | 2.206<br>2.191–2.269 | 15.156<br>15.138–15.211 | 66.67<br>66.67–66.67 | 0.3329<br>0.3225–0.3430 |
| 32 | SRCDS Turbo | 3/3 | 1.5162<br>1.4496–1.5210 | 2.452<br>2.135–2.540 | 15.242<br>15.215–15.402 | 66.67<br>66.67–66.67 | 0.3355<br>0.3195–0.3363 |

[physics summary](results/physics/summary.json) ([traces](results/physics/))

## GLua queries

The timed loop runs 16 batches of proximity, class and player queries per tick. The same calls run on each build.

Warm-up 4 s · Measurement 14 s · 5 launches per build and setting

![Scripted GLua query workload](assets/bench/lua/lua-work-avg-ms.svg)

[Game thread CPU time per tick](assets/bench/lua/thread-avg-ms.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | GLua, ms |
|---:|---|---:|---:|---:|---:|---:|---:|
| 32 | Vanilla | 5/5 | 1.4843<br>1.4647–1.5215 | 2.418<br>2.335–2.435 | 15.176<br>15.145–15.244 | 66.67<br>66.67–66.67 | 0.4120<br>0.4098–0.4159 |
| 32 | HolyLib (FS off) | 5/5 | 1.5400<br>1.5263–1.6056 | 2.573<br>2.521–2.613 | 15.193<br>15.140–15.320 | 66.67<br>66.67–66.67 | 0.4366<br>0.4220–0.4373 |
| 32 | SRCDS Turbo | 5/5 | 1.4399<br>1.3651–1.4834 | 2.372<br>2.307–2.434 | 15.182<br>15.164–15.361 | 66.67<br>66.67–66.67 | 0.3213<br>0.3034–0.3281 |

[lua summary](results/lua/summary.json) ([traces](results/lua/))

## Clustered spawns

The initial spacing falls from 128 to 45 units. Bots can move apart after spawning.

Warm-up 5 s · Measurement 14 s · 1 launch per build and setting

![P99 bot movement window](assets/bench/cluster/bot-span-p99-ms.svg)

[Game thread CPU time per tick](assets/bench/cluster/thread-avg-ms.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | P99 movement, ms |
|---:|---|---:|---:|---:|---:|---:|---:|
| 80 | Vanilla | 1/1 | 2.5524 | 3.892 | 15.246 | 66.67 | 3.094 |
| 80 | HolyLib (FS off) | 1/1 | 2.5523 | 3.731 | 15.234 | 66.67 | 2.829 |
| 80 | SRCDS Turbo | 1/1 | 2.5362 | 3.815 | 15.225 | 66.67 | 3.167 |

- `cluster/0001-vanilla-80` 76 of 80 bots moved.
- `cluster/0002-holy_nofs-80` 76 of 80 bots moved.
- `cluster/0003-turbo-80` 78 of 80 bots moved.

[cluster summary](results/cluster/summary.json) ([traces](results/cluster/))

## Map change

After the tick window, the server changes from `gm_construct` to `gm_flatgrass`. Timing ends at the destination’s InitPostEntity marker.

Warm-up 3 s · Measurement 6 s · 3 launches per build and setting

![Map change](assets/bench/change/map-change-s.svg)

[Server startup](assets/bench/change/startup-s.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | Startup, s | Change, s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 8 | Vanilla | 3/3 | 0.4955<br>0.4855–0.5370 | 0.804<br>0.723–0.906 | 15.161<br>15.129–15.523 | 66.67<br>66.67–66.67 | 1.182<br>1.152–2.889 | 0.202<br>0.181–0.263 |
| 8 | HolyLib (FS off) | 3/3 | 0.5392<br>0.5287–0.5941 | 0.936<br>0.889–0.990 | 15.164<br>15.143–15.197 | 66.67<br>66.67–66.67 | 1.717<br>1.313–3.033 | 0.207<br>0.203–0.283 |
| 8 | SRCDS Turbo | 3/3 | 0.4902<br>0.4844–0.4928 | 0.768<br>0.733–0.787 | 15.240<br>15.131–15.386 | 66.67<br>66.67–66.67 | 0.915<br>0.851–2.789 | 0.182<br>0.182–0.262 |

[change summary](results/change/summary.json) ([traces](results/change/))

## Empty server overhead

Hibernation thinking stays enabled. Safe disables workers and query wrappers. The differences include the addon, its configuration and run-to-run noise.

Warm-up 4 s · Measurement 12 s · 5 launches per build and setting

- Turbo Safe relative to Vanilla measured +4.75 µs per tick and +0.48 MiB peak RSS.
- SRCDS Turbo relative to Vanilla measured +5.40 µs per tick and +0.63 MiB peak RSS.

![Game thread CPU time per tick](assets/bench/overhead/thread-avg-ms.svg)

[Peak sampled working set](assets/bench/overhead/rss-peak-mib.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | Peak RSS, MiB |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | Vanilla | 5/5 | 0.2353<br>0.2280–0.2533 | 0.407<br>0.378–0.474 | 15.150<br>15.116–15.275 | 66.67<br>66.67–66.67 | 192.13<br>192.01–192.22 |
| 0 | Turbo Safe | 5/5 | 0.2400<br>0.2380–0.2521 | 0.427<br>0.413–0.466 | 15.192<br>15.097–15.241 | 66.67<br>66.67–66.67 | 192.61<br>192.49–192.72 |
| 0 | SRCDS Turbo | 5/5 | 0.2407<br>0.2379–0.2481 | 0.418<br>0.386–0.421 | 15.164<br>15.100–15.209 | 66.67<br>66.67–66.67 | 192.76<br>192.60–192.93 |

[overhead summary](results/overhead/summary.json) ([traces](results/overhead/))

## Processor allocation

Each affinity mask contains the first N logical CPUs available to the Linux guest. This varies scheduler placement and the automatic worker limit. The host chooses physical cores, SMT siblings and P/E placement. Ordinary movement submits no synthetic jobs.

Warm-up 4 s · Measurement 12 s · 1 launch per build and setting

![Game thread CPU time by processor allocation](assets/bench/scaling/scaling-thread-avg-ms.svg)

[P99 thread CPU time by processor allocation](assets/bench/scaling/scaling-thread-p99-ms.svg) · [Tick rate by processor allocation](assets/bench/scaling/scaling-actual-hz.svg)

| vCPUs | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | Process CPU, % | Workers |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Vanilla | 1/1 | 2.9229 | 4.114 | 15.178 | 66.67 | 19.82 | — |
| 1 | HolyLib (FS off) | 1/1 | 2.8887 | 4.093 | 15.284 | 66.67 | 19.64 | — |
| 1 | SRCDS Turbo | 1/1 | 2.8259 | 4.219 | 15.227 | 66.67 | 19.24 | 0 |
| 2 | Vanilla | 1/1 | 2.8453 | 4.053 | 15.242 | 66.67 | 19.58 | — |
| 2 | HolyLib (FS off) | 1/1 | 2.9282 | 3.994 | 15.352 | 66.67 | 20.25 | — |
| 2 | SRCDS Turbo | 1/1 | 2.8350 | 4.111 | 15.306 | 66.67 | 19.39 | 1 |
| 4 | Vanilla | 1/1 | 2.8360 | 4.019 | 15.262 | 66.67 | 19.56 | — |
| 4 | HolyLib (FS off) | 1/1 | 2.9218 | 4.244 | 15.215 | 66.67 | 20.17 | — |
| 4 | SRCDS Turbo | 1/1 | 2.8657 | 4.089 | 15.215 | 66.67 | 19.76 | 2 |
| 6 | Vanilla | 1/1 | 2.8189 | 4.355 | 15.246 | 66.67 | 19.41 | — |
| 6 | HolyLib (FS off) | 1/1 | 2.9040 | 4.307 | 15.264 | 66.67 | 20.08 | — |
| 6 | SRCDS Turbo | 1/1 | 2.8781 | 4.344 | 15.229 | 66.67 | 19.81 | 2 |
| 8 | Vanilla | 1/1 | 2.8362 | 3.982 | 15.216 | 66.67 | 19.41 | — |
| 8 | HolyLib (FS off) | 1/1 | 2.8825 | 4.073 | 15.281 | 66.67 | 19.92 | — |
| 8 | SRCDS Turbo | 1/1 | 2.8522 | 3.946 | 15.548 | 66.67 | 19.66 | 2 |
| 20 | Vanilla | 1/1 | 2.8546 | 4.127 | 15.247 | 66.67 | 19.65 | — |
| 20 | HolyLib (FS off) | 1/1 | 2.9534 | 4.285 | 15.206 | 66.67 | 20.34 | — |
| 20 | SRCDS Turbo | 1/1 | 2.8780 | 4.017 | 15.324 | 66.70 | 19.83 | 2 |

- `scale6/0001-vanilla-96` 94 of 96 bots moved.

[scale1 summary](results/scale1/summary.json) ([traces](results/scale1/)) · [scale2 summary](results/scale2/summary.json) ([traces](results/scale2/)) · [scale4 summary](results/scale4/summary.json) ([traces](results/scale4/)) · [scale6 summary](results/scale6/summary.json) ([traces](results/scale6/)) · [scale8 summary](results/scale8/summary.json) ([traces](results/scale8/)) · [scale20 summary](results/scale20/summary.json) ([traces](results/scale20/))

## Compatibility check

One launch combines Turbo and HolyLib with HolyLib’s filesystem module disabled. This checks coexistence in the mixed scene.

Warm-up 4 s · Measurement 9 s · 1 launch per build and setting

![Game thread CPU time per tick](assets/bench/together/thread-avg-ms.svg)

| Bots | Build | OK | Mean CPU, ms | P99 CPU, ms | P99 interval, ms | Rate, Hz | Physics, ms | GLua, ms |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 32 | Both (FS off) | 1/1 | 2.0514 | 3.147 | 15.145 | 66.67 | 0.3345 | 0.5001 |

[together summary](results/together/summary.json) ([traces](results/together/))

## Opt-in addon workloads

Both workloads issue two requests per tick for a fixed tick count based on the 10 s target. Eight fixtures rotate in a fixed order. The harness checks every answer. Call time ends when the function returns. Delivery includes callback scheduling, which can take another tick. Throughput includes the final drain. A shorter call may still mean a longer wait for the answer. Addons must use the worker API explicitly.

### Synthetic spatial queries

Each call returns counts and nearest indices for 128 spheres over 1,024 points. Vanilla scans the arrays in Lua. Turbo submits a snapshot to a worker.

Warm-up 4 s · Measurement 10 s · 5 launches per build and setting

![Synchronous work per request](assets/bench/spatial/request-avg-ms.svg)

![End-to-end response time](assets/bench/spatial/response-avg-ms.svg)

[Game thread CPU time per tick](assets/bench/spatial/thread-avg-ms.svg)

| Bots | Build | OK | Mean CPU, ms | Call, ms | Delivery, ms | P99 delivery, ms | Worker, ms | Jobs/s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 16 | Vanilla | 5/5 | 1.0373<br>1.0125–1.0636 | 0.1689<br>0.1688–0.1729 | 0.1691<br>0.1689–0.1730 | 0.2000<br>0.1910–0.2270 | — | 133.34<br>133.33–133.34 |
| 16 | SRCDS Turbo | 5/5 | 0.8259<br>0.8023–0.8497 | 0.0435<br>0.0432–0.0440 | 14.9087<br>14.8963–14.9937 | 15.5000<br>15.2710–15.6700 | 0.0857<br>0.0854–0.0877 | 133.13<br>133.13–133.14 |

[spatial summary](results/spatial/summary.json) ([traces](results/spatial/))

### Synthetic checksums

Each call computes a CRC for a 64 KiB payload. Vanilla calls `util.CRC` directly. Turbo copies the payload to a worker.

Warm-up 4 s · Measurement 10 s · 5 launches per build and setting

![Synchronous work per request](assets/bench/checksum/request-avg-ms.svg)

![End-to-end response time](assets/bench/checksum/response-avg-ms.svg)

[Game thread CPU time per tick](assets/bench/checksum/thread-avg-ms.svg)

| Bots | Build | OK | Mean CPU, ms | Call, ms | Delivery, ms | P99 delivery, ms | Worker, ms | Jobs/s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 16 | Vanilla | 5/5 | 0.8843<br>0.8668–0.8854 | 0.0832<br>0.0827–0.0848 | 0.0833<br>0.0829–0.0850 | 0.1020<br>0.0970–0.1220 | — | 133.34<br>133.33–133.34 |
| 16 | SRCDS Turbo | 5/5 | 0.7669<br>0.7620–0.8337 | 0.0162<br>0.0149–0.0188 | 15.0043<br>14.6972–15.0307 | 15.2520<br>15.1940–15.2850 | 0.1063<br>0.1060–0.1072 | 133.13<br>133.13–133.13 |

[checksum summary](results/checksum/summary.json) ([traces](results/checksum/))

## Rebuild from the published data

From the repository root, use Python 3.10 or newer. The report generator uses the standard library.

```sh
python -B bench/publish.py --input docs/results --output rebuilt
```

Each summary lists launches in execution order. For every completed launch, its local run label selects `.csv.gz` tick data, `.host.json.gz` host samples and, where applicable, `.jobs.csv.gz` request timings. Negative counters in CSV indicate unavailable samples. The generator validates the release plan, recomputes rates, distributions and sampled memory statistics, and checks them against the summaries. The [runner](../bench/README.md) can also record new experiments on other hardware. Use `bench/charts.py` to plot those separately.
