# Game-thread research

## 2026-12-30 · Baseline and instrumentation

The v1.0.0 report showed slower plain Sandbox and DarkRP, smaller mixed-scene CPU time and lower Windows interval jitter. The previous 12 to 30 second trials are context only. Fresh comparisons use the Linux x86-64 branch of app 4020, engine build 27328237, game 261211 on an i5-13600KF. The game binary and Lua sources in the lab are unchanged.

WSL exposes the software sampling clock. The hardware PMU does not expose cycles. Use a separate profile run in addition to uninstrumented trials. Measure GLua dispatch, physics, native modules and total process CPU separately. Stock and Turbo 1.0.0 Sandbox screens launched with two rotations.

## Phase sampling and first interventions

Vanilla averaged 5.613689 and 5.407856 ms in the two fresh 14 s Sandbox trials, v1.0.0 5.951837 and 5.594819 ms. Both orders kept all bots moving. Use these as discovery observations only. The paired point estimate is 0.955×. The active host is slower than the historical report.

The deeper CPU-clock sampler saw a Lua frame in an estimated 17.89%, 22.14%, 39.08% of all game-thread CPU in Sandbox, DarkRP and Mixed. Even removing every such sample, including synchronous engine calls below Lua, implies only 1.218× and 1.284× in the two movement workloads. Truncation and missing frames limit that model. Including every unknown chain raises those estimates to 1.297× and 1.401×. Mixed needs an 85.3% reduction of the observed inclusive region. Scripted queries alone account for 27.06% of Mixed. All sampled launches, including the invalid 62/64 and incomplete first-pass analyses, remain archived.

Fast1 tested a guarded grounded activity selection, larger LuaJIT limits and parallel snapshots. In alternating order, stock 5.6504 and 5.4019 ms, activity 5.4152 and 5.1454 ms. The JIT results changed sign. One parallel-snapshot trial lost movement on two bots. Bots do not establish transmission throughput. Proceed to movement, combined changes, engine memory allocation and an ordered query oracle. No release inference from 7 s screens.

The first extended smoke finished ten separate processes. The RP, combat, entity churn, query, message, cleanup, NPC, active, welded and quiet fixtures all completed. Full workload parity is a separate check.

## Movement dispatch and memory

Motion1 took 15 fresh processes. One profiled run and one use-plus-moves run had 126/128 moving bots. Exclude both. The stock endpoints were 6.3364 and 5.6711 ms. The three movement method short paths achieved 5.3937 and 5.4837 ms. Adding FindUseEntity and grounded activity yielded 5.5345 and 5.4201 ms. The source-guarded methods were active in the startup and teardown logs. Setup alone, use alone and method tracing are one-off diagnostic runs. The measured trace call is synchronous against live geometry.

The per-process allocator screens produced 5.1431 and 5.1539 ms with jemalloc, 7.0810 and 5.3341 ms with mimalloc. These comparisons have variable wall-defined work and a slow first control. Retest under the stricter protocol. Neither allocator is included in Turbo.

Next candidate combines adaptive array and compression cache admission, deferred reporting when telemetry is off, and lab-only movement and activity guards. The latter depend on the exact stock sources and remain experimental. The ordinary server has no benchmark awareness. The fixed-step runner validates command counts, jumps, use requests and delivered physics and query work separately.

## Fixed-step controls, ordered query check and ablation

Work1 observed one matched DarkRP pair at 6.247815 / 5.450201 ms and one Mixed pair at 6.213078 / 8.350016 ms. No CI from a single pair. Sandbox 126/128 in Vanilla invalidates both arms. The default spawn fallback can leave several bots sharing a spot. The next protocol plans the grid before adding bots, reserves alternate clear cells for obstructed hulls, and restores the same layout before warmup in both arms. Keep series with different harness hashes separate.

