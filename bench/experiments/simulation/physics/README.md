# VPhysics recording and offline simulation trials

These opt-in experiments are for a disposable Linux x86-64 game server. The module requests VPhysics031, VPhysicsCollision007 and VEngineServer021 from the loaded Source factories. On the game thread it reads active bodies and releases each temporary friction snapshot immediately. It never calls Simulate, changes bodies, installs a solver or advances time. None of these measurements is a whole-server speedup.

## Build and test

Use the x86-64 GMod SDK headers from [sourcesdk-minimal](https://github.com/danielga/sourcesdk-minimal/tree/99cafecf352ef5e6af6b1dade2566a8680039152), GCC 13 and a new output directory. Set ROOT to the repository if building from a source export. Run from the directory containing this README.

```sh
bash build.sh "$SDK" "$OUT"
python3 -B test_lua.py
SANITIZE=1 bash offline.sh "$SAN_OUT"
```

The Lua tests require Lupa with LuaJIT 2.1. The native test exercises 480 arrangements with up to 512 bodies, including exact boundary touches, negative coordinates, dense overlap, disconnected groups, identity changes and a constant-acceleration motion case. The offline numerical build does not need SDK headers. Its sanitizer mode uses ASan and UBSan.

## Capture

For recordings, set SST_DIAG_DIR to an existing absolute directory writable by the isolated server account **before** running build.sh. A recorder compiled this way writes a new sample-PID.bin once, after the 96th consecutive snapshot. An existing file causes a failure. Recording includes numeric pose and body properties, current active contact pairs, fixture ordinals and creation serials. No engine pointer is stored in a recording. Use the same compiler, standard library, byte order and architecture to read these local raw structure dumps.

Load one module as gmsv_sstcpp_linux64.dll per isolated process. The Lua prelude and start snippet use the fixed-step benchmark's scenario locals. The start snippet executes inside begin after the origin is obtained. Capture only in dedicated diagnostic launches.

| Module | Prelude | Start snippet | Purpose |
|---|---|---|---|
| probe.so | probe.lua | probe.start.lua | Verify timestep, gravity and active population |
| module.so | prep.lua | atstart.lua | Compare contact capture, broadphase and ballistic estimates in Mixed |
| module.so | prep.lua | atstart_all.lua | Capture active bodies in scenes without fixture props |
| recorder.so | recorder.lua | recorder.start.lua | Save the numerical data |
| recorder_flags.so | recorder_flags.lua | recorder.start.lua | Save the same data and independently count the player-held flag |

The physics_cost panel reports sums of microseconds of thread CPU. Its historical field wall measures the inclusive module call using the neutral thread CPU probe. It excludes GLua fixture-key preparation. Timing a recording or a differential test cannot establish the cost of a production replacement.

## Replay

```sh
bash offline.sh "$OUT" "$SAMPLE1" "$SAMPLE2"
"$OUT/graph" "$SAMPLE1"
"$OUT/backward" "$SAMPLE1" "$SAMPLE2"
```

The offline build requires no game or SDK. When building just the numerical replay tools, run `bash offline.sh "$OUT"` once before supplying sample paths. Run invalid workloads separately as negative controls. The verify executable returns 2 if the selected bidirectional envelope drops any observed current or next-step contact. It compares a spatial grid and sweep-and-prune to exhaustive pairwise testing on the same candidate boxes. Current contacts count unique active-body pairs once per frame. The next-step check covers only fixture-to-fixture pairs with stable identity. Contact with a static object, collisions during the interval without a retained friction contact, constraints, controllers and the order of events are outside this equivalence test. Connected components of the observed graph alone cannot establish independent physics islands.

The forward candidate extends each box along the displacement predicted from velocity, gravity and the current timestep, then adds 12 units in each direction. The second candidate also covers the displacement inferred from implicit velocity in the previous interval, adds a rotational radius allowance and uses a three-unit margin. Both are heuristics. A larger margin increases false positives and cannot guarantee capture under arbitrary external movement.

The motion driver replays the known velocity targets of the stock Mixed fixture script as external inputs. The integrator itself receives just the body, timestep, air density and optional target. The tested alternatives account for local center-of-mass offset in world space, rotation, angular and linear damping and approximate aerodynamic drag. No collision impulses are resolved. Score each transition against the next observed origin. A clear pair of endpoints does not guarantee a collision-free interval. The results include exact coordinate matches, tolerances of 0.001, 0.01 and 0.1 world units, and maximum and root-mean-square errors. A low median with a large worst-case error disqualifies an authoritative replacement.

## Recorded Mixed trial

The seven diagnostic recordings each contain 96 consecutive snapshots of a scene with 48 fixture props. Four launches met the 64-moving-bot gate. The three listed in the second command below had only 60, 62 and 62 moving bots, respectively. They remain useful negative controls. Set `SAMPLES` to the folder containing the extracted numerical recordings and `OUT` to the directory containing the offline tools.

```sh
bash offline.sh "$OUT" "$SAMPLES/sample-1487.bin" "$SAMPLES/sample-2017.bin" "$SAMPLES/sample-2065.bin" "$SAMPLES/sample-958.bin"
bash offline.sh "$OUT" "$SAMPLES/sample-600.bin" "$SAMPLES/sample-624.bin" "$SAMPLES/sample-1022.bin"
```

The first command returns 0. The second returns 2 because the selected envelope missed one next-step fixture pair in sample-1022.bin. Times from these recordings are diagnostic only. The envelope was selected using exploratory data, including three of the four eligible recordings.

| Group | Frames | Active pairs found / observed | Candidate pairs | Next-step fixture pairs found / observed | Fixture candidates |
|---|---:|---:|---:|---:|---:|
| Eligible, forward | 384 | 2,785 / 2,785 | 29,389 | 762 / 762 | 10,656 |
| Eligible, bidirectional with rotation | 384 | 2,785 / 2,785 | 15,796 | 762 / 762 | 5,890 |
| Rejected, forward | 288 | 1,790 / 1,793 | 20,327 | 360 / 360 | 7,773 |
| Rejected, bidirectional with rotation | 288 | 1,793 / 1,793 | 11,346 | 359 / 360 | 4,595 |

The normalized rotation model matched exactly 346 of 18,240 fixture transitions in the four eligible recordings. Of these transitions, 7,352 were within 0.001 world units, 1,363 missed by more than one unit and the largest error was 66.37 units. The position predictor fails the equivalence requirement. In sample-958 the engine reported 937 held instances out of 4,608 fixture observations. The 1 kg, spin damping 10 and drag-disabled profile matched 965 instances, including 869 of the held instances. These ownership counts come from the recorder's summary line and cannot be recovered from the binary snapshot alone.

## Engine boundary

The compatible SDK exposes collision filtering, notifications, active-body enumeration and a whole-environment simulation call. It exposes no input that supplies the solver with an externally computed list of contact islands. The [public server example](https://github.com/alliedmodders/hl2sdk/blob/gmod/game/server/physics.cpp) illustrates how buffered touches, body updates and shadow updates surround the simulation. Correct replacement would have to preserve those effects as well as positions and velocities. The 1 kg, high angular damping, drag-disabled profile often coincides with player interaction. The additional recording mode compares it against FVPHYSICS_PLAYER_HELD because that profile is not a reliable ownership test.
