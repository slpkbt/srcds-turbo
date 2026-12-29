"""Plan or run the published Linux game-server experiments in disposable trees."""
import argparse
from pathlib import Path
import shlex
import subprocess
import sys

from publish import CASES

HERE = Path(__file__).resolve().parent
TREES = {"vanilla": "vanilla", "holy_nofs": "holy", "turbo": "turbo",
         "turbo_safe": "safe", "both_nofs": "both"}


def commands(root, probe, out):
    for name, case in CASES.items():
        args = [sys.executable, "-B", str(HERE / "run.py"),
                "--probe", str(probe), "--out", str(out / name),
                "--startup-timeout", "40", "--continue-on-error"]
        for label in case.variants:
            args += ["--server", f"{label}={root / TREES[label]}"]
        args += ["--scene", case.scene, "--mode", case.mode,
                 "--bots", ",".join(map(str, case.bots)),
                 "--seconds", str(case.seconds), "--warmup", str(case.warmup),
                 "--repeat", str(case.repeat), "--cpus", ",".join(map(str, range(case.cpus)))]
        if case.change:
            args += ["--change-map", case.change]
        yield name, args


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, required=True, help="Parent directory of five disposable installs")
    parser.add_argument("--out", type=Path, required=True, help="New result directory")
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--execute", action="store_true", help="Launch local SRCDS processes")
    args = parser.parse_args()
    if args.execute:
        if sys.platform != "linux":
            parser.error("The release suite targets Linux. For individual runs use run.py.")
        if args.out.exists() or not args.probe.is_file():
            parser.error("Use a fresh output path and an existing probe.")
        roots = [(args.lab / tree).resolve() for tree in TREES.values()]
        if len(set(roots)) != len(roots) or not all((root / "garrysmod").is_dir() for root in roots):
            parser.error("Prepare five separate installations before running the suite.")
    failed = []
    for name, command in commands(args.lab, args.probe, args.out):
        print(shlex.join(command), flush=True)
        if args.execute and subprocess.run(command, check=False).returncode:
            failed.append(name)
    if failed:
        print("Inspect these groups before analysis:", ", ".join(failed), file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