In the first oracle capture only 60 of 64 moved. The second (check4, seed 4837) moved 64/64 with five alternate spawns. Both showed the same failure. 704/704 box queries returned different entity sets, even after each of three filters. Whole-world variants disagreed on all 44 checks. All 44 direct repeat queries agreed, including order. No timing comparisons use the oracle. The latter diagnostic process overlapped staging addon files, never another SRCDS process. The second capture estimated 225 µs for the 112-object OBB snapshot, 3700 µs for the 1483-object world, 208 µs per stock sphere call and 833 µs for encoding the smaller snapshot alone. This path cannot replace stock semantics. No snapshot reuse across operations without reliable invalidation on direct native moves, callbacks, spawns and removals.

Work1 at 32 bots screened a native-only load, bare wrappers and individual query, compression, 2-worker, telemetry (synchronous and asynchronous), observation guard, hook profiler and combined configurations. Between the two stock endpoints CPU changed from 2.229 to 3.913 ms. Avoid causal interpretations of the single-arm deltas. Measured native clock instrumentation in the last snapshots was 0.86 to 6.24 µs per tick across the three principal pilots. Export was 238 to 537 µs once per second. Neither adding threads nor removing telemetry can explain a third of the tick here. The standalone dashboard is outside SRCDS. Config is read at start and explicit reload. Logging is event driven. No per-tick file polling exists to remove.

GCC 13.3 O3, LTO, PGO and Clang 18.1 O3, ThinLTO, PGO passed standalone native tests and LuaJIT ABI smoke. Their median process CPU for the native tests was 9.389, 10.144, 10.357, 9.573, 10.414, 10.733 ms respectively. The test is independent of game speed. Local builds require GLIBC 2.34 and GLIBCXX 3.4.31 versus GLIBC 2.17 for the compatible Zig binary. AVX2 runtime dispatch on 112 points and 16 spheres passed 3584 matches against a scalar reference and saved around 0.36 µs per batch. The point kernel cannot substitute for world collision geometry.

## Balanced research build b93f176

The assembled Linux addon reproduces the experimental autorun SHA-256 1cabe59ccf6314ec7a04db3c05fce2152034801525bacfddab381e6d8dfa0088 and all four scripts match the tested payload. Native SHA-256 bdda5bcb27f1952b93b5423bec9dbf459b1e0e6d037ecfdc6f8cf99b1a99bda6 matches the published Zig module. A second source assembly reproduced the same files. Additional differential tests covered 40,960 movement and 81,920 activity cases using stock Lua and simulated engine methods. This is insufficient for client prediction or live-addon equivalence claims.

Check4 used fixed inputs at seed 4837. Each of 128/96/64 bots delivered 534 commands and moved in both primary arms. The mixed test drove 48 bodies and 34,176 scripted queries. This is a single short screen in each scene, with reverse order in DarkRP. The existing HolyLib 0.8 build needs filesystem disabled on this lab setup. Native HolyLib startup emitted warnings even when all participants moved. The HolyLib combination disabled the experimental motion paths and the two query caches.

| Mean game-thread CPU, ms | Vanilla | HolyLib, filesystem off | Turbo 1.0.0 | Adaptive only | Candidate | Candidate with HolyLib | Candidate speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sandbox | 5.4877 | 6.5389 | 5.2968 | 5.6409 | 5.2131 | 6.7757 | 1.053× |
| DarkRP | 5.1478 | 4.9429 | 5.2792 | 4.8566 | 4.8131 | 5.1484 | 1.070× |
| Mixed | 4.5008 | 4.7828 | 4.8839 | 4.3776 | 4.2995 | 4.9846 | 1.047× |

Scale4 screened the adaptive variant on Mixed at 64 bots, 400 steps, 25,600 commands per process. Requests were 0, 1, 2, 4, 6, 8, auto. The unrestricted process started 0, 1, 2, 4, 6, 8, 2 workers and measured 4.386, 4.724, 5.198, 5.056, 4.935, 4.908, 4.239 ms. On a two-CPU mask the actual pool sizes were 0, 1, 2, 2, 2, 2, 1 with 4.341, 4.591, 4.412, 4.698, 4.603, 4.654, 4.438 ms. No dropped or outstanding public jobs. There are no asynchronous game jobs for these stock calls. Only the optional telemetry export uses workers. The spread at identical thread counts precludes choosing a winner. Parallel snapshot submission at default settings is off and parallel entity packing is already on. No threaded physics cvar is present in this build. No gameplay cvars were changed in the candidate.

