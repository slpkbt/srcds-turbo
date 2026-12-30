# Server animation and command-window lab

This is a set of optional Linux x86-64 server experiments for SRCDS Turbo. Keep them in a disposable server. Each native module uses the running Lua VM's public C API, with shared declarations in `native/lua_api.hpp` and additional symbols loaded by `post.cpp`. Do not combine variants or use clock diagnostics in release comparisons.

## Variants

| Directory | Implementation | Available modes |
|---|---|---|
| Top level | Guarded Lua entry, C++ animation body and C++ gesture body | both, update, gesture, rate |
| bound | Direct native closures at the two gamemode entries. Each captures the prior owner, original method and liveness token. | both, update, gesture |
| special | Bound closures plus verified Player and Entity method lookup, clip limits and the equal-weight branch of math.Approach | both, update, gesture |

Each variant contains the full implementation in `post.cpp`, its build script, Lua driver and offline tests. Use the module and driver from the same directory. Run the following commands from the selected variant's directory. Set `REPO` to the checkout, `GAME` to the installed garrysmod directory, and `OUT` to a new directory outside the checkout. The verified environment used GCC 13 and Python 3.12.

```sh
mkdir "$OUT"
cp build.sh post.cpp prep.lua test.sh test.py verify.lua "$OUT/"
bash "$OUT/build.sh" "$REPO" "$OUT/post.so"
bash "$OUT/test.sh" "$REPO" "$GAME"
```

For the live experiment the normal dedicated server module loader expects the selected `post.so` under `garrysmod/lua/bin/gmsv_sstcpp_linux64.dll`. Use the matching `prep.lua` before the fixed-step scenario and one startup snippet in its begin function after the gamemode is loaded. `atstart.lua` selects both replacements. `update.lua` and `gesture.lua` isolate their individual effects. Top-level `rate.lua` moves only numeric playback arithmetic across the Lua boundary. `track.lua` at the top level is for an extra diagnostic launch with counters. Installation and undo produce JSON lines tagged SSTCpp. Require the expected callback names and an intact shutdown.

The server-side update still reads the actual velocity, water state and ground state, sets playback, handles vehicle pose callbacks and invokes the live gesture callback. Gestures still respect taunting, typing, frame time and the player table. The ambient gamemode and current methods remain observable. A disabled bound replacement delegates back to the captured method. Unknown source revisions or incompatible ownership decline the replacement. The pre-existing engine solver, animation state and all player commands remain active. The isolated rate screen assumes standard numeric methods and finite, positive speed limits. The specialization checks method identities and source revisions. Its math path assumes stock C math functions at installation. Avoid using any of these experimental shortcuts in arbitrary addon stacks without further validation.

## Offline controls

The tests load the local Linux x86-64 Lua library in an isolated state without launching the server. The game-specific require and print functions are mocked in this state. An initial attempt to use the game print function outside its host failed. Module initialization itself uses the public entry point. The fixture reads local game scripts and the project test matrix at `bench/experiments/direct/dispatch/test_animation.py`. In each variant, the native callback is compared with the local reference by ordered calls, arguments, return count, pose parameters, playback and gesture weights. Each matrix has 2,336 updates, including 1,344 vehicle cases. The special variant runs the matrix twice, with observable math wrappers and with the ordinary math functions. The controls include changes to methods mid-update, unsupported inputs, restoration conflicts, saved inactive closures, unknown revisions and unavailable native support.

These checks do not establish arbitrary addon compatibility or validate client prediction. A microbenchmark or an isolated callback is insufficient to qualify a release.

## Timing only

Use `timestamps.lua` as the scenario prefix and `timestamps.start.lua` in begin. These require the ordinary neutral benchmark probe, a local player index, the configured bot population and the active measurement barrier. The independent driver samples one out of eight players using a rotating phase over 240 active ticks. It preserves all method returns including nil tails. Uppercase marks entry and lowercase marks exit. The labels are F FinishMove, P PlayerPostThink, C CalcMainActivity, T TranslateActivity, U UpdateAnimation and G GrabEarAnimation. Timing edges are accumulated only for adjacent events from the same command and actor. Foreign-player calls, missing pairs, changed ownership and reversed clocks invalidate interpretation. The offline test covers 64, 96 and 128 players. The analyzer processes one console file per launch.

