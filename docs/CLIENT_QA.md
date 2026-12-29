# Real-client checks on Windows

These tests ran a separate dedicated server and a real game client on the same PC. Stock means an unmodified runtime with the common test fixture. Turbo 7 is [GMod Turbo 7.0.0](https://github.com/slpkbt/gmod-turbo/releases/tag/v7.0.0) in Quality mode. Turbo on the server means SRCDS Turbo 1.0.0 with Balanced defaults.

## Sandbox on gm_construct

Five fresh process pairs per combination. Each client joined twice, with the launch order rotated between rounds. Values are medians. FPS and server timing combine both sessions.

| Client + server | First join, s | Rejoin, s | Client FPS | Server Hz | P99 interval, ms | Ping, ms |
|---|---:|---:|---:|---:|---:|---:|
| Stock + Stock | 2.90 | 2.21 | 119.74 | 66.30 | 30.88 | 2.00 |
| Turbo 7 + Stock | 2.14 | 1.75 | 120.00 | 66.52 | 30.73 | 5.00 |
| Stock + Turbo | 2.88 | 2.23 | 119.73 | 66.50 | 16.95 | 5.00 |
| Turbo 7 + Turbo | 2.16 | 1.72 | 120.00 | 66.55 | 17.03 | 1.00 |

![Join times](assets/bench/client/first-join.svg)

## Gameplay

- **Sandbox, two connections**. 40/40 sessions replicated both creation and removal of the test prop. 40/40 moved more than two world units. Physics gun drops on the test prop in 34/40. Colour tool applied in 34/40.
- **DarkRP, two connections**. 4/4 sessions replicated both creation and removal of the test prop. 4/4 moved more than two world units.
- **Sandbox, map transition**. 2/2 sessions replicated both creation and removal of the test prop. 2/2 moved more than two world units. Physics gun drops on the test prop in 1/2. Colour tool applied in 1/2.

### Tool interaction follow-up

The fixed input sequence missed one or both interaction markers in 3 of 20 visits to the stock server and 3 of 20 visits to Turbo in the Sandbox matrix. The crate was placed 145 units along the world X axis from the spawn point. The test did not record line of sight or intervening geometry, so the reason for these misses is unresolved.

Repeating all four combinations on gm_flatgrass gave **8/8** complete interactions including the reconnects. This additional set used the same placement and input sequence. It is separate from the timing table and leaves the original results intact. [Open-ground observations](results/flat.json).


The server reported a nonempty job and a wallet consistent with the one-unit affordability check in 4/4 DarkRP sessions. No purchase was made.

Each DarkRP combination ran once with a reconnect. The test covers joining, spawning, movement and prop replication in a clean installation. Transactions, custom jobs, databases and Workshop packs were outside the test.

- Stock + Turbo joined DarkRP in 4.96 s and rejoined in 4.02 s.
- Turbo 7 + Turbo joined DarkRP in 3.51 s and rejoined in 2.06 s.
- Turbo 7 + Turbo went from gm_construct to gm_flatgrass. The client took 2.33 s from its first completion marker to the second InitPostEntity. This includes the controller delay before changelevel.

Clean process exits in 23/23 pairs. Detected errors in game logs: 0. Highest sampled server-side packet loss: 0%.

## Server traffic samples

| Client + server | In, KB/s | Out, KB/s | Ping, ms | Loss, % |
|---|---:|---:|---:|---:|
| Stock + Stock | 5.52 | 5.68 | 5.00 | 0.00 |
| Turbo 7 + Stock | 5.51 | 5.68 | 5.00 | 0.00 |
| Stock + Turbo | 5.51 | 5.86 | 5.00 | 0.00 |
| Turbo 7 + Turbo | 5.54 | 5.88 | 5.00 | 0.00 |

These medians use the two Sandbox joins per trial. The game server's `stats` command reports the current aggregate rates about eight seconds after the player spawns. The fixture samples server-side ping and packet loss one second later. These are point observations on a single machine. They cannot establish bandwidth usage for remote players.

## Shared CPU and measurement limits

| Client + server | Client CPU, % | Server CPU, % | Host CPU, % |
|---|---:|---:|---:|
| Stock + Stock | 20.8 | 0.9 | 1.7 |
| Turbo 7 + Stock | 28.2 | 1.2 | 2.1 |
| Stock + Turbo | 21.5 | 0.3 | 1.8 |
| Turbo 7 + Turbo | 28.5 | 0.6 | 2.2 |

These CPU values are duration-weighted means from consecutive host samples. They include loading, play and disconnect. Windows CPU accounting is coarse, so individual samples can read zero during light play. Each process uses 100% per logical processor. Host CPU uses 100% for the entire machine. Both processes compete for CPU and memory. These samples measure concurrent demand. They cannot isolate the penalty compared with running a remote client.

- Dedicated Windows x64 public build 27128718. Game client App 4000, build 27128702. Private LAN on a local adapter, password protected, no public listing, Workshop disabled. Both processes ran in insecure mode for this isolated check. No extra client addons.
- Windowed 1024 × 768, VSync off, 120 FPS cap including background. Client FPS counts Think calls after the first two seconds until approximately eleven seconds after InitPostEntity. Near the cap, higher render throughput is hard to detect.
- The join clock starts at JoinServer in the menu. It ends at client InitPostEntity. It excludes process startup and does not measure the first displayed frame. A reconnect follows a two-second gap.
- Server intervals span PlayerInitialSpawn to disconnect or map shutdown. They include waits, loading and scheduler jitter. The table reports the median of the per-session P99 values. Ping is a client sample near the end of each session. Loss is sampled on the server. No measured wire byte counts, choke or WAN comparison.
- The fixture creates a crate on the server, waits for client replication and aims the physics gun and colour tool in Sandbox. It checks for a drop and a colour change on that same crate. After removal, the client confirms the old handle became invalid. Movement is measured on the server.

[Sanitized observations](results/clients.json) · [All tests](../BENCHMARKS.md)