## Slot and physics screens

Limit4 reached the slot ceiling before either arm missed the 1.5-interval threshold. See [the per-level table](RESEARCH_NOTES.md). This single series cannot rank the variants. The physics-only active case used 100, 250, 500 and 1000 drums with observed mean physics costs 0.387, 1.199, 2.567 and 5.621 ms. In the last trial, game-thread CPU averaged 6.779 ms and reached 8.642 ms at P99. Physics duration is an engine interval and is not a disjoint CPU measurement.

The first quiet runs at 500 and 1000 failed with peak awake counts of 15 and 30 respectively. Preserve the failures and retest both arms with the grid further from the map centre and a longer common warmup. No body is frozen, forced to sleep or given altered damping.

## Matched high load, waits and idle physics

At 128 subscriptions and 128 bots, 400 steps delivered exactly 51,200 bot commands and 51,200 subscription batches in each arm. CPU time fell from 20.897 to 17.371 ms (1.203×) in one pair. Both arms lost tickrate. The [full table](RESEARCH_NOTES.md) records all four load levels. The candidate missed the CPU deadline on 387/400 ticks at the highest work setting.

The neutral scheduler observer identified timer sleeps without subtracting explicit lock waits. Only the Sandbox pair passed both proxy quality checks. The elapsed estimate was 4.36 / 4.46 ms. Total CPU was 4.30 / 4.45 ms. This diagnostic did not reproduce a Sandbox gain.

The repeated quiet fixtures moved the grid to 4096 units from the starting location on gm_flatgrass and used 12 seconds of common warmup. Both stock and candidate delivered 400 ticks with zero awake bodies throughout. At 500 props, 1.013 / 0.798 ms. At 1000, 1.300 / 1.472 ms and P99 1.630 / 2.969 ms. Keep the possible regression open. Candidate guard cost in the last 1000-prop sample was 43 µs and its state was normal.

## Follow-up controls

Alternating the combined candidate with and without process-local jemalloc gave 5.0592 and 5.3850 ms versus 5.2972 and 5.1520 ms under jemalloc. The ratio of means was 0.9995×. The allocator is not bundled or required. The earlier allocator screen did not predict this result.

The initial Wiremod, StarfallEx, Advanced Duplicator 2 and Precision Alignment Sandbox pair completed with 32 moving bots. The first DarkRP package smoke reported 12 premature bank account restore attempts per arm, despite normal shutdown and zero standard Lua errors. Both records are invalid for addon readiness. Defer joining until the unmodified addon reports ready and the local inventory schema exists.

Two Sandbox pairs (seeds 1559 and 3678) overlapped Windows Workshop acquisition or unpacking of the M9K asset. Retain them under excluded_host_activity and repeat with identical settings before using the results. Keep the third unaffected pair, seed 5797. No change to other scenes or the frozen addon.

## Retest with original Workshop assets and bank readiness

The opposite-order pair confirmed higher costs with 1,000 sleeping objects. Vanilla measured 1.596707 ms with 2.518676 ms P99. The experimental build measured 1.727888 ms with 2.878124 ms P99. Both reported zero awake bodies. This repeat does not isolate a cause. Retain the regression as a release blocker.

The second DarkRP pack test waited for ARCBank to finish loading and checked the SQLite inventory table before joining. Both 12-player processes reported ready and 109 equipment changes. The two earlier failures remain in the history. The pack used ARCBank bca2d33e0730, ARCLib 9501b80d1dce, darkrpmodification 7c318f14afc9 and SimpleInventorySystem bc6a79bb4922. No external database or real economy was involved.

