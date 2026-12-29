"""Render dependency-free SVG charts from run.py summaries, with light and dark themes."""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
from html import escape
import json
from math import ceil, floor, isfinite, log10
from pathlib import Path
import re
from statistics import median

# title, unit, scale, measurement note
METRICS = {
    "thread_avg_ms": ("Game thread CPU time per tick", "ms", 1, "CPU time excludes sleep. Windows accounting is coarse."),
    "actual_hz": ("Observed tick rate", "Hz", 1, "Tick callbacks divided by elapsed time."),
    "interval_p99_ms": ("P99 tick interval", "ms", 1, "Wall clock, including wait time."),
    "thread_p99_ms": ("P99 game thread CPU time", "ms", 1, "Thread CPU clock, excluding sleep."),
    "tick_cycles_p99": ("P99 game thread cycles per tick", "M cycles", 1e-6, "Hardware counter. Frequency can change."),
    "bot_span_p99_ms": ("P99 bot movement window", "ms", 1, "First StartCommand to last FinishMove in a tick."),
    "thread_pct": ("Game thread CPU utilization", "%", 1, "100% equals one logical processor."),
    "rss_peak_mib": ("Peak sampled working set", "MiB", 1, "Process RSS sampled about four times per second."),
    "physics_avg_ms": ("Physics simulation time", "ms", 1, "Mean reported by physenv.GetLastSimulationTime."),
    "lua_work_avg_ms": ("Scripted GLua query workload", "ms", 1, "16 batches of proximity, class and player queries per tick."),
    "startup_s": ("Server startup", "s", 1, "Launch to InitPostEntity marker. Includes polling latency."),
    "map_change_s": ("Map change", "s", 1, "Change request to InitPostEntity on the destination map."),
    "load": ("Highest bot load passing the cadence check", "bots", 1, "Every trial at this count passed the cadence check."),
    "confirmed": ("Highest bot load passing the full check", "bots", 1, "Includes P99 thread CPU time. Five or more successful runs."),
    "connect_s": ("Local client connection time", "s", 1, "Same-PC client. See methodology for timing boundaries."),
    "request_avg_ms": ("Synchronous work per request", "ms", 1, "Call to return. Worker variants enqueue an owned snapshot."),
    "response_avg_ms": ("End-to-end response time", "ms", 1, "From call to result delivery, including tick scheduling."),
    "worker_avg_ms": ("Worker compute time", "ms", 1, "Native time running the job. Excludes enqueue and delivery."),
}
AFFINITY = {
    "thread_avg_ms": "Game thread CPU time by processor allocation",
    "actual_hz": "Tick rate by processor allocation",
    "interval_p99_ms": "P99 interval by processor allocation",
    "thread_p99_ms": "P99 thread CPU time by processor allocation",
    "tick_cycles_p99": "P99 cycles by processor allocation",
}
STYLE = """
text{font:15px "Segoe UI",Helvetica,Arial,sans-serif;fill:#1b2937}
.title{font-size:26px;font-weight:650}.note{font-size:14px}.value{font-weight:600}
.bg{fill:#ffffff;stroke:#ccd7e0}.grid{stroke:#dce4ec}.mute{fill:#506677}
.c0{color:#126aa2}.c1{color:#965409}.c2{color:#137d66}.c3{color:#8548ac}.c4{color:#a53154}
.frame{fill:none;stroke:currentColor;stroke-width:2.7;stroke-linecap:round;stroke-linejoin:round}
.dot{fill:currentColor;stroke:#ffffff;stroke-width:1.3}
@media(prefers-color-scheme:dark){
 text{fill:#f0f5fc}.mute{fill:#a9bbcd}.bg{fill:#101721;stroke:#304053}.grid{stroke:#304053}
 .c0{color:#7bcaff}.c1{color:#ffd08d}.c2{color:#73ebc9}.c3{color:#cfabff}.c4{color:#ff9c9c}
 .dot{stroke:#101721}
}
"""
NAMES = {"vanilla": "Vanilla", "holy": "HolyLib", "holylib": "HolyLib",
         "holy_nofs": "HolyLib (FS off)", "both_nofs": "Both (FS off)",
         "turbo": "SRCDS Turbo", "both": "Turbo + HolyLib"}


