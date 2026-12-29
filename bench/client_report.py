"""Render sanitized dedicated-server and game-client observations."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

import charts


PAIRS = {
    ("stock", "stock"): "Stock + Stock",
    ("turbo7", "stock"): "Turbo 7 + Stock",
    ("stock", "turbo"): "Stock + Turbo",
    ("turbo7", "turbo"): "Turbo 7 + Turbo",
}


def require(value):
    if not value:
        raise ValueError("Invalid client test record")


def inspect(rows):
    keys = set()
    for row in rows:
        pair = row["client"], row["server"]
        change = row["map_change"]
        mode = row["mode"]
        require(pair in PAIRS and mode in ("sandbox", "darkrp"))
        key = pair, change, mode, row["trial"]
        require(key not in keys)
        keys.add(key)
        require(len(row["sessions"]) == 2 and row["host"])
        for i, item in enumerate(row["sessions"]):
            require(item["kind"] == ("first" if i == 0 else "map" if change else "rejoin"))
            require(item["map"] == ("gm_flatgrass" if i and change else "gm_construct"))
            for k in ("duration_s", "connect_s", "fps", "actual_hz", "interval_p99_ms", "ticks",
                      "client_ping_ms", "server_ping_ms", "loss_pct", "distance", "in_kbs", "out_kbs"):
                require(math.isfinite(item[k]) and item[k] >= 0)
            require(item["ticks"] > 0 and item["duration_s"] >= 11 and item["connect_s"] > 0)
        for sample in row["host"]:
            require(all(math.isfinite(v) and v >= 0 for v in sample.values()))
    expected = {(pair, False, "sandbox", i) for pair in PAIRS for i in range(1, 6)}
    expected.update({((c, "turbo"), False, "darkrp", 1) for c in ("stock", "turbo7")})
    expected.add((("turbo7", "turbo"), True, "sandbox", 1))
    require(keys == expected)


def report(rows, dest, flat):
    inspect(rows)
    require(len(flat) == len(PAIRS) and {(r["client"], r["server"]) for r in flat} == set(PAIRS))
    checks = [s for r in flat for s in r["sessions"]]
    require(len(checks) == 8 and all(s["map"] == "gm_flatgrass" for s in checks))
    require(all(r["clean_exit"] and not r["errors"] for r in flat))
    flat_pass = sum(s["synced"] and s["removed"] and s["colour"] and s["physgun"] and s["distance"] > 2
                    for s in checks)
    groups = {pair: [r for r in rows if r["mode"] == "sandbox" and not r["map_change"]
                     and pair == (r["client"], r["server"])] for pair in PAIRS}
    table = [
        "# Real-client checks on Windows", "",
        "These tests ran a separate dedicated server and a real game client on the same PC. "
        "Stock means an unmodified runtime with the common test fixture. Turbo 7 is "
        "[GMod Turbo 7.0.0](https://github.com/slpkbt/gmod-turbo/releases/tag/v7.0.0) in Quality mode. "
        "Turbo on the server means SRCDS Turbo 1.0.0 with Balanced defaults.", "",
        "## Sandbox on gm_construct", "",
        "Five fresh process pairs per combination. Each client joined twice, with the launch order rotated "
        "between rounds. Values are medians. FPS and server timing combine both sessions.", "",
        "| Client + server | First join, s | Rejoin, s | Client FPS | Server Hz | P99 interval, ms | Ping, ms |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    values = {}
    simultaneous = []
    rates = []
    for pair, runs in groups.items():
        name = PAIRS[pair]
        all_sessions = [s for r in runs for s in r["sessions"]]
        first, second = [[r["sessions"][i]["connect_s"] for r in runs] for i in range(2)]
        values[name, 0] = first
        vals = [median(first), median(second)]
        vals.extend(median(s[k] for s in all_sessions)
                    for k in ("fps", "actual_hz", "interval_p99_ms", "client_ping_ms"))
        table.append("| " + name + " | " + " | ".join(f"{v:.2f}" for v in vals) + " |")
        rates.append(f"| {name} | " + " | ".join(f"{median(s[k] for s in all_sessions):.2f}"
                     for k in ("in_kbs", "out_kbs", "server_ping_ms", "loss_pct")) + " |")
        samples = [(cur["t"] - prev["t"], cur) for run in runs
                   for prev, cur in zip(run["host"], run["host"][1:])]
        duration = sum(dt for dt, _ in samples)
        require(samples and all(dt > 0 for dt, _ in samples))
        simultaneous.append("| " + name + " | " + " | ".join(
            f"{sum(dt*s[k] for dt, s in samples)/duration:.1f}"
            for k in ("client_cpu", "server_cpu", "host_cpu")) + " |")
    img = dest / "assets/bench/client/first-join.svg"
    img.parent.mkdir(parents=True, exist_ok=True)
    svg = charts.chart("First connection to a dedicated server", "s",
                       "JoinServer to InitPostEntity · lower is better",
                       "Windows x64 · Sandbox · gm_construct · client + server on one host",
                       values, "", {0: "First join"})
    img.write_text(svg, encoding="utf-8", newline="\n")
    table += ["", "![Join times](assets/bench/client/first-join.svg)", "",
              "## Gameplay", ""]
    for caption, subset in [
        ("Sandbox, two connections", [r for rs in groups.values() for r in rs]),
        ("DarkRP, two connections", [r for r in rows if r["mode"] == "darkrp"]),
        ("Sandbox, map transition", [r for r in rows if r["map_change"]]),
    ]:
        sessions = [s for r in subset for s in r["sessions"]]
        count = len(sessions)
        line = (f"- **{caption}**. {sum(s['synced'] and s['removed'] for s in sessions)}/{count} "
                "sessions replicated both creation and removal of the test prop. "
                f"{sum(s['distance'] > 2 for s in sessions)}/{count} moved more than two world units.")
        if subset[0]["mode"] == "sandbox":
            line += (f" Physics gun drops on the test prop in {sum(s['physgun'] for s in sessions)}/{count}. "
                     f"Colour tool applied in {sum(s['colour'] for s in sessions)}/{count}.")
        table.append(line)
    misses = {}
    for sv in ("stock", "turbo"):
        misses[sv] = sum(not (s["colour"] and s["physgun"]) for (client, server), runs in groups.items()
                         if sv == server for run in runs for s in run["sessions"])
    table += ["", "### Tool interaction follow-up", "",
              f"The fixed input sequence missed one or both interaction markers in {misses['stock']} of 20 "
              f"visits to the stock server and {misses['turbo']} of 20 visits to Turbo in the Sandbox matrix. "
              "The crate was placed 145 units along the world X axis from the spawn point. The test did "
              "not record line of sight or intervening geometry, so the reason for these misses is unresolved.", "",
              f"Repeating all four combinations on gm_flatgrass gave **{flat_pass}/8** complete interactions "
              "including the reconnects. This additional set used the same placement and input sequence. "
              "It is separate from the timing table and leaves the original results intact. "
              "[Open-ground observations](results/flat.json).", ""]
    role = [s["role_and_wallet"] for r in rows if r["mode"] == "darkrp" for s in r["sessions"]]
    table += ["", f"The server reported a nonempty job and a wallet consistent with the one-unit "
              f"affordability check in {sum(role)}/{len(role)} DarkRP sessions. No purchase was made.",
              "", "Each DarkRP combination ran once with a reconnect. The test covers joining, spawning, movement "
              "and prop replication in a clean installation. Transactions, custom jobs, databases and Workshop packs "
              "were outside the test.", ""]
    for r in rows:
        a, b = r["sessions"]
        if r["mode"] == "darkrp":
            table.append(f"- {PAIRS[r['client'], r['server']]} joined DarkRP in {a['connect_s']:.2f} s "
                         f"and rejoined in {b['connect_s']:.2f} s.")
        if r["map_change"]:
            table.append(f"- {PAIRS[r['client'], r['server']]} went from gm_construct to gm_flatgrass. "
                         f"The client took {b['connect_s']:.2f} s from its first completion marker to the "
                         "second InitPostEntity. This includes the controller delay before changelevel.")
    all_sessions = [s for r in rows for s in r["sessions"]]
    table += ["", f"Clean process exits in {sum(r['clean_exit'] for r in rows)}/{len(rows)} pairs. "
              f"Detected errors in game logs: {sum(r['errors'] for r in rows)}. "
              f"Highest sampled server-side packet loss: {max(s['loss_pct'] for s in all_sessions):g}%.", "",
              "## Server traffic samples", "",
              "| Client + server | In, KB/s | Out, KB/s | Ping, ms | Loss, % |",
              "|---|---:|---:|---:|---:|", *rates, "",
              "These medians use the two Sandbox joins per trial. The game server's `stats` command reports "
              "the current aggregate rates about eight seconds after the player spawns. The fixture samples "
              "server-side ping and packet loss one second later. These are point observations on a single "
              "machine. They cannot establish bandwidth usage for remote players.", "",
              "## Shared CPU and measurement limits", "",
              "| Client + server | Client CPU, % | Server CPU, % | Host CPU, % |",
              "|---|---:|---:|---:|", *simultaneous, "",
              "These CPU values are duration-weighted means from consecutive host samples. They include "
              "loading, play "
              "and disconnect. Windows CPU accounting is coarse, so individual samples can read zero during "
              "light play. Each process uses 100% per logical processor. Host CPU uses 100% for the entire "
              "machine. Both processes compete for CPU and memory. These samples measure concurrent demand. "
              "They cannot isolate the penalty compared with running a remote client.", "",
              "- Dedicated Windows x64 public build 27128718. Game client App 4000, build 27128702. "
              "Private LAN on a local adapter, password protected, no public listing, Workshop disabled. "
              "Both processes ran in insecure mode for this isolated check. No extra client addons.",
              "- Windowed 1024 × 768, VSync off, 120 FPS cap including background. Client FPS counts Think "
              "calls after the first two seconds until approximately eleven seconds after InitPostEntity. "
              "Near the cap, higher render throughput is hard to detect.",
              "- The join clock starts at JoinServer in the menu. It ends at client InitPostEntity. It excludes "
              "process startup and does not measure the first displayed frame. A reconnect follows a two-second gap.",
              "- Server intervals span PlayerInitialSpawn to disconnect or map shutdown. They include waits, "
              "loading and scheduler jitter. The table reports the median of the per-session P99 values. "
              "Ping is a client sample near the end of each session. Loss is sampled on the server. "
              "No measured wire byte counts, choke or WAN comparison.",
              "- The fixture creates a crate on the server, waits for client replication and aims the physics "
              "gun and colour tool in Sandbox. It checks for a drop and a colour change on that same crate. "
              "After removal, the client confirms the old handle became invalid. Movement is measured on the server.",
              "", "[Sanitized observations](results/clients.json) · [All tests](../BENCHMARKS.md)", ""]
    (dest / "CLIENT_QA.md").write_text("\n".join(table), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("docs/results/clients.json"))
    parser.add_argument("--output", type=Path, default=Path("docs"))
    args = parser.parse_args()
    flat = json.loads(args.input.with_name("flat.json").read_text(encoding="utf-8"))
    report(json.loads(args.input.read_text(encoding="utf-8")), args.output, flat)