```sh
# Run from the top-level post directory with Lupa and LuaJIT 2.1 available.
python3 -B test_timestamps.py
python3 -B test_call.py
python3 -B analyze.py "$LOG"
python3 -B reject.py "$LOG"
```

Use a full gamemode-window console capture as `LOG`. The rejection tests mutate in-memory copies only. The analyzer rejected 14 invalid records per scene for 42 total. The frame clock excludes per-frame aggregation. The inclusive callback measurements overlap, especially the gesture inside UpdateAnimation. For a disjoint observed span, add adjacent edge intervals from FinishMove exit to UpdateAnimation exit. Only use this interpretation if the observed order starts with Ff and ends in u. Extrapolation uses the sampling stride. No blanket overhead subtraction is applied. The clock panel records the totals of 1,000 back-to-back reads, empty wrapper bodies and between-wrapper gaps. The tester and analyzer reject missing commands and unbalanced order. The actual level of timing overhead in a native callback may differ.

## Interface limits

GMod documents [GM:PlayerPostThink](https://wiki.facepunch.com/gmod/GM:PlayerPostThink) as an after-think notification. The tested installed base implementation is an empty function. The corresponding [SDK player command class](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/game/server/player_command.h#L33-L55) defines RunPostThink as a protected method with no replacement callback. The [player header](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/game/server/player.h#L319-L320) declares a virtual PostThink on the player class. No public method to replace the class for existing players appeared in the inspected server interfaces. [The plugin interface](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/public/engine/iserverplugin.h) and [IPlayerInfo](https://github.com/danielga/sourcesdk-minimal/blob/99cafecf352ef5e6af6b1dade2566a8680039152/public/game/server/iplayerinfo.h) do not supply that operation.

The public SDK example runs [command finish, impacts and post-think in order](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/game/server/player_command.cpp#L406-L418). [Base player work](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/game/server/player.cpp#L4333-L4442) includes item handling, animation events, sound, physics shadow and simulated entities. [The derived example](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/game/server/hl2mp/hl2mp_player.cpp#L570-L585) also updates animation state. These are SDK examples, distinct from the closed dedicated server's implementation. Actual application of this experiment is limited to the replaceable [GM:UpdateAnimation](https://wiki.facepunch.com/gmod/GM:UpdateAnimation) and associated gesture callback. A full native integration needs an owner-controlled simulation extension or a compatible development build that exposes the relevant ordered operations.

## Dispatch timing control

For an independent launch use `timing_call.lua` and `timing_call.start.lua`. This version keeps the gamemode functions in place and measures the ordinary live hook.Call entry and exit, including registered handlers. It preserves argument count, return count and nil slots. The gesture helper normally runs inside U without calling hook.Call. Absence of Gg in this control is expected. `analyze_call.py` validates these launches and `test_call.py` checks the same three bot counts against mock dispatch. Both experiments use the same thread clock over different callback boundaries. Subtracting results across launches is not a reliable estimate of hook cost.

Three original gamemode-window captures from the Linux build 27328237 covered 30,720 / 23,040 / 15,360 commands and 3,840 / 2,880 / 1,920 sampled command sequences on Sandbox, DarkRP and Mixed. Each observed sequence was FfPpCcTtUGgu or FfPpCTtcTtUGgu. The additional nested translation occurred in 42, 28 and 31 sampled sequences, respectively. All controls passed actor matching, clock monotonicity, frame completeness, return-order and ownership checks.

| Scene | CPU ms/tick with probes | F exit through U exit ms/tick | P inclusive ms/tick | U inclusive ms/tick | Per-read calibration µs |
|---|---:|---:|---:|---:|---:|
| Sandbox | 5.37239 | 2.18992 | 0.04046 | 0.20055 | 0.1427 |
| DarkRP | 4.73750 | 2.04943 | 0.03250 | 0.16165 | 0.1410 |
| Mixed | 4.73775 | 1.00880 | 0.02055 | 0.10159 | 0.1419 |

Treating the entire F-to-U interval as removable by a PlayerPostThink override would exaggerate the available savings. The majority of observed CPU in the interval falls outside the short gamemode callback bodies. These measurements alone do not identify the native routines in each gap.
