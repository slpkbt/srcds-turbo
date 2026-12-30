# Lua participation in three instrumented profiles

One instrumented Vanilla process per scene. Tick counts and activity are listed below. Linux software CPU-clock sampling of the game thread, user mode only. The elapsed CPU values belong to these diagnostic captures. Use the neutral probe for comparisons.

| Scene | Samples | CPU per tick, ms | Lua library leaf | Lua anywhere | Lua → server edge | Named Lua API anywhere | Unmapped leaf | Depth cap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| sandbox | 6737 | 5.7064 | 15.36% | 17.89% | 2.94% | 2.04% | 4.40% | 13.9% |
| darkrp | 6436 | 5.4703 | 18.63% | 22.14% | 4.31% | 2.72% | 6.03% | 19.6% |
| mixed | 5675 | 4.8341 | 14.15% | 39.08% | 25.12% | 2.35% | 2.54% | 35.2% |

All percentages except depth cap are estimated **whole-thread** shares. Depth cap counts sample records. The user fraction of thread time comes from getrusage. Every estimate includes unmapped leaves in its denominator. Columns overlap. The Lua library includes the VM and other code. An edge is a pair of adjacent frames in an observed caller chain. A Lua → server edge means a server frame appears immediately below a lua_shared frame. A named Lua API requires an explicit sized ELF symbol. These are counts of interrupted samples, never invocation counts.

## Disjoint observations

| Scene | In lua_shared | In server below Lua | Elsewhere below Lua | Unknown frame, no Lua | Other user frames | System time |
|---|---:|---:|---:|---:|---:|---:|
| sandbox | 15.357% | 2.058% | 0.475% | 5.009% | 74.064% | 3.038% |
| darkrp | 18.628% | 3.029% | 0.481% | 6.510% | 65.088% | 6.264% |
| mixed | 14.150% | 24.161% | 0.773% | 3.039% | 55.328% | 2.549% |

## Conditional Amdahl limits

Each calculation uses the observed fraction f of the whole game-thread CPU. Removing it entirely gives 1/(1−f). To reach 1.50×, at least one third of baseline CPU has to disappear. The final hypothetical includes every observed Lua-related stack plus every chain containing an unknown frame, counted once. Neither model says these samples could actually be eliminated. A Lua call that reaches simulation can perform mandatory work.

| Scene | Remove Lua library leaves | Remove all observed Lua stacks | Required removal of that category | Remove Lua or unknown stacks |
|---|---:|---:|---:|---:|
| sandbox | 1.181× | 1.218× | 186.3% | 1.297× |
| darkrp | 1.229× | 1.284× | 150.6% | 1.401× |
| mixed | 1.165× | 1.642× | 85.3% | 1.728× |

The callchain depth is finite. Frames beyond it, JIT traces, imperfect frame-pointer walks, inlined code, kernel work and Lua-driven state changes outside a call can alter attribution. The conditional limits therefore cannot establish a hard upper bound on all possible optimizations. Compare dedicated DWARF and phase-tag profiles with the same workload before assigning meaning to any unnamed group.

## Symbols and repeated groups

Every entry below counts samples that contain at least one corresponding named API. The same sample may appear in several rows.

| Public API | Sandbox | DarkRP | Mixed |
|---|---:|---:|---:|
| lua_rawgeti | 77 | 83 | 48 |
| lua_rawseti | 8 | 20 | 11 |
| lua_type | 16 | 21 | 7 |
| lua_pcall | 6 | 3 | 4 |
| lua_settable | 1 | 0 | 6 |
| lua_pushnumber | 6 | 5 | 24 |
| lua_newuserdata | 1 | 4 | 1 |

For the first Lua → server edge per sample, the two most frequent Mixed pairs are shown as anonymous unwind ranges below. A range may cover several semantic operations. The address alone cannot identify a query or game operation.

| ELF unwind range pair | Sandbox | DarkRP | Mixed |
|---|---:|---:|---:|
| `lua_shared.so!unwind-group-1527 -> server.so!unwind-group-19494` | 0 | 0 | 900 |
| `lua_shared.so!unwind-group-1527 -> server.so!unwind-group-19492` | 0 | 9 | 376 |

A future controlled diagnostic could mark each query class inside the already bracketed GLua exercise. Correlate these windows with the observed edge counts and verify that mark cost did not materially distort the untagged control. Do not assign the full cost of a stack that traverses a Lua binding to Lua dispatch.

## Capture checks

| Scene | Seconds | Ticks | Active | Moved | Depth | Period coverage | Activity |
|---|---:|---:|---:|---:|---:|---:|---|
| sandbox | 13.01 | 870 | 128 | 128 | 64 | 0.981 | Movement check passed |
| darkrp | 13.01 | 869 | 96 | 96 | 64 | 1.013 | Movement check passed |
| mixed | 13.01 | 869 | 64 | 64 | 64 | 0.972 | Movement check passed |