def short(number):
    return f"{number:.{max(0, min(5, 3 - floor(log10(abs(number)))))}f}".rstrip("0").rstrip(".") if 0 < abs(number) < 1000 else f"{number:g}"


def labels(variants):
    colors, used = {}, set()
    for variant in variants:
        token = variant.lower()
        if token == "vanilla":
            colors[variant] = 0
        elif token in ("holy", "holylib", "holy_nofs"):
            colors[variant] = 1
        elif token == "turbo":
            colors[variant] = 2
        if variant in colors:
            used.add(colors[variant])
    for variant in variants:
        if variant not in colors:
            choices = ([2, 3, 4, 0, 1] if "turbo" in variant.lower() else [3, 4, 0, 1, 2])
            colors[variant] = next(c for c in choices if c not in used)
            used.add(colors[variant])
    return colors


def draw(x, y, text, style="", anchor="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{style}" text-anchor="{anchor}">{escape(str(text))}</text>'


def point(x, y, color, title):
    description = f"<title>{escape(title)}</title>"
    if color == 1:
        shape = f'<path class="dot" d="M{x:.1f} {y-6:.1f}l6 6-6 6-6-6Z">{description}</path>'
    elif color == 2:
        shape = f'<rect class="dot" x="{x-5:.1f}" y="{y-5:.1f}" width="10" height="10" rx="1">{description}</rect>'
    else:
        shape = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.2" class="dot">{description}</circle>'
    return f'<g class="c{color}">{shape}</g>'


def chart(title, unit, note, conditions, values, axis, axis_labels, failed=0, repeats=True):
    """Sparse x values stay sparse. Points aggregate independent launches only."""
    if not values:
        return None
    names = sorted({variant for variant, x in values})
    if len(names) > 5:
        raise ValueError("Render at most five variants per chart")
    colors = labels(names)
    names.sort(key=colors.get)
    xs = sorted({x for variant, x in values})
    labels_by_name = {v: NAMES.get(v.lower(), v.replace("_", " ")) for v in names}
    maximum = max(max(series) for series in values.values())
    counts = [len(series) for series in values.values()]
    count = str(min(counts)) if min(counts) == max(counts) else f"{min(counts)}–{max(counts)}"
    summary = f"Median and range · n = {count} per point" if max(counts) > 1 else "One launch per point"
    if not repeats:
        summary = "Observed loads only"
    if failed:
        summary += f" · {failed} failed"
    if len(xs) == 1:
        if axis:
            conditions += f" · {axis_labels[xs[0]]} {axis.lower()}"
        height = 176 + 57 * len(names)
    else:
        height = 496 + 23 * len(names)
    info = [f"{labels_by_name[v]}, {axis_labels[x]}: {short(median(a))} {unit}" for (v, x), a in values.items()]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}" role="img" aria-labelledby="title desc">',
        f"<title id=\"title\">{escape(title)}</title><desc id=\"desc\">{escape(conditions + '. ' + '. '.join(info))}</desc>",
        f"<style>{STYLE}</style>", f'<rect x="1" y="1" width="958" height="{height-2}" rx="16" class="bg"/>',
        draw(34, 46, title, "title"), draw(924, 46, unit, "value mute", "end"),
        draw(34, 75, conditions, "mute"), draw(34, height - 24, note, "mute note"),
        draw(924, height - 24, summary, "mute note", "end"),
    ]
    if len(xs) == 1:
        for i, variant in enumerate(names):
            a = values[variant, xs[0]]
            y = 121 + i * 57
            length = lambda v: 232 + v / (maximum or 1) * 535
            color = colors[variant]
            parts += [draw(34, y + 5, labels_by_name[variant], "value"),
                      f'<path class="grid" d="M232 {y}H771" stroke-width="2"/>',
                      f'<g class="c{color}"><path d="M232 {y}H{length(median(a)):.1f}" stroke="currentColor" stroke-width="11" opacity=".5"/>',
                      f'<path class="frame" d="M{length(min(a)):.1f} {y}H{length(max(a)):.1f}"/></g>',
                      point(length(median(a)), y, color, f"{short(min(a))}–{short(max(a))} {unit}"),
                      draw(924, y + 5, f"{short(median(a))} {unit}", "value", "end")]
    else:
        width = 875.0
        left, right, top, bottom = 152, 890, 145, 355
        scale = 10 ** floor(log10((maximum or 1) / 4))
        step = next(m * scale for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if 4 * m * scale >= maximum)
        upper = step * 4
        px = lambda key: left + (right - left) * xs.index(key) / (len(xs) - 1)
        py = lambda value: bottom - (bottom - top) * value / upper
        for j in range(5):
            val, y = j * step, py(j * step)
            parts += [f'<path d="M{left} {y:.1f}H{right}" class="grid"/>', draw(left - 14, y + 5, short(val), "mute", "end")]
        for x in xs:
            parts.append(draw(px(x), bottom + 25, axis_labels[x], "mute", "middle"))
        parts.append(draw(34, bottom + 25, axis, "mute"))
        parts.append(f'<path class="grid" d="M34 396H924"/>')
        parts.append(draw(34, 420, "Median", "mute note"))
        parts.append(draw(924, 420, unit, "mute note", "end"))
        for i, variant in enumerate(names):
            color = colors[variant]
            x0 = 43 + i * min(210, width / len(names))
            parts += [point(x0, 108, color, variant), draw(x0 + 15, 113, labels_by_name[variant], "value")]
            y0 = 444 + i * 23
            parts.append(draw(34, y0, labels_by_name[variant], "note"))
            last = None
            for x in xs:
                a = values.get((variant, x))
                if not a:
                    parts.append(draw(px(x), y0, "–", "note mute", "middle"))
                    last = None
                    continue
                mid, low, high = median(a), min(a), max(a)
                parts.append(draw(px(x), y0, short(mid), "value note", "middle"))
                xx, yy = px(x), py(mid)
                if last:
                    parts.append(f'<path class="c{color} frame" d="M{last[0]:.1f} {last[1]:.1f}L{xx:.1f} {yy:.1f}"/>')
                parts += [f'<path class="c{color} frame" opacity=".58" d="M{xx:.1f} {py(high):.1f}V{py(low):.1f}"/>',
                          point(xx, yy, color, f"{labels_by_name[variant]} · {short(mid)} {unit} ({short(low)}–{short(high)})")]
                last = xx, yy
    return "\n".join(parts + ["</svg>\n"])


