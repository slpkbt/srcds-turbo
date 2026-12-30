# Command simulation laboratory

**BLOCKED.** Linux x86-64 dedicated server build 27328237, game 261211. The [report](../../../RESEARCH_NOTES.md) separates whole-tick results from diagnostic timings. None of the observers, movement solvers or fixture experiments ships with the addon.

## Build and checks

Use GCC 13, Python 3.12 and a fresh output path. Set SDK to [sourcesdk-minimal](https://github.com/danielga/sourcesdk-minimal/tree/99cafecf352ef5e6af6b1dade2566a8680039152) and COMMON to the directory containing the includes from [garrysmod_common](https://github.com/danielga/garrysmod_common/tree/7099a82d31aa337138a808ba63c1ac446454f27f). Set SH_SOURCE to the optional [SourceHook](https://github.com/alliedmodders/metamod-source/tree/a78d0292e9682f2821ae6fea95760f83260f0e9b/core/sourcehook) source directory for boundary observations. The paths used by the compiler in SourceHook assertions affect the observer binaries. No third-party sources are bundled.

```sh
SH_SOURCE="$SH_SOURCE" SANITIZE=1 bash build.sh "$SDK" "$COMMON" "$OUT"
"$OUT/compare_motion" "$TRACES"/motion/sst_motion_0{1,2,3,4,5,6}.txt
python3 -B replay.py "$TRACES"
```

The last command verifies an extracted private bundle, every recorded SHA-256, activation of the tested addon, paired estimates and the main diagnostics. [Physics replay](physics/README.md) and [animation controls](post/README.md) use separate harnesses. Offline sanitizers cover the numeric drivers. They do not instrument the running game.

## Independent candidate

`bash candidate.sh "$NEW_OUT"` builds a standalone payload. The candidate links the existing native runtime and the guarded animation variant from post/special. Its four Lua files include the guarded activity and movement callbacks from the earlier branch. It requires no SDK, SourceHook or diagnostic module. It checks method ownership and source revisions, and restores only methods it still owns. It does not replace native CBasePlayer::PostThink.

For the Linux paired screen the two roots differ by the addon, its module and generated configuration. Each startup must report Activity, Movement and Post active. Test both AB and BA in new processes, with common seeds, command counts, map, tick interval, inputs and neutral thread clock. The measured payload hash is b0af883621b55a0af6309864d947ea744b2cdd50eb115a480496a23f0b67c22c. See [performance criteria](../../../PERFORMANCE_TARGETS.md) for the independent release gate.

## Observation and numerical experiments

Use a separate disposable server for each diagnostic and load one matching module at a time as gmsv_sstcpp_linux64.dll. The scripts in the private traces include the exact Lua preparation and start snippets for each run. Never load observers in a paired performance arm. The command and typed probes are retained as rejected compatibility checks. Neither representation passed the field comparison on this server.

| Module or script | Purpose |
|---|---|
| discovery.lua and capture.lua | Record dispatch order and public GM:Move inputs through FinishMove without changing the native result. Captures use nine significant digits for floats. |
| typed and command | Compare 27 SDK fields against public getters from the Lua userdata and from the live ProcessMovement argument respectively. No writes. |
| zones | Main-thread CPU windows for ProcessMovement and the active VPhysics environment's Simulate. Non-overlapping windows are reported relative to the same instrumented tick interval. |
| rays | Observe actual engine TraceRay calls between movement entry and exit. Record equal geometry and masks within the same command. |
| ground and retry | Reuse the original engine ray and a list containing only the actor in addition to world geometry. Compare with the original answer. Retry every positive result in a second diagnostic. |
| shadow | Solve an alternate dry-walk command, observe the real result, compare 22 scalar outputs and preserve the engine result. |

The [SourceHook standalone](https://wiki.alliedmods.net/SourceHook_Standalone) observers always return MRES_IGNORED. No simulation call is skipped. A second call for a timing control or a predicted result adds work in these launches.

## Movement variants

The solver integrates acceleration, friction, gravity, jump, step selection, clipped motion, ground and quadrant sweeps. It compares position, velocity, final wish and jump velocities, step height, grounded flag and entity, buttons, old buttons, movement inputs and both speed limits. Its shadow contract is one step from the current authoritative state. No prediction carries the proposed output into the next command. Exact equality of these fields alone cannot certify event order, touch handling, surface state or client prediction.

- Modes 1–4 are rejected diagnostics of SDK-created rays. In mode 4 [util.TraceHull](https://wiki.facepunch.com/gmod/util.TraceHull) supplies the reference answer. Mode 5 uses only that reference.
- Mode 6 checks [SweepCollideable](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/public/engine/IEngineTrace.h) on the actual upright player hull. Mode 7 supplies a temporary SOLID_BBOX implementing ICollideable. The engine constructs its own ray for arbitrary sub-hulls. The comparison checks end position, fraction, solid flags, entity and valid contact normal. It covers the queries generated by this solver, not every possible game filter.
- Mode 8 uses only the native box path. Mode 9 emits field differences. Modes 10–12 test when to recheck ground after external displacement. Modes 13 and 14 test different rounding of the remaining time after impact. Mode 15 uses the multiply variant and initializes the last observed position during warm-up. Mode 16 applies the same residual-time calculation to walking. Mode 17 tests surface friction evaluated before half gravity on external movement. Mode 18 also retries an initially solid path with entity friction. Mode 19 probes the ground quadrants when reclassifying. Mode 20 also tests restoring friction after an observed blocked step. Mode 21 checks the endpoint of the first airborne sweep for occupancy. Mode 22 combines that check with a friction retry limited to repeated blockage. Mode 23 tests air friction throughout the rising part of a jump, including partially obstructed paths. Its extra ground queries are reported separately as rechecked. No API is called on a worker thread.
- The solver excludes vehicles, underwater movement, constraints and non-walk movement. Airborne friction is inferred. Ground reclassification, collision groups, trigger effects, changes of owner, teleports and recovery from solid are not fully modeled. The solver never sets MoveData or suppresses the original command.
