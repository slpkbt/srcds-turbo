# Game-thread CPU between observed callbacks

One instrumented run per workload. **Shares of total game-thread CPU**, including system time in the denominator. These are observational profiles. Bootstrap intervals describe within-run sample dispersion only. They cannot establish a difference between variants or substitute for repeated trials.

| Interrupted module | Sandbox | DarkRP | Mixed |
|---|---:|---:|---:|
| server.so | 2.503 ms · 43.87% [42.62, 45.20] | 1.995 ms · 36.47% [35.52, 37.54] | 2.417 ms · 50.00% [49.31, 50.70] |
| engine.so | 0.938 ms · 16.44% [15.53, 17.37] | 0.699 ms · 12.77% [12.08, 13.44] | 0.544 ms · 11.25% [10.46, 12.07] |
| vphysics.so | 0.537 ms · 9.41% [8.95, 9.88] | 0.466 ms · 8.52% [7.94, 9.11] | 0.621 ms · 12.84% [12.09, 13.60] |
| lua_shared.so | 0.876 ms · 15.36% [13.77, 17.09] | 1.019 ms · 18.63% [17.00, 20.47] | 0.684 ms · 14.15% [13.26, 15.04] |
| unmapped | 0.251 ms · 4.40% [4.04, 4.79] | 0.330 ms · 6.03% [5.50, 6.55] | 0.123 ms · 2.54% [2.27, 2.79] |
| other | 0.427 ms · 7.48% [6.87, 8.16] | 0.619 ms · 11.32% [10.58, 12.13] | 0.322 ms · 6.66% [5.94, 7.46] |
| System CPU | 0.173 ms · 3.04% | 0.343 ms · 6.26% | 0.123 ms · 2.55% |

## Overlapping subsets

A row can overlap other rows. Named allocation, locking and sleep sites show CPU spent at resolvable instructions. They cannot measure allocation frequency, retained bytes, off-CPU blocking or all wrappers.

