"""Recompute the separate PhysicsGuard observation-cost experiment."""
from pathlib import Path
from statistics import median
import argparse

from publish import Case, collect, spread

NAMES = {"vanilla": "Vanilla", "turbo": "Balanced, observe", "turbo_noguard": "Balanced, off"}
CASE = Case((32,), 12, 4, 5, "physics", tuple(NAMES))


def generate(source, dest):
    rows, files = collect(source, CASE)
    out = [
        "# How much does observing physics cost?", "",
        "The three-run physics comparison raised a question about the cost of the observer. "
        "This separate follow-up holds the launch options fixed and changes **one** setting between "
        "the two Turbo copies. Both run Balanced with two workers. One sets `guard` to `off`. "
        "Neither applies damping. A separate Vanilla server runs the same scenario.", "",
        "Sandbox on gm_construct, 32 bots, 48 movable drum fixtures, 4 s warm-up and 12 s sampled per "
        "launch. Five launches per setting with rotating start order. [Host details](../BENCHMARKS.md).", "",
        "Each timing shows the median followed by the observed range in milliseconds.", "",
        "| Setup | Finished | Mean CPU | P99 CPU | Physics | Fewest moving bots |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    valid = {}
    for variant, label in NAMES.items():
        trials = [r for r in rows if r["variant"] == variant and r["status"] == "ok"]
        valid[variant] = trials
        cells = [spread([r[k] for r in trials], 4)
                 for k in ("thread_avg_ms", "thread_p99_ms", "physics_avg_ms")]
        moved = min((r["moving_bots"] for r in trials), default="—")
        out.append(f"| {label} | {len(trials)}/5 | " + " | ".join(cells) + f" | {moved} |")
    if all(len(v) == 5 for v in valid.values()):
        differences = [a["thread_avg_ms"] - b["thread_avg_ms"]
                       for a, b in zip(valid["turbo"], valid["turbo_noguard"])]
        out += ["", f"Within each round, subtracting off from observe gave a median difference of "
                f"**{1000 * median(differences):+.1f} µs per tick**, with a range of "
                f"{1000 * min(differences):+.1f} to {1000 * max(differences):+.1f} µs. "
                "Positive means the observer run took more thread time. Each trial is a separate simulation. "
                "These differences also include scheduler, physics and bot variation."]
    out += ["", "## Reproduce", "",
            "Use [the common harness](../bench/README.md) with a separate copy of the Turbo installation "
            "for the disabled guard. Change only `guard` from `observe` to `off` in that copy's JSON. "
            "Verify the guard states using the console or telemetry before comparing.", "",
            "```sh",
            "python3 bench/run.py --server vanilla=lab/vanilla --server turbo=lab/turbo "
            "--server turbo_noguard=lab/off --probe gmsv_sstprobe_linux64.dll --out results/guardcost "
            "--scene physics --bots 32 --warmup 4 --seconds 12 --repeat 5 --continue-on-error",
            "python3 bench/guard_report.py --input results/guardcost --output rebuilt",
            "```", "",
            "[Run index](results/guardcost/summary.json) · [Traces](results/guardcost/) · "
            "[PhysicsGuard design and limits](PHYSICS.md)", ""]
    folder = dest / "results/guardcost"
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
    (dest / "GUARD_COST.md").write_bytes("\n".join(out).encode("utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    generate(args.input, args.output)
