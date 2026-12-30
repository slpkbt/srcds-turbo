"""Verify an extracted Linux simulation lab bundle and recompute all complete pairs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import pairs

SCENES = ("sandbox", "darkrp", "mixed")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(filename):
    return hashlib.sha256(filename.read_bytes()).hexdigest()


def verify(root):
    manifest = (root / "SHA256SUMS").read_text(encoding="utf8").splitlines()
    checked = set()
    for line in manifest:
        expected, name = line.split("  ", 1)
        path = (root / name).resolve()
        require(path.is_relative_to(root) and path not in checked, name)
        require(path.is_file() and digest(path) == expected, f"Bad hash for {name}")
        checked.add(path)
    actual = {p.resolve() for p in root.rglob("*") if p.is_file()}
    require(checked and checked == actual - {root / "SHA256SUMS"}, "Archive file list differs")
    return len(checked)


def measure(root):
    result = {}
    for scene in SCENES:
        series = sorted(root.glob(f"sim11_compare_{scene}_*"))
        require(bool(series), f"Missing {scene} series")
        report = pairs.analyse(series, "vanilla", "turbo_sim", scene)
        require(report["valid_pairs"] >= 2, f"Too few usable comparisons for {scene}")
        for item in report["pairs"]:
            arm = Path(item["paths"][item["order"].index("turbo_sim")])
            log = (arm / "active.log").read_text(encoding="utf8").splitlines()
            for marker in ("Activity", "Movement", "Post"):
                require(f"[{marker}]\tactive" in log, f"{marker} inactive in {arm.name}")
        result[scene] = {k: report[k] for k in ("a_mean_ms", "b_mean_ms", "valid_pairs",
                                               "invalid_pairs", "speedup", "ci95")}
        result[scene]["package"] = report["configuration"]["turbo_sim.package_sha256"]
    require(len({v["package"] for v in result.values()}) == 1, "Mixed candidates")
    return result


def diagnostic(root, group, count=3, selection=None, excluded=()):
    folders = sorted((root / ("sim11_" + group)).glob("*/row.json"))
    require(len(folders) == count, f"Unexpected trials in {group}")
    output = {}
    for row in folders:
        sample = json.loads(row.read_bytes())
        if int(row.parent.name.split("-")[0]) in excluded:
            require(sample["status"] == "invalid_activity" and sample["moving_bots"] < sample["bots"], str(row))
            continue
        if selection is not None and str(sample["selection"]) != str(selection):
            continue
        require(sample["status"] == "ok" and sample["moving_bots"] == sample["bots"], str(row))
        log = (row.parent / "active.log").read_text(encoding="utf8")
        lines = [s[6:] for s in log.splitlines() if s.startswith("[Sim]\t{")]
        require(len(lines) == 1, str(row))
        output[sample["scene"]] = json.loads(lines[0])
    require(set(output) == set(SCENES), group)
    return output


def extended(root):
    results = []
    for group, count in (("long1", 3), ("long2", 6), ("long3", 4), ("long4", 5), ("long5", 4), ("long6", 5), ("long7", 2), ("long8", 5)):
        rows = sorted((root / ("sim11_" + group)).glob("*/row.json"))
        require(len(rows) == count, group)
        for path in rows:
            row = json.loads(path.read_bytes())
            log = (path.parent / "active.log").read_text(encoding="utf8")
            lines = [s[6:] for s in log.splitlines() if s.startswith("[Sim]\t{")]
            require(len(lines) == 1, str(path))
            metrics = json.loads(lines[0])
            require(metrics["frames"] == 600 and metrics["infer"] == int(row["selection"]), group)
            require(metrics["seen"] == metrics["compared"] == row["bots"] * 600, str(path))
            require(metrics["invalid"] == metrics["lost"] == 0, str(path))
            require(row["status"] in ("ok", "invalid_activity"), str(path))
            require((row["moving_bots"] == row["bots"]) == (row["status"] == "ok"), str(path))
            item = {k: metrics[k] for k in ("infer", "compared", "matched", "tolerant", "maxPos",
                                            "maxVel", "position", "velocity", "wish", "full", "cpu")}
            item.update(scene=row["scene"], seed=row["seed"], status=row["status"])
            results.append(item)
    return results


def diagnostics(root):
    windows = diagnostic(root, "zones3")
    rays = diagnostic(root, "raycount")
    references = diagnostic(root, "shadow3")
    independent = diagnostic(root, "shadow4", 4)
    ground = diagnostic(root, "ground1")
    retried = diagnostic(root, "retry1")
    command = diagnostic(root, "command1", 4)
    hulls = diagnostic(root, "box1", 6, 7)
    native = diagnostic(root, "box1", 6, 8)
    reclassified = diagnostic(root, "box4", 5, 12, (5,))
    for scene, n in zip(SCENES, (128, 96, 64)):
        shape = hulls[scene]
        require(shape["comparisons"] == shape["sweeps"] == references[scene]["sweeps"], scene)
        require(shape["different"] == shape["normals"] == shape["failed"] == 0, scene)
        require(shape["worldNative"] == shape["worldRef"] > 0, scene)
        require(command[scene]["bad"] == n*64 and command[scene]["direct"], scene)
        require(retried[scene]["ground"]["wrongAfter"] == 0, scene)
        require(native[scene]["matched"] == independent[scene]["matched"], scene)
        z = windows[scene]
        require(z["ticks"] == 300 and z["removed"] == 1, scene)
        for part, calls in (("physics", 300), ("movement", 300*n)):
            region = z[part]
            require(region["calls"] == calls and region["errors"] == region["pending"] == 0, scene)
        for result in (references[scene], independent[scene]):
            require(result["compared"] == result["inputs"] == n*64, scene)
            require(result["invalid"] == result["lost"] == result["failed"] == 0, scene)
        require(independent[scene]["infer"] == 5 and references[scene]["infer"] == 4, scene)
    return {
        "extended": extended(root),
        "movement_plus_physics": [(z["movement"]["cpu_us"] + z["physics"]["cpu_us"]) /
                                  z["thread_us"] for z in (windows[s] for s in SCENES)],
        "traces": [rays[s]["rays"]["total"] for s in SCENES],
        "duplicate_geometry": [rays[s]["rays"]["duplicates"] for s in SCENES],
        "ground_mismatches": [ground[s]["ground"]["wrong"] for s in SCENES],
        "matched": [references[s]["matched"] for s in SCENES],
        "matched_independent": [independent[s]["matched"] for s in SCENES],
        "solver_ms": [independent[s]["cpu"] / 64000 for s in SCENES],
        "box_sweeps": [hulls[s]["comparisons"] for s in SCENES],
        "box_ms": [native[s]["cpu"] / 64000 for s in SCENES],
        "ground_recheck_matches": [reclassified[s]["matched"] for s in SCENES],
        "ground_recheck_max_pos": [reclassified[s]["maxPos"] for s in SCENES],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted", type=Path)
    root = parser.parse_args().extracted.resolve()
    hashes = verify(root)
    counts = Counter(json.loads(path.read_bytes())["status"] for path in root.glob("sim11_*/*/row.json"))
    data = dict(pairs=measure(root), diagnostics=diagnostics(root), statuses=dict(counts))
    require(data == json.loads((root / "summary.json").read_bytes()), "Recomputed values differ")
    print(json.dumps(dict(hashes=hashes, **data), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