| Observed subset | Sandbox | DarkRP | Mixed |
|---|---:|---:|---:|
| Lua frame visible | 1.021 ms · 17.89% [16.29, 19.62] | 1.211 ms · 22.14% [20.60, 23.85] | 1.889 ms · 39.08% [38.26, 39.91] |
| Lua before unknown | 1.021 ms · 17.89% [16.29, 19.62] | 1.211 ms · 22.14% [20.60, 23.85] | 1.889 ms · 39.08% [38.26, 39.91] |
| Lua or unknown frame | 1.307 ms · 22.90% [21.30, 24.60] | 1.567 ms · 28.65% [27.41, 29.93] | 2.036 ms · 42.12% [41.18, 43.06] |
| Neither Lua nor unknown frame | 4.226 ms · 74.06% [72.36, 75.66] | 3.560 ms · 65.09% [63.81, 66.33] | 2.675 ms · 55.33% [54.39, 56.26] |
| Reached executable, no visible Lua | 4.217 ms · 73.91% [72.19, 75.50] | 3.550 ms · 64.90% [63.62, 66.15] | 2.669 ms · 55.21% [54.29, 56.12] |
| Move to PostThink, no visible Lua or unknown | 1.831 ms · 32.08% [30.58, 33.59] | 1.217 ms · 22.25% [21.35, 23.18] | 0.913 ms · 18.89% [18.24, 19.63] |
| Post-player, no visible Lua or unknown | 0.910 ms · 15.95% [15.43, 16.41] | 0.786 ms · 14.37% [13.99, 14.80] | 0.974 ms · 20.14% [19.54, 20.79] |
| Engine in Move to FinishMove | 0.738 ms · 12.94% [11.96, 13.96] | 0.500 ms · 9.15% [8.61, 9.70] | 0.374 ms · 7.73% [7.07, 8.37] |
| VPhysics after final UpdateAnimation | 0.462 ms · 8.10% [7.78, 8.41] | 0.410 ms · 7.49% [7.06, 7.97] | 0.515 ms · 10.65% [10.10, 11.19] |
| Lua in explicit exercise | 0 observed | 0 observed | 1.303 ms · 26.96% [26.53, 27.36] |
| Server in explicit exercise | 0 observed | 0 observed | 1.087 ms · 22.50% [21.95, 23.09] |
| Named Lua C API | 0.117 ms · 2.04% [1.69, 2.45] | 0.149 ms · 2.72% [2.35, 3.12] | 0.114 ms · 2.35% [1.98, 2.73] |
| Named libc allocation | 0.022 ms · 0.39% [0.27, 0.49] | 0.019 ms · 0.35% [0.20, 0.51] * | 0.012 ms · 0.26% [0.15, 0.40] * |
| Named lock code CPU | 0.008 ms · 0.14% [0.07, 0.21] * | 0.005 ms · 0.09% [0.03, 0.14] * | 0.006 ms · 0.12% [0.03, 0.23] * |
| Named sleep wrapper CPU | 0.018 ms · 0.32% [0.22, 0.42] * | 0.017 ms · 0.31% [0.19, 0.46] * | 0.027 ms · 0.55% [0.35, 0.74] |
| All three game modules | 3.978 ms · 69.72% [68.02, 71.31] | 3.160 ms · 57.76% [56.79, 58.71] | 3.582 ms · 74.10% [72.97, 75.23] |
| Named game code | 0.002 ms · 0.04% [0.00, 0.09] * | 0.001 ms · 0.01% [0.00, 0.05] * | 0.001 ms · 0.02% [0.00, 0.05] * |
| Unnamed game code | 3.976 ms · 69.67% [67.98, 71.26] | 3.159 ms · 57.75% [56.79, 58.68] | 3.581 ms · 74.08% [72.95, 75.21] |
| Game modules, no visible Lua or unknown | 3.839 ms · 67.27% [65.53, 68.91] | 2.977 ms · 54.43% [53.37, 55.49] | 2.386 ms · 49.35% [48.12, 50.47] |
| Depth cap with mapped frames | 0 observed | 0 observed | 0 observed |
| Depth cap with unknown | 0.768 ms · 13.46% [12.53, 14.34] | 1.005 ms · 18.37% [17.76, 19.02] | 1.658 ms · 34.29% [33.65, 34.96] |
| sampler ELF leaf | 0.007 ms · 0.12% [0.04, 0.22] * | 0.004 ms · 0.07% [0.03, 0.12] * | 0.005 ms · 0.10% [0.03, 0.19] * |

## Callback intervals by workload

Each sample is assigned to its surrounding pair of consecutive phase markers. A row measures the entire interval. It includes other callbacks, C++ work and measurement code. The final player's UpdateAnimation to Think window is kept separate from transitions between players. A wall-clock interval can include intentional sleep. Only the CPU samples are apportioned in the table. Module columns are absolute percentages of total thread CPU.

### Sandbox

128 bots, 128 moving, 870 tick intervals and 6737 user samples. 5.7064 ms mean thread CPU per tick. 30903 voluntary and 9 involuntary context switches.

