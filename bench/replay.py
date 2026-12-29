"""Rebuild the published benchmark reports offline and compare them with docs/."""
import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zlib


HERE = Path(__file__).resolve().parent
DOCS = HERE.parent / "docs"


@dataclass(frozen=True)
class Series:
    script: str
    source: str
    report: str
    args: tuple[str, ...] = ()
    exit_code: int = 0
    pairs: int | None = None


# The first density experiment intentionally retains one insufficient overlap.
# Require the exact observation as well as the exit code to distinguish it
# from a crashed generator or a different number of usable trials.
SERIES = {
    "main": Series("publish.py", ".", "MEASUREMENTS.md"),
    "density": Series("density.py", "density", "DENSITY.md", ("report",), exit_code=1, pairs=5),
    "density-42": Series("density.py", "density-42", "DENSITY_42.md", ("report", "--extended"), pairs=6),
    "guard": Series("guard_report.py", "guardcost", "GUARD_COST.md"),
    "client": Series("client_report.py", "clients.json", "CLIENT_QA.md"),
    "pool": Series("pool_report.py", "pool.csv", "POOL.md"),
    "soak": Series("soak_report.py", "soak.json", "SOAK.md"),
    "win3": Series("windows_three.py", "win3", "WINDOWS_THREE.md"),
    "timer": Series("windows_three.py", "timer", "TIMER.md", ("--timer",)),
    "timer-repeat": Series("windows_three.py", "timer-repeat", "TIMER_REPEAT.md", ("--timer", "--confirmation")),
}


def content(path):
    data = path.read_bytes()
    # Gzip headers and compression choices vary across Python/zlib versions.
    return gzip.decompress(data) if path.suffix == ".gz" else data


def replay(name, output):
    job = SERIES[name]
    source = DOCS / "results" / job.source
    if not source.exists():
        raise ValueError(f"missing input {source.relative_to(DOCS)}")
    command = [sys.executable, "-B", "-S", HERE / job.script, *job.args,
               "--input", source, "--output", output]
    run = subprocess.run(command, stdout=subprocess.PIPE, text=True)
    if run.stdout:
        print(run.stdout.rstrip())
    if run.returncode != job.exit_code:
        raise ValueError(f"expected exit {job.exit_code}, received {run.returncode}")
    if job.pairs is not None and run.stdout.strip() != f"{job.pairs}/6 pairs with comparable windows":
        raise ValueError("unexpected number of comparable pairs")
    if not (output / job.report).is_file():
        raise ValueError(f"generator did not produce {job.report}")

    generated = sorted(p.relative_to(output) for p in output.rglob("*") if p.is_file())
    errors = []
    for path in generated:
        if not (DOCS / path).is_file():
            errors.append(f"missing docs/{path.as_posix()}")
        elif content(output / path) != content(DOCS / path):
            errors.append(f"changed docs/{path.as_posix()}")
    if errors:
        raise ValueError("\n".join(errors))
    return len(generated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", choices=SERIES, help="Check selected series (default: all)")
    names = dict.fromkeys(parser.parse_args().only or SERIES)
    failures = total = 0
    with TemporaryDirectory(prefix="srcds-replay-") as tmp:
        for name in names:
            print(f"[{name}]", flush=True)
            try:
                count = replay(name, Path(tmp) / name)
            except (OSError, EOFError, zlib.error, ValueError) as error:
                print(f"[{name}] {error}", file=sys.stderr, flush=True)
                failures += 1
            else:
                print(f"{count} files matched")
                total += count
    print(f"{len(names) - failures}/{len(names)} series verified, {total} matching files")
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main())
