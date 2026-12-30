"""Replay exploratory comparisons from an extracted experiment archive."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
from statistics import fmean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pairs import analyse
from evidence import verify

SCENES = ("sandbox", "darkrp", "mixed")
ARMS = ("vanilla", "turbo_direct")
FIELDS = ("thread_avg_ms", "thread_p50_ms", "thread_p95_ms", "thread_p99_ms", "thread_p999_ms",
          "thread_max_ms", "actual_hz", "rss_peak_mib", "process_pct", "thread_over_budget",
          "interval_p99_ms", "interval_p999_ms", "interval_over_1_5x", "commands_total")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def measure(scene, series="direct_1"):
    roots = sorted(p for p in Path(".").glob(series + "_" + scene + "_*") if p.is_dir())
    result = analyse(roots, *ARMS, scene)
    series = {arm: [] for arm in ARMS}
    used = set()
    for kind in ("pairs", "invalid"):
        for pair in result[kind]:
            pair["paths"] = [Path(name).as_posix() for name in pair["paths"]]
    for pair in result["pairs"]:
        require(pair["seed"] not in used, "repeated valid seed")
        used.add(pair["seed"])
        for name in pair["paths"]:
            folder = Path(name)
            row = json.loads((folder / "row.json").read_text(encoding="utf8"))
            with (folder / "launch.csv").open(encoding="utf8", newline="") as f:
                samples = [float(t["thread_ms"]) for t in csv.DictReader(f)]
            require(len(samples) == row["steps"], name + " count")
            require(round(fmean(samples),6) == row["thread_avg_ms"], name + " CPU")
            require(row["bots"] == {"mixed":64,"darkrp":96,"sandbox":128}[scene],name)
            if row["arm"] == ARMS[1]:
                require((folder/"direct_enabled.txt").read_text().strip()=="true",name+" inactive")
                lines = (folder/"active.log").read_text(encoding="utf8").splitlines()
                required = ["[Direct] Live sphere\ttrue","[Movement]\tactive","[Activity]\tactive"]
                if series == "direct_2":
                    required.extend(["[Animation]\tactive", "[Arity]\t" +
                                     ("g_DarkRPOldHookCall" if scene=="darkrp" else "Call")])
                require(all(x in lines for x in required), name+" incomplete installation")
            series[row["arm"]].append(row)
    require(used, scene+" has no eligible pairs")
    result["means"] = {arm:{k:round(fmean(x[k] for x in rows),6) for k in FIELDS
                            if all(k in x for x in rows)} for arm,rows in series.items()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    os.chdir(args.directory)
    lines = Path("SHA256SUMS").read_text(encoding="utf8").splitlines()
    require(lines,"no digests")
    listed = set()
    for line in lines:
        expected,name = line.split("  ",1)
        require(name not in listed, "duplicate manifest entry")
        listed.add(name)
        path = Path(name)
        require(path.resolve().is_relative_to(Path.cwd()),"invalid manifest path")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected,name)
    inputs = {p.as_posix() for p in Path(".").rglob("*") if p.is_file()}
    require(listed | {"SHA256SUMS"} == inputs, "incomplete or modified archive")
    print(len(lines),"verified hashes")
    verify(Path.cwd())
    for series, filename in [("direct_1","results"),("direct_2","dispatch")]:
        reports = json.loads(Path("support",filename+".json").read_text(encoding="utf8"))
        for scene in SCENES:
            report = measure(scene, series)
            require(report == reports[scene], scene + " changed")
            print(series,scene,report["valid_pairs"],report["invalid_pairs"],report["speedup"],report["ci95"])


if __name__=="__main__":
    main()
