## Extended dedicated-server exercises

These workloads run only in isolated, disposable installations. The benchmark rejects human clients. The cleanup scene runs [the normal map cleanup](https://wiki.facepunch.com/gmod/game.CleanUpMap) inside that disposable game. Never use a working server or a shared database.

Run the existing driver with a neutral probe, a fresh output directory and matching installations. For the large fixtures start with an empty Sandbox server on gm_flatgrass. Use at least 12 seconds of warm-up for quiet bodies. On gm_flatgrass the quiet grid starts 4096 units along the X axis from the starting position to keep large fixtures clear of central structures. Verify that every body settles naturally. For changing player scenes, use at least eight bots. The examples below show only the varying arguments.

| Scene arguments | Work and acceptance |
|---|---|
| `--scene quiet --map gm_flatgrass --bots 0 --props 100` | Motion stays enabled. All bodies must stay asleep throughout the measured window. |
| `--scene heavy --map gm_flatgrass --bots 0 --props 250` | Drums receive repeatable alternating impulses, with collision and gravity enabled. Also run both scenes with 100, 250, 500 and 1000 drums where supported. |
| `--scene weld --map gm_flatgrass --bots 0 --props 100` | Adjacent pairs receive a [weld](https://wiki.facepunch.com/gmod/constraint.Weld) with collision enabled. All constraints must survive. Use even counts up to 500. |
| `--scene npc --map gm_flatgrass --bots 8 --npcs 16` | Citizen AI receives short [movement orders](https://wiki.facepunch.com/gmod/NPC:SetLastPosition). Each actor must remain alive and move at least four units between two samples. Map navigation affects the result. |
| `--scene combat --bots 16` | Bots use [FireBullets](https://wiki.facepunch.com/gmod/Entity:FireBullets) in the direction of another bot, with ordinary damage. Counts callbacks and bot hits separately. This tests engine bullet processing and damage hooks, excluding SWEP input prediction. |
| `--scene churn --bots 8 --work 32` | Spawn a batch of dynamic model entities every eight ticks and remove them three ticks later. Actual removal counts must match. |
| `--scene cleanup --bots 8 --work 64` | Recreate a batch every 151 ticks and clean the map. Each cycle must deliver PostCleanupMap and all entity removals. New batches stop half a second before each boundary. |
| `--scene glua --bots 32 --work 64` | Exercise proximity, class and player lists, a changing scoreboard, JSON encoding, compression and a byte-exact decompression check. |
| `--scene rp --mode darkrp --bots 16` | Check the real DarkRP item eligibility hook, wallet, role label and job change permission. Bots switch equipment using [SelectWeapon](https://wiki.facepunch.com/gmod/Player:SelectWeapon) and the next tick checks the active weapon. The fixture never spends funds, awards money or changes jobs. |
| `--scene net --bots 32 --work 4` | Build proximity filters, write rosters and send only to the local bots. [BytesWritten](https://wiki.facepunch.com/gmod/net.BytesWritten) measures logical message size including engine framing. Packets and client bandwidth require a separate client test. |

### Accounting

The original game, cluster, physics, Lua and mixed scenarios keep their own workloads. Extra scenes use fixed tick counts rounded from seconds and the engine tick interval. Compute achieved Hz from measured elapsed time. A slow process can take longer than requested. Keep failures and do not compare mismatched input counts.

Each summary records `extended` counters for the measured window only. The driver checks moving bots, fixture activity, command-dependent outcomes and the completed tick count. Compare counts between the paired runs as well. Match scene, seed, map, mode, repetitions, bots, tick count, work settings, construction counts, impulses, NPC orders, attacks and requested messages as applicable. Report outcome differences including hits, recipients, awake time, returned query items, inventory state and entity counts. Discard pairs from performance claims if an arm received a materially different workload. Inspect failures even when the process exited normally.

For a joint physics plus GLua comparison, use the original mixed scenario. The heavy and welded scenes exercise separate fixture types. No diagnostic measure or serializer-only result qualifies as a whole-server speedup.

Run `python -B bench/test_extended.py` with psutil and lupa for the offline checks. These are LuaJIT doubles and Python parser checks. A full SRCDS launch remains necessary to verify game behavior.