## Last phase marker before interruption

The captured phase lasts until the next marker. Except where explicitly bracketed these intervals include engine work and later callbacks. Percentages are estimated shares of total game-thread CPU. The Lua and Lua-to-server columns overlap. Marker counts are observed callbacks or explicit boundaries, not sample counts.

| Scene | Marker | Phase begins at | Markers | Samples | Total | With Lua | Lua → server |
|---|---:|---|---:|---:|---:|---:|---:|
| sandbox | 0 | After Lua exercise | 870 | 93 | 1.34% | 0.10% | 0.03% |
| sandbox | 1 | StartCommand | 111360 | 776 | 11.17% | 3.77% | 0.99% |
| sandbox | 2 | SetupMove | 111360 | 319 | 4.59% | 3.47% | 0.58% |
| sandbox | 3 | Move | 111360 | 1608 | 23.14% | 2.10% | 0.13% |
| sandbox | 4 | FinishMove | 111360 | 936 | 13.47% | 1.45% | 0.23% |
| sandbox | 5 | PlayerPostThink | 111360 | 491 | 7.07% | 0.92% | 0.03% |
| sandbox | 6 | CalcMainActivity | 111360 | 660 | 9.50% | 3.11% | 0.65% |
| sandbox | 7 | UpdateAnimation | 111360 | 1766 | 25.42% | 2.65% | 0.30% |
| sandbox | 8 | Think | 870 | 67 | 0.96% | 0.12% | 0.00% |
| sandbox | 9 | Tick | 870 | 19 | 0.27% | 0.19% | 0.00% |
| sandbox | 10 | Physics exercise | 870 | 2 | 0.03% | 0.01% | 0.00% |
| sandbox | 11 | GLua exercise | 870 | 0 | 0.00% | 0.00% | 0.00% |
| darkrp | 0 | After Lua exercise | 869 | 95 | 1.38% | 0.13% | 0.00% |
| darkrp | 1 | StartCommand | 83424 | 673 | 9.80% | 4.68% | 2.05% |
| darkrp | 2 | SetupMove | 83424 | 364 | 5.30% | 3.19% | 0.41% |
| darkrp | 3 | Move | 83424 | 1208 | 17.59% | 1.92% | 0.13% |
| darkrp | 4 | FinishMove | 83424 | 579 | 8.43% | 1.14% | 0.12% |
| darkrp | 5 | PlayerPostThink | 83424 | 1116 | 16.25% | 3.95% | 0.01% |
| darkrp | 6 | CalcMainActivity | 83424 | 719 | 10.47% | 4.60% | 1.15% |
| darkrp | 7 | UpdateAnimation | 83424 | 1537 | 22.39% | 2.11% | 0.28% |
| darkrp | 8 | Think | 869 | 122 | 1.78% | 0.19% | 0.13% |
| darkrp | 9 | Tick | 869 | 19 | 0.28% | 0.23% | 0.03% |
| darkrp | 10 | Physics exercise | 869 | 3 | 0.04% | 0.00% | 0.00% |
| darkrp | 11 | GLua exercise | 869 | 1 | 0.01% | 0.00% | 0.00% |
| mixed | 0 | After Lua exercise | 869 | 61 | 1.05% | 0.19% | 0.03% |
| mixed | 1 | StartCommand | 55616 | 384 | 6.59% | 2.20% | 0.74% |
| mixed | 2 | SetupMove | 55616 | 180 | 3.09% | 2.15% | 0.36% |
| mixed | 3 | Move | 55616 | 866 | 14.87% | 1.13% | 0.10% |
| mixed | 4 | FinishMove | 55616 | 386 | 6.63% | 0.94% | 0.09% |
| mixed | 5 | PlayerPostThink | 55616 | 303 | 5.20% | 0.64% | 0.02% |
| mixed | 6 | CalcMainActivity | 55616 | 326 | 5.60% | 1.92% | 0.29% |
| mixed | 7 | UpdateAnimation | 55616 | 1495 | 25.67% | 2.01% | 0.29% |
| mixed | 8 | Think | 869 | 37 | 0.64% | 0.07% | 0.02% |
| mixed | 9 | Tick | 869 | 20 | 0.34% | 0.27% | 0.00% |
| mixed | 10 | Physics exercise | 869 | 41 | 0.70% | 0.60% | 0.46% |
| mixed | 11 | GLua exercise | 869 | 1576 | 27.06% | 26.96% | 22.72% |

Top two mixed Lua-to-server edges grouped by the last phase marker. The GLua exercise is immediately bounded by markers 11 and 0. Association with the exercise does not establish which individual API was called.

| Observed Mixed edge | Inside exercise | Total |
|---|---:|---:|
| `lua_shared.so!unwind-group-1527 -> server.so!unwind-group-19494` | 900 | 900 |
| `lua_shared.so!unwind-group-1527 -> server.so!unwind-group-19492` | 376 | 376 |
