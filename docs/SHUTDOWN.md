# Windows x64 shutdown follow-up

One Turbo process on eight efficiency cores exceeded the original 20-second quit limit in the [topology sweep](WINDOWS.md). The game wrote its Lua shutdown marker. The driver stopped the remaining process and counted that trial as a failure. This does not identify the thread or component responsible.

This follow-up keeps the original failure and changes the observation limit to **60 seconds** for both variants. Both run the same 64-bot Sandbox scene for 12 seconds after a 4-second warm-up on Windows x64, dedicated build 27328237. The first launch alternates between rounds. Timing starts at the request to send quit and excludes forced cleanup. The original deadline is reported separately.

| Affinity | Build | Clean ≤20 s | Clean ≤60 s | Median quit, s | Longest wait, s | P99 interval, ms |
|---|---|---:|---:|---:|---:|---:|
| 8E | Vanilla | 2/5 | 2/5 | 0.532 | 60.079 | 26.958 |
| 8E | Turbo | 1/5 | 1/5 | 0.484 | 60.094 | 17.840 |
| all | Vanilla | 5/5 | 5/5 | 0.454 | 0.485 | 28.608 |
| all | Turbo | 5/5 | 5/5 | 0.469 | 0.484 | 15.374 |

**Leave the normal processor assignment in place on this host.** The eight-E-core mask failed seven of ten follow-up shutdown checks. All ten follow-ups on the full CPU set exited normally in less than half a second. All seven timeouts delivered the quit command and wrote the Lua shutdown marker before the driver intervened. Both installations logged the engine message `Illegal termination of worker thread!` during the campaign. This happened in the control installation as well, so loading Turbo is not a prerequisite. The underlying cause remains unresolved.

Intervals include intentional waiting. Their P99 column is the median of completed runs. The Windows timing request can affect wake-up granularity. The two builds also differ in other settings, so this comparison cannot isolate the timer option alone. See the [separate timer experiment](TIMER.md).

Repeat with the [runner](../bench/README.md). Use `--cpus all` for the second series and a different output path.

~~~powershell
python bench/run.py --server vanilla=lab/wincontrol --server turbo=lab/winrelease --probe gmsv_sstprobe_win64.dll --out results/exit8 --cpus 12,13,14,15,16,17,18,19 --bots 64 --seconds 12 --warmup 4 --repeat 5 --continue-on-error --shutdown-timeout 60
~~~

[All 20 follow-up records](results/shutdowns.json) · [Host and methodology](../BENCHMARKS.md)

## A timeout with all processors available

The processor mask alone does not explain every timeout. A [separate timer test](TIMER.md) used all 20 logical processors. With the Windows precision request disabled, run `0006-turbo_off-64` completed its measurement and reached the Lua shutdown hook. It failed to exit within 60 seconds. At about 55 and 64 seconds of process age the module list no longer included `gmsv_srcds_turbo_win64.dll` or `server.dll`. The last console message reported an illegal worker thread termination. The available observations cannot identify the original cause. The driver stopped the isolated process and counted the launch as a failure.

The first run with precision enabled exited after 15.938 seconds. Its largest tick interval was 662.46 ms at tick 473. The game-thread counter recorded 6.83 million cycles for that interval. This single observation cannot separate blocking, descheduling or other host activity. The [repeat series](TIMER_REPEAT.md) kept both installations and the same settings. All ten repeat runs exited in at most 0.50 seconds and no interval exceeded 30 ms.
