# Movement and spatial experiments

These files stay outside the installed addon. Use an offline disposable server with a clean copy of the app 4020 game files, published v1.0.0 native library and the Balanced profile. The experimental payload is unsigned and uses the existing version handshake. It is not a v1.1.0 release.

## Reproduce the movement pilot

Run from the repository root with Python 3.10+ and lupa. Set GAME to the path of the unmodified garrysmod directory.

```sh
python -B bench/experiments/checkmove.py "$GAME"
python -B bench/experiments/checkstride.py "$GAME"
python -B bench/experiments/assemble.py build-110/proto2
```

The differential tests load the relevant stock Lua source from that copy using LuaJIT. They compare paths for class changes, driving, player state transitions, modified callbacks and uninstall with simulated engine methods. They do not certify equivalence in the live engine. Assembly requires a new output directory. The resulting Lua directory is the entire experimental addon. Test it in a fresh disposable root with the corresponding native module. Compare against a separate stock root using [the paired runner](../PAIRED.md).

The experiment preserves dispatch of registered hooks. It guards the base implementation by source hashes, debug metadata and method references. For known states it shortens activity selection and dispatch to a cached player class. Unrecognized states use existing handlers. The combined pilot selects only the movement paths and activity specialization. It excludes the use-trace and profiling prototypes. Loading HolyLib disables this experiment. Runtime reload and changes to third-party overrides need separate validation before any integration.

## Query oracle

The independent Mixed diagnostic prepends `oracle.lua` to the scenario, then calls `SSTLabOracle(start,bots,props,cfg,path,function() return step,finished end)` once inside the scenario's begin function after obtaining the origin. The 44 observations include all 16 query centres, one direct repeat and one full-world comparison per observation. The oracle records set mismatches and orders among equal sets. No differing set may count as an ordering match. Collection, OBB filtering, position copying and encoding costs are separate. It writes oracle.json into the scenario's own output directory. Never combine this diagnostic with speed measurements.

## Check the saved short trials

For the b93f176 research archive, extract the traces into a fresh directory and run `python -B bench/experiments/replay_pilot.py PATH_TO_EXTRACTED_TRACES` with Python 3.10 or later. The directory must contain SHA256SUMS and support/metrics_*.json. The verifier checks file hashes, rebuilds the pairs using their original order, checks the two documented host-activity exclusions, rejects duplicate valid seeds and recalculates means from tick CSV files. The reported 95% bands use whole pairs. This reproduces a short screening comparison only.

## Collision-space diagnostic

The follow-up uses the same Mixed fixture with a neutral Linux clock. Prepend `collision_oracle.lua` to the isolated scenario and insert `SSTCollisionOracle(start,cfg,path,function() return step,finished end)` immediately after `local start = origin()` in begin. Use 64 bots, 48 bodies, seed 4837, five seconds of warmup and eight seconds of measured work. Inspect collision_oracle.json, require status ok, 44 samples, 704 comparisons each for snapshot and live_collision, zero mismatch counts and full input activity. The variants without the server-only filter are negative controls. Aggregated times use microseconds. Divide batch totals by samples and each variant's cpu_us by its n. The diagnostic calls extra queries and belongs outside any speed comparison. See the [full comparison](../../RESEARCH_NOTES.md).
