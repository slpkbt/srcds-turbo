"""Check continuous-session counters and rebuild the one-minute timeline."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from charts import STYLE, draw


def timeline(minutes):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="444" viewBox="0 0 960 444" '
        'role="img" aria-labelledby="title desc">',
        '<title id="title">One hour with a game client and 16 bots</title>',
        '<desc id="desc">Per-minute P99 tick interval and server resident memory on Windows.</desc>',
        f"<style>{STYLE}</style>",
        '<rect x="1" y="1" width="958" height="442" rx="16" class="bg"/>',
        draw(32, 45, "One hour on gm_flatgrass", "title"),
        draw(928, 44, "Sandbox · Windows x64 · 16 bots + 1 client", "mute", "end"),
    ]
    for panel, (key, title, unit, color) in enumerate([
            ("p99", "P99 tick interval", "ms", 0), ("rss", "Median server RSS", "MiB", 2)]):
        values = [m[key] for m in minutes]
        y0 = 108 + panel * 162
        low = math.floor(min(values) - .5)
        high = math.ceil(max(values) + .5)
        svg += [draw(32, y0 - 22, title, "value"),
                draw(928, y0 - 22, f"{min(values):.2f} – {max(values):.2f} {unit}", "mute", "end")]
        for i in range(3):
            y = y0 + 50 * i
            val = high - (high-low) * i/2
            svg += [f'<path d="M92 {y}H922" class="grid"/>', draw(78, y + 5, f"{val:g}", "mute", "end")]
        points = []
        for i, val in enumerate(values, 1):
            x = 92 + 830*(i-1)/(len(values)-1)
            y = y0 + 100*(high-val)/(high-low)
            points.append(f"{x:.2f},{y:.2f}")
            if panel and (i == 1 or i % 10 == 0):
                svg.append(draw(x, 398, i, "mute", "middle"))
        svg.append(f'<g class="c{color}"><polyline points="{" ".join(points)}" class="frame"/></g>')
    svg += [draw(500, 426, "Minute of continuous load", "note mute", "middle"), "</svg>", ""]
    return "\n".join(svg)


def report(data, out):
    observations = data["samples"]
    host = [s for s in data["host"] if s.get("bots") == 16 and s.get("players") == 17]
    full, start, count = [], 0, 0
    for s in observations:
        dt = s["elapsed"] - start
        count += s["n"]
        if (s["ticks"] != count or abs(s["hz"] - s["n"]/dt) > .01
                or not 0 < s["p95"] <= s["p99"] <= s["max"]):
            raise ValueError("Inconsistent timing samples")
        if dt >= 59.9:
            values = [r["server_mib"] for r in host if start <= r["t"]-host[0]["t"] < s["elapsed"]]
            full.append(dict(s, rss=median(values)))
        start = s["elapsed"]
    if len(full) != 60 or start < 3600 or data["client_s"] < start or len(host) < 3000:
        raise ValueError("Expected a complete hour of continuous load")
    stats = observations[-1]
    if not data["traffic"] or not data["pings"]:
        raise ValueError("Missing traffic or ping observations")
    peak = max(s["server_mib"] for s in host)
    private = max(s["server_private_mib"] for s in host)
    first = median(s["rss"] for s in full[:5])
    last = median(s["rss"] for s in full[-5:])
    inbound, outbound = map(median, zip(*data["traffic"]))
    lines = [
        "# One continuous game session", "",
        "A real Windows game client running GMod Turbo 7.0.0 joined a dedicated SRCDS Turbo 1.0.0 server "
        "on the same machine. Both used the public game branch. Sandbox on gm_flatgrass, 32 slots, "
        "Balanced with two workers, PhysicsGuard in observe mode. The client ran at 1024 × 768 with a "
        "60 FPS cap. This is a stability check with one client. There is no comparison arm.", "",
        "![Minute-by-minute server timing and memory](assets/bench/soak/session.svg)", "",
        "| Observation | Result |", "|---|---:|",
        f"| Connected play after InitPostEntity | {data['client_s']:.1f} s |",
        f"| Time with controlled load | {start:.1f} s |",
        f"| Ticks / mean rate | {count:,} / {count/start:.3f} Hz |",
        f"| Slowest complete minute | {min(s['hz'] for s in full):.3f} Hz |",
        f"| Highest one-minute P99 interval | {max(s['p99'] for s in full):.3f} ms |",
        f"| Longest tick interval | {max(s['max'] for s in observations):.3f} ms |",
        "| Gaps over 50 / 100 / 250 ms | " + " / ".join(str(sum(s[k] for s in observations))
            for k in ("over50", "over100", "over250")) + " |",
        f"| Minimum bots / moving bots / props per complete minute | "
        f"{min(s['bots'] for s in full)} / {min(s['moved'] for s in full)} / {min(s['props'] for s in full)} |",
        f"| Jobs submitted / verified / fixture errors | {stats['submitted']} / {stats['finished']} / {stats['errors']} |",
        f"| Rejected jobs / snapshot write errors | {max(s['dropped'] for s in host)} / "
        f"{max(s['write_errors'] for s in host)} |",
        f"| Peak sampled RSS / private memory | {peak:.2f} / {private:.2f} MiB |",
        f"| Median RSS, first / last five minutes | {first:.2f} / {last:.2f} MiB |",
        f"| Client Think rate | {data['client_fps']:.2f} FPS |",
        f"| Median client ping / maximum sampled packet loss | {median(data['pings']):g} ms / "
        f"{max(s['loss'] for s in full):g}% |",
        f"| Median server rate in / out | {inbound:.2f} / {outbound:.2f} KB/s |", "",
        "## Procedure", "",
        "The session began with a physics gun pickup and release, a colour tool operation and a "
        "replicated removal. Nine seconds after joining, the fixture added 16 server bots and 12 metal "
        "drums. It applied small impulses once per second and prevented damage only to those fixtures. "
        "The client moved in a circle. Bots turned, moved and jumped. Each second, the fixture submitted "
        "a spatial query on the current bot positions and a known CRC-32 test vector. It checked counts, "
        "the presence of nearest indices and the checksum when the callbacks arrived.", "",
        "Each minute records actual Tick intervals with SysTime, including waits. Percentiles use nearest "
        "rank. The chart contains 60 complete windows. The last partial window contributes to totals. "
        "A moving bot changed position by more than two world units between at least two observations in "
        "the window. The host sampled memory about once per second, aligned to the first observation "
        "with 16 bots. The first and last five-minute values are medians of those per-minute medians. "
        "This duration cannot rule out slow leaks.", "",
        "The server printed the `stats` network rates at minute boundaries. The local adapter and the "
        "absence of remote clients limit the interpretation. The controlled client disconnected and both "
        "processes exited with code 0.", "",
        "[Numeric samples](results/soak.json) · [Host and methodology](../BENCHMARKS.md) · "
        "[Server fixture](../bench/README.md#one-hour-exercise-with-a-connected-client)", "",
    ]
    chart = out / "assets/bench/soak/session.svg"
    chart.parent.mkdir(parents=True, exist_ok=True)
    chart.write_bytes(timeline(full).encode())
    (out / "SOAK.md").write_bytes("\n".join(lines).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("docs/results/soak.json"))
    parser.add_argument("--output", type=Path, default=Path("docs"))
    arguments = parser.parse_args()
    report(json.loads(arguments.input.read_text(encoding="utf-8")), arguments.output)
