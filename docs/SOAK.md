# One continuous game session

A real Windows game client running GMod Turbo 7.0.0 joined a dedicated SRCDS Turbo 1.0.0 server on the same machine. Both used the public game branch. Sandbox on gm_flatgrass, 32 slots, Balanced with two workers, PhysicsGuard in observe mode. The client ran at 1024 × 768 with a 60 FPS cap. This is a stability check with one client. There is no comparison arm.

![Minute-by-minute server timing and memory](assets/bench/soak/session.svg)

| Observation | Result |
|---|---:|
| Connected play after InitPostEntity | 3620.0 s |
| Time with controlled load | 3611.6 s |
| Ticks / mean rate | 240,767 / 66.666 Hz |
| Slowest complete minute | 66.665 Hz |
| Highest one-minute P99 interval | 23.717 ms |
| Longest tick interval | 78.503 ms |
| Gaps over 50 / 100 / 250 ms | 5 / 0 / 0 |
| Minimum bots / moving bots / props per complete minute | 16 / 16 / 12 |
| Jobs submitted / verified / fixture errors | 7222 / 7222 / 0 |
| Rejected jobs / snapshot write errors | 0 / 0 |
| Peak sampled RSS / private memory | 169.68 / 262.55 MiB |
| Median RSS, first / last five minutes | 165.57 / 169.57 MiB |
| Client Think rate | 60.00 FPS |
| Median client ping / maximum sampled packet loss | 1 ms / 0% |
| Median server rate in / out | 5.60 / 47.92 KB/s |

## Procedure

The session began with a physics gun pickup and release, a colour tool operation and a replicated removal. Nine seconds after joining, the fixture added 16 server bots and 12 metal drums. It applied small impulses once per second and prevented damage only to those fixtures. The client moved in a circle. Bots turned, moved and jumped. Each second, the fixture submitted a spatial query on the current bot positions and a known CRC-32 test vector. It checked counts, the presence of nearest indices and the checksum when the callbacks arrived.

Each minute records actual Tick intervals with SysTime, including waits. Percentiles use nearest rank. The chart contains 60 complete windows. The last partial window contributes to totals. A moving bot changed position by more than two world units between at least two observations in the window. The host sampled memory about once per second, aligned to the first observation with 16 bots. The first and last five-minute values are medians of those per-minute medians. This duration cannot rule out slow leaks.

The server printed the `stats` network rates at minute boundaries. The local adapter and the absence of remote clients limit the interpretation. The controlled client disconnected and both processes exited with code 0.

[Numeric samples](results/soak.json) · [Host and methodology](../BENCHMARKS.md) · [Server fixture](../bench/README.md#one-hour-exercise-with-a-connected-client)
