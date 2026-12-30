"""Check the extracted b93f176 trace bundle and recompute the exploratory ratios."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
from statistics import fmean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pairs import analyse, estimates


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_scene(scene):
    report = json.loads(Path(f"support/metrics_{scene}.json").read_text(encoding="utf-8"))
    roots = [Path(f"repeat5_{scene}"), *sorted(Path(".").glob(f"retry5_{scene}*"))]
    actual = analyse(roots, "vanilla", "turbo_c", scene)
    # The stored launch paths use Linux separators even when checking on Windows.
    for row in [*actual["invalid"], *actual["pairs"]]:
        row["paths"] = [Path(x).as_posix() for x in row["paths"]]
    for key in ("configuration", "bootstrap_seed", "resamples", "invalid", "invalid_pairs"):
        require(actual[key] == report[key], f"{scene} mismatch in {key}")
    valid = actual["pairs"]
    if scene == "sandbox":
        # Host activity overlapped the first two pairs. The replacements must
        # have identical order and seeds. Keep all four excluded arms on disk.
        require(len(valid) == 5 and valid[:2] == report["not_used"], "unexpected exclusions")
        for first, replacement in zip(valid[:2], valid[3:]):
            for key in ("seed", "order", "work"):
                require(first[key] == replacement[key], f"replacement differs in {key}")
        valid = valid[3:] + valid[2:3]
    require(valid == report["pairs"] and len(valid) == report["valid_pairs"], scene)
    require(len(set(p["seed"] for p in valid)) == len(valid), f"duplicate seed in {scene}")
    for pair in valid:
        for folder in map(Path, pair["paths"]):
            row = json.loads((folder / "row.json").read_text(encoding="utf-8"))
            with (folder / "launch.csv").open(newline="", encoding="utf-8") as f:
                samples = [float(t["thread_ms"]) for t in csv.DictReader(f)]
            require(len(samples) == row["steps"], f"sample count mismatch in {folder}")
            require(round(fmean(samples), 6) == row["thread_avg_ms"], f"CPU mismatch in {folder}")
    metrics = estimates([(p["a_ms"], p["b_ms"]) for p in valid], actual["bootstrap_seed"])
    for key, value in metrics.items():
        require(report[key] == value, f"{scene} mismatch in {key}")
    print(scene, len(valid), "valid pairs,", len(actual["invalid"]), "invalid pairs,", metrics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    os.chdir(args.directory)
    entries = Path("SHA256SUMS").read_text(encoding="utf-8").splitlines()
    require(entries, "missing checksums")
    for record in entries:
        expected, filename = record.split("  ", 1)
        path = Path(filename)
        require(path.resolve().is_relative_to(Path.cwd()), "unexpected file path")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, filename)
    print(len(entries), "digests verified")
    for scene in ("sandbox", "darkrp", "mixed"):
        check_scene(scene)


if __name__ == "__main__":
    main()