The Sandbox pack used Wiremod f52aed7a863e, StarfallEx 09a194bb01b8, Advanced Duplicator 2 74bf04af8504 and Precision Alignment 200b2086ccb2. One 32-bot control showed 1.406331 / 1.858399 ms. In a separate pair with the original [M9K Assault Rifles](https://steamcommunity.com/sharedfiles/filedetails/?id=128089118), all 16 bots equipped the weapon on both servers. Vanilla and the candidate measured 1.791950 and 1.835477 ms. This is a load and equipment smoke, with no inference on weapon prediction or addon-wide compatibility. The compressed Workshop payload revision 402305231593262083 had SHA-256 3559c55dcb53e581a48de452b54646f6a53e94f8129a7e55ed0364ec0373bbce. All 1,035 entries passed CRC verification. Third-party assets stay out of the project and measurement archive.

## Three-pair screens and rejection log

All three main screens used fresh processes, 6 s warmup, 14 s planned measurement and the same assembled experimental package. See the [ratio and tail tables](RESEARCH_NOTES.md). The two Sandbox host-activity exclusions measured 4.782689 / 5.221304 ms and 5.577524 / 5.446409 ms. Both were rerun in their original order. Including the originals instead of the replacements would also miss the target. All three DarkRP pairs met the input checks.

Four Mixed pairs were rejected. Initially, 1559 yielded 62 moving bots on one arm and differences in respawns, jumps and completed commands. Seed 5797 lost four commands following one respawn in both arms, twice. Seed 13998 moved 62/64 bots on each arm. No immunity or other game rule was added. Eligible Mixed pairs came from seeds 3678, 1559 (new pair) and 21444. Both orders are represented. The analyzer retained the invalid pairs and the retry rule advanced the seeds only after input failures. This is screening data. No qualifying launch has been counted.

## Ordered collision snapshot

Two more diagnostic runs (oracle6 and oracle7) used seed 4837. All 64 bots moved on each. The new [collision oracle](bench/experiments/collision_oracle.lua) corrects the coordinate space and entity population of earlier reconstructions. The first process checked one centre per sample. The second added an entire batch of 16 live and snapshot comparisons per observation. Both reconstructed lists matched all 704 reference sequences in that second process. Mean capture cost alone was 1,575.5 µs versus 810.0 µs for the 16 original queries. No worker calls were needed to reject this approach. The detailed comparisons and negative controls are preserved in the collision_diagnostics section of the history.

## Windows client test

Six separate Win64 local LAN attempts used the research server, a retail Steam client copy with original menu, no client addons and a server-only observer. All six servers reported both experimental hooks active and exited normally. No server recorded a player join. Four attempts ended in connection retries, two clients exited earlier. Three lab client processes required termination after the normal close request timed out. No network configuration was changed. The cause remains undetermined. This does not establish a Turbo regression, a successful real connection, client parity or actual network throughput. The client result in the old release is not credited here.

## Preservation and verification

The local experimental Linux tarball SHA-256 is 98eeab986e7bf249df15b45c6b1dc0b3c44d27be3670a3a6b738cc5288fd644e. The private measurement bundle SHA-256 is cd8f67cbd853d68ee8838a5ecfe82d0c05acd957448a28fbc0a8261573bda21f. It contains 215 CSV files and 752 checksummed entries. A fresh extraction passed every checksum and the [pilot replay](bench/experiments/replay_pilot.py) reproduced all three ratios and intervals. The [launch ledger](BENCHMARK_HISTORY.json) retains all 215 Linux records including diagnostic, incomplete and rejected attempts, plus the six Windows connection summaries. The original per-process data, private console logs and diagnostic profiles remain in the isolated lab.

The checkout passed 57 benchmark tests, 13 management tests, four dashboard tests, LuaJIT guard, callback, query, cache, soak-fixture checks and the Linux scheduler observer checks. The Linux observer requires fcntl and cannot be tested in Windows Python. Offline replay matched 609 files across all ten historical report series. These checks do not qualify the experimental payload. No independent long-run confirmation, six-hour soak, 20-map cycle, final release packaging or publication followed.