| Interval | Occurrences | Estimated CPU per tick and share | Server | Engine | VPhysics | Lua library | Unmapped | Other |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| StartCommand to SetupMove | 111,360 | 0.637 ms · 11.17% [10.39, 11.98] | 5.79 | 1.02 | 0.04 | 2.88 | 0.39 | 1.05 |
| SetupMove to Move | 111,360 | 0.262 ms · 4.59% [4.19, 4.99] | 0.94 | 0.00 | 0.00 | 2.85 | 0.68 | 0.13 |
| Move to FinishMove | 111,360 | 1.321 ms · 23.14% [21.85, 24.43] | 6.35 | 12.94 | 0.12 | 1.96 | 0.26 | 1.53 |
| FinishMove to PlayerPostThink | 111,360 | 0.769 ms · 13.47% [12.85, 14.17] | 10.10 | 1.07 | 0.00 | 1.24 | 0.58 | 0.49 |
| PlayerPostThink to CalcMainActivity | 111,360 | 0.403 ms · 7.07% [6.42, 7.79] | 5.30 | 0.01 | 0.29 | 0.88 | 0.04 | 0.55 |
| CalcMainActivity to UpdateAnimation | 111,360 | 0.542 ms · 9.50% [8.72, 10.19] | 4.84 | 0.01 | 0.00 | 2.72 | 1.27 | 0.66 |
| UpdateAnimation to next player | 110,490 | 0.521 ms · 9.12% [8.28, 9.94] | 4.50 | 0.01 | 0.85 | 2.17 | 0.99 | 0.59 |
| Last UpdateAnimation to Think | 870 | 0.930 ms · 16.29% [15.77, 16.76] | 4.48 | 1.31 | 8.10 | 0.29 | 0.04 | 2.07 |
| Think to Tick | 870 | 0.055 ms · 0.96% [0.79, 1.12] | 0.71 | 0.00 | 0.00 | 0.12 | 0.03 | 0.12 |
| Tick to exercise | 869 | 0.016 ms · 0.27% [0.19, 0.37] * | 0.00 | 0.00 | 0.00 | 0.17 | 0.09 | 0.01 |
| Explicit physics exercise | 870 | 0.002 ms · 0.03% [0.00, 0.07] * | 0.00 | 0.00 | 0.00 | 0.01 | 0.01 | 0.00 |
| Explicit GLua exercise | 870 | 0 observed | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| After exercise to first player | 870 | 0.076 ms · 1.34% [1.10, 1.59] | 0.88 | 0.06 | 0.01 | 0.07 | 0.03 | 0.29 |

### Darkrp

96 bots, 96 moving, 869 tick intervals and 6436 user samples. 5.4703 ms mean thread CPU per tick. 31657 voluntary and 8 involuntary context switches.

| Interval | Occurrences | Estimated CPU per tick and share | Server | Engine | VPhysics | Lua library | Unmapped | Other |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| StartCommand to SetupMove | 83,424 | 0.536 ms · 9.80% [8.97, 10.69] | 4.66 | 0.60 | 0.03 | 2.83 | 1.09 | 0.60 |
| SetupMove to Move | 83,424 | 0.290 ms · 5.30% [4.78, 5.90] | 0.71 | 0.00 | 0.00 | 2.83 | 1.69 | 0.07 |
| Move to FinishMove | 83,424 | 0.962 ms · 17.59% [16.81, 18.38] | 5.08 | 9.15 | 0.06 | 1.81 | 0.41 | 1.09 |
| FinishMove to PlayerPostThink | 83,424 | 0.461 ms · 8.43% [7.90, 9.00] | 6.07 | 0.71 | 0.00 | 0.98 | 0.25 | 0.42 |
| PlayerPostThink to CalcMainActivity | 83,424 | 0.889 ms · 16.25% [15.58, 16.91] | 6.79 | 0.74 | 0.29 | 3.90 | 0.09 | 4.44 |
| CalcMainActivity to UpdateAnimation | 83,424 | 0.573 ms · 10.47% [9.73, 11.21] | 4.19 | 0.06 | 0.00 | 4.01 | 1.47 | 0.74 |
| UpdateAnimation to next player | 82,555 | 0.419 ms · 7.66% [7.06, 8.34] | 3.71 | 0.01 | 0.66 | 1.62 | 0.82 | 0.84 |
| Last UpdateAnimation to Think | 869 | 0.805 ms · 14.72% [14.32, 15.16] | 3.54 | 1.46 | 7.49 | 0.28 | 0.01 | 1.95 |
| Think to Tick | 869 | 0.097 ms · 1.78% [1.50, 2.05] | 0.74 | 0.00 | 0.00 | 0.06 | 0.00 | 0.98 |
| Tick to exercise | 868 | 0.015 ms · 0.28% [0.18, 0.39] * | 0.03 | 0.00 | 0.00 | 0.20 | 0.04 | 0.00 |
| Explicit physics exercise | 869 | 0.002 ms · 0.04% [0.00, 0.09] * | 0.00 | 0.00 | 0.00 | 0.00 | 0.04 | 0.00 |
| Explicit GLua exercise | 869 | 0.001 ms · 0.01% [0.00, 0.05] * | 0.00 | 0.00 | 0.00 | 0.00 | 0.01 | 0.00 |
| After exercise to first player | 869 | 0.076 ms · 1.38% [1.16, 1.64] | 0.93 | 0.04 | 0.00 | 0.13 | 0.10 | 0.17 |

