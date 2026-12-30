# Direct Source queries and movement experiments

**Correction after testing real movement.** The synthetic ray and hybrid-list tests compared two calls through the same SDK representation. That representation failed an independent check on real moving hulls. Do not use the 82,944 comparisons or the local timing ratios as proof of engine equivalence or achievable savings. See the [live sweep comparison](../simulation/README.md). The sphere-query addon uses a different interface.

**Research builds only.** These experiments target the Linux x86-64 dedicated server, build 27328237. They do not change the distributed addon or its version. The [research report](../../../RESEARCH_NOTES.md), [launch ledger](../../../BENCHMARK_HISTORY.json) and [lab notes](../../../EXPERIMENT_LOG.md) track the results, including rejected approaches.

## Reproduction

Use a new output directory on Linux x86-64, GCC 13, Python 3.11 or newer, and the [matching SDK headers](https://github.com/danielga/sourcesdk-minimal/tree/99cafecf352ef5e6af6b1dade2566a8680039152) from the GMod x86-64 SDK branch. Set `SDK` to the directory containing `public/eiface.h`. From the project root run the following commands.

```sh
lab=bench/experiments/direct
bash "$lab/build.sh" "$SDK" "$OUT"
python3 -B "$lab/assemble.py" "$OUT/dispatch" --dispatch
python3 -B -m unittest discover -s "$lab" -p 'test_*.py'
python3 -B "$lab/dispatch/test.py" "$GMOD_LUA_ROOT"
python3 -B "$lab/dispatch/test_animation.py"
python3 -B "$lab/replay.py" "$EXTRACTED_TRACES"
```

The offline Lua tests require Lupa with LuaJIT 2.1. Export `GMOD_LUA_ROOT` pointing to a local garrysmod directory with the exact game and DarkRP sources. No game files are distributed here. Set `SANITIZE=1` for additional standalone ASan and UBSan controls in a fresh build directory. Virtual-pointer checks are excluded because standalone SDK objects do not supply ConVar type information. The timing modules use optimized builds without sanitizers. The standalone tests check geometry, trace comparison, fallback behavior, worker batches, return values and lifecycle. They cannot certify the ABI of any other engine build.

Replay expects the private traces archive unpacked at `EXTRACTED_TRACES`. It verifies the manifest, re-reads the individual CPU samples, checks launch and pair eligibility with the project's paired analyzer, and checks which components actually activated. The two series are independent screens. An extremely short confidence interval estimate from two or three pairs has no release significance.

## What was measured

The combined library at `$OUT/gmsv_srcds_turbo_linux64.dll` links the existing runtime and the new spatial code. The two candidate addon trees are `$OUT/srcds_turbo` and `$OUT/dispatch`. Each is a complete alternative. The dispatch experiment adds server-only, revision-guarded animation and hook changes. Its DarkRP path preserves the chat wrapper and specializes only the verified inner dispatcher. Both candidates keep the existing module handshake and balanced profile.

For a fresh comparison use separate disposable, otherwise identical servers. Place the selected addon tree under `garrysmod/addons/srcds_turbo` and the combined library under `garrysmod/lua/bin` on the candidate only. Use the [fixed-step runner](../../paired_run.py) with the same neutral probe in every process. Use one SRCDS process at a time. Use the same map, gamemode sources, assets, slot limit, CPU mask, seed and command schedule across a pair. The [performance gate](../../../PERFORMANCE_TARGETS.md) defines how the qualifying series would differ from these short pilots.

The other shared libraries in the build directory are **individual probes**. Load only one per separate diagnostic server as `garrysmod/lua/bin/gmsv_sstcpp_linux64.dll`. The corresponding Lua drivers expect scenario-local bot and step variables. None of those probes belongs in the timed addon.

| Component | Measurement and safeguards |
|---|---|
| interfaces, observe | Look up public factories in loaded libraries. Compare engine order and bounds to GLua. Drop unexpected layouts. |
| spatial, native_check | Traverse IServerTools in engine order and use ServerGameEnts001 to reach each edict. Compare ordered entities across mutations, removal and shutdown. |
| wrapper | Read geometry for every call and reuse Lua identities until invalidation. Unsupported arguments, missing results and changed dependencies use the original function. |
| batch | Evaluate explicit groups against a numeric snapshot. The main thread captures geometry and materializes Lua results. Workers receive no engine objects. |
| lookahead | Issue cache hints for public object addresses without keeping them across calls. |
| trace, trace/hybrid | Compare direct hull traces with shared candidate lists. Alternate which runs first. Retry positive or ambiguous results. Preserve the direct answer as the reference. |
| movement_cpu | Sample after the gamemode Move function returns and at a FinishMove handler. Pass a readiness callback tied to the measured phase. Match each sample to its player. |
| dispatch | Check reference revisions and ownership before replacement and before undo. Preserve callback iteration, variable arguments and returns. |

## Scope of the collision test

For each sampled player, the diagnostic uses current position, velocity, collision bounds, a tick interval and a filter excluding that player. The six sweeps cover predicted horizontal travel, ground checks and a possible step. It is a shadow workload. These rays are **not the engine's recorded sequence of solver calls**. The timings exclude gathering Lua inputs and applying game state. A perfect match on these samples does not validate other filters, a new map, teleports, arbitrary dynamic bodies or interaction order.

[The SDK movement interface](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/game/shared/igamemovement.h) consumes a player and move data. [The trace interface](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/public/engine/IEngineTrace.h) exposes explicit list-based calls. No tested public interface feeds a list or precomputed collision back into the ordinary movement call. The [public command-processing example](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/game/server/player_command.cpp) illustrates why touch and state updates must stay ordered. It is not the source of the tested executable. Returning true from [GM:Move](https://wiki.facepunch.com/gmod/GM:Move) would require substituting the actual simulation. Simply doing so to avoid its CPU cost invalidates a comparison.

Before substitution, require an exact source of ordered queries and state generations, authoritative reintegration, and an oracle for trajectories, prediction, contact effects and addon callbacks. Endpoint and query-count agreement alone cannot establish that contract.
