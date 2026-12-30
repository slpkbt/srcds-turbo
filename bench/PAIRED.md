# Exploratory paired runs on Linux

Use the [benchmark setup](README.md) with two disposable, offline SRCDS roots and
a shared neutral Linux probe. Match the game build, map, gamemode, addons,
settings, CPU affinity and slot limit. Give each experiment a new output directory.
The two server labels also identify the arms in the analysis.

```sh
python3 -B bench/paired_run.py --server vanilla=lab/vanilla --server turbo_c=lab/turbo-c --probe gmsv_sstprobe_linux64.dll --scene game --mode sandbox --bots 128 --slots 128 --warmup 5 --seconds 15 --repeat 4 --seed 2718 --out results/sandbox-trials --continue-on-error
python3 -B bench/pairs.py results/sandbox-trials --a vanilla --b turbo_c --scene sandbox > results/sandbox-pairs.json
```

Use one positive bot count per invocation. The other main cases are
`--scene game --mode darkrp --bots 96` and `--scene mixed --mode sandbox --bots 64`.
Pass `--scene darkrp` or `--scene mixed` respectively to the analyzer.

Each repetition launches two processes sequentially, alternating AB and BA.
Both use `--equal-steps` and the same seed. Each new pair adds 2119 to the
starting seed modulo 2³¹. A failed launch stops the series unless
`--continue-on-error` is set. The runner exits with code 1 if a trial failed.

Each numbered directory contains `row.json` and the available raw traces.
`console.txt` captures the current launch from `-condebug`. The runner counts
`[ERROR]` and `Lua Error:` markers and flags missing or empty logs.
For Turbo it preserves the exact `config.json`, records whether the addon created
it on first launch, and copies fresh telemetry when available. The package digest
is SHA-256 over the concatenated binary SHA-256 digests of the Linux module,
sorted addon Lua files and config, in that order. The executable and probe
have separate hashes.

Review every rejection in the analysis JSON. The analyzer exits with code 1
when any pair is invalid. Its speedup is the ratio of mean main-thread CPU time
per tick. The 95% interval resamples whole pairs and is omitted for one pair.
These results are exploratory and cannot establish release readiness.