### Mixed

64 bots, 64 moving, 869 tick intervals and 5675 user samples. 4.8341 ms mean thread CPU per tick. 33894 voluntary and 4 involuntary context switches.

| Interval | Occurrences | Estimated CPU per tick and share | Server | Engine | VPhysics | Lua library | Unmapped | Other |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| StartCommand to SetupMove | 55,616 | 0.319 ms · 6.59% [6.14, 7.05] | 3.69 | 0.70 | 0.03 | 1.55 | 0.22 | 0.39 |
| SetupMove to Move | 55,616 | 0.149 ms · 3.09% [2.69, 3.50] | 0.76 | 0.00 | 0.00 | 1.77 | 0.52 | 0.05 |
| Move to FinishMove | 55,616 | 0.719 ms · 14.87% [14.16, 15.66] | 3.47 | 7.73 | 1.20 | 0.98 | 0.19 | 1.31 |
| FinishMove to PlayerPostThink | 55,616 | 0.320 ms · 6.63% [5.96, 7.39] | 4.72 | 0.57 | 0.02 | 0.88 | 0.26 | 0.19 |
| PlayerPostThink to CalcMainActivity | 55,616 | 0.252 ms · 5.20% [4.70, 5.72] | 3.73 | 0.09 | 0.34 | 0.58 | 0.00 | 0.46 |
| CalcMainActivity to UpdateAnimation | 55,616 | 0.271 ms · 5.60% [5.05, 6.07] | 2.80 | 0.02 | 0.00 | 1.73 | 0.64 | 0.41 |
| UpdateAnimation to next player | 54,747 | 0.249 ms · 5.15% [4.74, 5.56] | 2.27 | 0.00 | 0.48 | 1.49 | 0.43 | 0.48 |
| Last UpdateAnimation to Think | 869 | 0.992 ms · 20.52% [19.87, 21.18] | 4.64 | 2.03 | 10.65 | 0.26 | 0.09 | 2.87 |
| Think to Tick | 869 | 0.031 ms · 0.64% [0.43, 0.84] | 0.45 | 0.02 | 0.00 | 0.03 | 0.02 | 0.12 |
| Tick to exercise | 868 | 0.017 ms · 0.34% [0.23, 0.46] * | 0.02 | 0.00 | 0.00 | 0.26 | 0.03 | 0.03 |
| Explicit physics exercise | 869 | 0.034 ms · 0.70% [0.51, 0.91] | 0.38 | 0.00 | 0.12 | 0.12 | 0.09 | 0.00 |
| Explicit GLua exercise | 869 | 1.308 ms · 27.06% [26.64, 27.47] | 22.50 | 0.09 | 0.00 | 4.34 | 0.03 | 0.10 |
| After exercise to first player | 869 | 0.051 ms · 1.05% [0.85, 1.26] | 0.60 | 0.02 | 0.00 | 0.15 | 0.03 | 0.24 |

## Limits

The CPU estimate multiplies each leaf or group fraction by the user fraction from getrusage and the mean thread time from the matching CSV. Kernel time remains unassigned. The 95% percentile bands use 4,000 bootstrap draws with seed 2718 over whole approximately one-second blocks. Blocks are resampled within each run, preserving all samples in each block. Bands condition on the measured user fraction. Rare subsets with fewer than 25 samples are marked with an asterisk. A zero count does not establish zero cost.

Visible Lua frames can include essential simulation called from Lua. Unmapped frames can contain JIT code or ambiguous stack data. The assigned sample fraction is conditional on the observed callchain. A capped or invalid chain can hide a caller. Even an intact frame-pointer chain can omit optimized or inlined work.

The installed engine, server and physics libraries expose only a small subset of named instruction ranges. The phase boundaries do not identify broadphase, narrowphase, visibility, snapshots, allocator stalls, garbage collection or hook dispatch separately. Specific attribution requires a controlled change to the workload or instrumented engine symbols and tracepoints. A job queue alone cannot move calls that require live mutable player state and ordered Lua callbacks off-thread.

This capture changes the workload by adding markers. Use a separate neutral-probe run for performance claims.