def load(paths):
    seen = set()
    for path in paths:
        if path.is_dir():
            path /= "summary.json"
        if path.resolve() in seen:
            raise ValueError(f"{path.name} was supplied more than once")
        seen.add(path.resolve())
        with (gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else path.open(encoding="utf-8-sig")) as f:
            rows = json.load(f)
        if not isinstance(rows, list):
            raise ValueError(f"{path.name} needs a JSON array")
        yield from rows


def cadence(rows, strict=False):
    by_case = defaultdict(list)
    for r in rows:
        by_case[r["variant"], r["bots"]].append(r)
    passed = {}
    for (variant, bots), trials in by_case.items():
        if bots == 0:
            continue
        if strict and (len(trials) < 5 or any(
                r["status"] != "ok" or "thread_p99_ms" not in r
                or r["thread_p99_ms"] > 1000 / r["target_hz"]
                or (r.get("turbo_version") and (r.get("queue_end") != 0 or r.get("dropped") != 0))
                or not r.get("shutdown_hook") for r in trials)):
            continue
        if all(r["status"] == "ok" and r["moving_bots"] == bots == r["active_bots"]
               and r["actual_hz"] >= .98 * r["target_hz"] and r["over_250ms"] == 0
               and r["clean_exit"] for r in trials):
            passed[variant, 0] = [max(bots, passed.get((variant, 0), [0])[0])]
    return passed


