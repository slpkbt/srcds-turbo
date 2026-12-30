# Scope of the measured CPU budget

These are instrumented Vanilla captures on gm_construct. Sandbox used 128 moving bots, DarkRP 96 and Mixed 64. Each session warmed up for six seconds and recorded approximately 13 seconds. All bots moved. There were 18,848 user CPU samples in total. The workload includes the diagnostic hooks themselves.

| Whole game-thread CPU | Sandbox | DarkRP | Mixed |
|---|---:|---:|---:|
| Move to FinishMove | 23.14% | 17.59% | 14.87% |
| Last UpdateAnimation to Think | 16.29% | 14.72% | 20.52% |
| VPhysics inside that last interval | 8.10% | 7.49% | 10.65% |
| Unnamed server, engine or physics instruction | 69.67% | 57.75% | 74.08% |
| Visible Lua frame | 17.89% | 22.14% | 39.08% |
| Ideal speedup if all visible Lua stacks vanished | 1.218× | 1.284× | 1.642× |
| Ideal speedup at upper band of Lua or unknown stacks | 1.326× | 1.427× | 1.756× |

Rows overlap. Removing a CPU fraction f with zero overhead gives 1/(1−f). At least one third must disappear to reach 1.50×. The last row also counts every unknown frame once per sample and applies this formula to the upper endpoint of the 95% within-run bootstrap band. Kernel time stays unchanged. This is a sensitivity test. The bands exclude variation between launches and systematic sampling errors.

**Sandbox and DarkRP.** Even this optimistic Lua-only model falls short in both captures. Lua callbacks can drive later work in the engine. A change that prevents redundant downstream work could affect samples outside these stacks. These data cannot establish impossibility for every extension using public APIs.

**Mixed.** A visible Lua frame accompanies 39.08% of CPU. Reaching the target through this category alone would require removing 85.3% of it, equivalent to accelerating the category about 6.8×. The explicitly bracketed GLua exercise occupies 27.06% of total CPU, including 22.50 percentage points in server.so. Even deleting the whole exercise would give only 1.371× and would invalidate the workload. Both leading Lua-to-server groups occur inside the exercise in this run. They do not identify a particular query.

**Public API boundary.** The documented [Move](https://wiki.facepunch.com/gmod/GM:Move) and [FinishMove](https://wiki.facepunch.com/gmod/GM:FinishMove) callbacks allow changes to movement data and suppression of default behavior. Their presence does not expose the engine's implementation as an independently schedulable job. Suppressing default movement would require an equivalent implementation and validation of prediction, collisions and callback ordering. The [Think](https://wiki.facepunch.com/gmod/GM:Think) callback can occur less often than [Tick](https://wiki.facepunch.com/gmod/GM:Tick) under lag. Recheck marker order before reusing this schema.

The samples localize CPU to intervals and binaries. They do not isolate broadphase, narrowphase, networking, visibility, GC or a safely parallelizable fraction. Precise attribution inside unnamed native code would need additional symbols, instrumented builds or controlled workload experiments. A performance claim requires independent paired runs with the neutral probe, equivalent game behavior and a confidence interval on the speedup itself.

[Window tables](WINDOWS_CPU.md) · [Lua observations](PARTICIPATION.md) · [CSV](summary.csv) · [Per-block aggregate counts](windows.json)
