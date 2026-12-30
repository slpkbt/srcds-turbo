# Linux game-thread CPU sampler

One diagnostic run per workload on an isolated Linux x86-64 SRCDS installation. These profiles include instrumentation. Use the standard neutral probe for timed comparisons. The [measured intervals](phase64/WINDOWS_CPU.md), [Lua stack observations](phase64/PARTICIPATION.md) and [aggregate counts](phase64/summary.csv) can be read without starting the game. The [interpretation](phase64/RESULTS.md) explains which conclusions the data support.

## Build and check

Place these files under `bench/profile` and run from the project root. The build includes the existing `bench/probe.cpp`. Use a Linux C++17 compiler with glibc and Linux UAPI headers, or cross-compile with Zig. The file extension follows the benchmark loader convention. The result is an ELF shared object.

```sh
mkdir profile-build
c++ -std=c++17 -O2 -fPIC -shared -Ibench bench/profile/profile_deep.cpp -o profile-build/deep.dll -ldl
c++ -std=c++17 -O2 -rdynamic bench/profile/smoke.cpp -o profile-build/probe-smoke -ldl
```

The tested cross-compiler commands use the same output directory.

```sh
zig cc -x c++ -std=c++17 -target x86_64-linux-gnu.2.28 -O2 -fno-exceptions -fno-rtti -fPIC -shared -I bench bench/profile/profile_deep.cpp -o profile-build/deep.dll -ldl -lc
zig cc -x c++ -std=c++17 -target x86_64-linux-gnu.2.28 -O2 -fno-exceptions -fno-rtti -rdynamic bench/profile/smoke.cpp -o profile-build/probe-smoke -ldl -lc
```

Run the callback test on Linux as the benchmark account. It loads only the test module and emits one million marks. Use a fresh destination for each test. The probe rejects an existing file and requires local permission for self-profiling with Linux software perf events.

```sh
(cd profile-build && SST_PROFILE="$PWD/smoke.tsv" ./probe-smoke && tail -1 smoke.tsv)
```

Expect `valid=1`, a nonzero sample count and `missed_marks=0`. A second attempt at the same file must exit with code 4. Keep all raw traces private. They contain module names, relative instruction offsets and relative times.

## Reproduce a batch

Use Python 3.10+, psutil for the benchmark driver and GNU binutils for decoding. Set `SERVER` to an idle, disposable, unmodified benchmark installation with Sandbox, DarkRP and gm_construct. The first command checks the Lua template and driver arguments without creating files or launching a server. The second runs three sessions in sequence. The existing driver exclusively creates and then removes its temporary autorun script and probe. Select an unused output directory each time.

```sh
python3 -B bench/profile/capture.py --server "$SERVER" --probe profile-build/deep.dll --out profile-build/raw
python3 -B bench/profile/capture.py --server "$SERVER" --probe profile-build/deep.dll --out profile-build/raw --execute
python3 -B bench/profile/decode.py profile-build/raw profile-build/report --server "$SERVER"
```

The decoder starts no game. It expects sandbox, mixed and darkrp directories, each with perf.tsv, profile.csv and row.json. Use the same installation and system libraries as at capture time. The generated JSON contains detailed counts locally. Only aggregates are included here.

## Capture contract

- The GameMode hook template in `capture.py` inserts markers in memory only after matching every anchor exactly once. Marker IDs 1–9 correspond to StartCommand, SetupMove, Move, FinishMove, PlayerPostThink, CalcMainActivity, UpdateAnimation, Think and Tick. The exercise markers are 10 for physics entry, 11 for GLua entry and 0 for GLua exit. A different callback sequence requires its own analysis.
- The probe samples only the calling thread at a requested 701,173 ns CPU period. The maximum chain length is 64, with space for 1,048,576 markers and up to 32 MiB of event data on 4 KiB pages. It gathers no raw stack contents. Unmapped frames can include JIT code and unreliable return sites.
- The sampler refuses lost, throttled, full or incomplete records. Check movement, zero dropped marks, a successful shutdown, matching tick totals and period coverage near one. Coverage is sample count times period divided by estimated user CPU. Investigate outside 0.90–1.10. A successful capture alone says nothing about marker overhead.
- The decoder uses sized symbols from `nm` and public unwind ranges from `readelf`. Unnamed groups have ordinal labels. Compare labels only within the same build and decode batch. Off-CPU waits, network traffic, memory volume, hidden frames and work on other threads need separate measurements.

## Scheduler diagnostics

For a separate Linux x86-64 trial add `--scheduler --equal-steps` to `bench/run.py` with the **neutral** probe and at least two seconds of warmup. The standalone paired runner excludes this option. Run `python3 -B bench/profile/check_waits.py` to test ambiguous sleeps and missing switch data offline.

The observer opens a per-task perf switch ring and polls the child game thread's wait channel at randomized times. It records time on CPU, preempted time, other time off CPU and the interior between two positive nanosleep observations within one uninterrupted wait. A separate statistical proxy subtracts estimated nanosleep occupancy only. Explicit lock waits and unclassified preemptions remain. Check `scheduler.perf_valid`, `scheduler.usable_proxy`, coverage, cap status and the CPU cross-check before reading the proxy. A false validity flag leaves the scheduler inference unverified. Permission failures require no adjustment to kernel policy.

A timer sleep can have purposes beyond frame pacing. Neither estimate can measure the exact native frame boundary. Never use these data as the primary performance ratio. The observer itself costs CPU. Threads that exit between host polls may be absent from per-thread summaries.