def render(rows, out, kind, cpu_names):
    successful = [r for r in rows if r["status"] == "ok"]
    if not successful:
        print(f"{kind}: no completed runs")
        return
    scaling = kind == "scaling"
    clients = kind == "clients"
    first = successful[0]
    constant = ["platform", "map", "mode"]
    if not clients:
        constant.extend(["scene", "warmup_s", "seed", "props", "target_hz", "change_map", "game_version",
                         "scenario_revision", "probe", "slots", "fixture_crc", "bots" if scaling else "cpus"])
    for field in constant:
        if any(r.get(field) != first.get(field) for r in successful):
            raise ValueError(f"{kind}: inconsistent {field}. Use separate charts per workload.")
    if not clients:
        for key in ("holy_version", "turbo_version"):
            if len({r[key] for r in successful if r.get(key)}) > 1:
                raise ValueError(f"{kind}: mixed {key}")
        if max(r["seconds"] for r in successful) - min(r["seconds"] for r in successful) > .8:
            raise ValueError("measurement lengths differ by more than 0.8 s")
    label = {"win32": "Windows", "linux": "Linux"}.get(first.get("platform"), "")
    parts = [label, first["mode"], first["map"]]
    if first.get("change_map"):
        parts[-1] += " → " + first["change_map"]
    if not clients:
        parts += [first["scene"], f"{round(first['seconds'])} s", f"{first['target_hz']:.2f} Hz target"]
        parts.append(f"{first['bots']} bots" if scaling else f"{len(first['cpus'])} logical CPUs")
        if first.get("props"):
            parts.append(f"{first['props']} props")
    conditions = " · ".join(p for p in parts if p)
    axis = "Logical CPUs" if scaling else ("Bots" if not clients else "")
    out.mkdir(exist_ok=True, parents=True)
    keys = ["connect_s"] if clients else AFFINITY if scaling else METRICS
    for metric in keys:
        title, unit, multiplier, note = METRICS[metric]
        values = defaultdict(list)
        axis_labels = {}
        is_load = metric in ("load", "confirmed")
        if is_load:
            if metric == "load" and len({r["bots"] for r in successful}) < 2:
                continue
            values = cadence(rows, strict=metric == "confirmed")
            axis_labels[0] = ""
        else:
            for r in successful:
                if metric not in r or not isfinite(r[metric]):
                    continue
                x = 0 if clients else r["bots"]
                if scaling:
                    x = len(r["cpus"]), tuple(sorted(r["cpus"]))
                    axis_labels[x] = cpu_names.get(x[1], str(x[0]))
                else:
                    axis_labels[x] = str(x)
                values[r["variant"], x].append(r[metric] * multiplier)
        if len(set(axis_labels.values())) != len(axis_labels):
            raise ValueError("different CPU masks share a size. Provide --cpu-label 0,2=P2 etc.")
        svg = chart(AFFINITY[metric] if scaling else title, unit, note, conditions, values,
                    "" if is_load else axis, axis_labels, len(rows) - len(successful), not is_load)
        if svg:
            file = out / (("scaling-" if scaling else "") + metric.replace("_", "-") + ".svg")
            file.write_text(svg, encoding="utf-8")
            print(file.name)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--cases", type=Path, nargs="+")
    ap.add_argument("--scaling", type=Path, nargs="+")
    ap.add_argument("--clients", type=Path, nargs="+")
    ap.add_argument("--cpu-label", metavar="0,2,4=P3", action="append", default=[])
    opt = ap.parse_args()
    labels = {}
    for value in opt.cpu_label:
        mask, _, name = value.partition("=")
        if not re.fullmatch(r"[a-zA-Z0-9+ -]{1,12}", name):
            ap.error("invalid CPU label")
        labels[tuple(sorted(map(int, mask.split(","))))] = name
    if not (opt.cases or opt.scaling or opt.clients):
        ap.error("specify at least one series")
    for kind in ("cases", "scaling", "clients"):
        paths = getattr(opt, kind)
        if paths:
            render(list(load(paths)), opt.out, kind, labels)


if __name__ == "__main__":
    main()
