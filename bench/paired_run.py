"""Run exploratory paired trials on two disposable, offline Linux SRCDS roots."""
from copy import copy
from hashlib import sha256
import json
import shutil
import sys
import time

import run


def parse(arguments=None):
    argv = sys.argv[1:] if arguments is None else arguments
    opt = run.parse([*argv, "--equal-steps"])
    if not sys.platform.startswith("linux"):
        raise SystemExit("paired_run supports Linux SRCDS builds")
    if opt.scheduler:
        raise SystemExit("Use run.py for separate scheduler diagnostics")
    if len(opt.server) != 2 or opt.server[0][1] == opt.server[1][1]:
        raise SystemExit("provide exactly two --server labels with distinct roots")
    if not opt.probe or len(opt.bots) != 1 or not opt.bots[0]:
        raise SystemExit("provide a neutral --probe and one positive --bots count")
    if opt.change_map or opt.scene not in ("game", "mixed") or (opt.scene == "mixed" and opt.mode != "sandbox"):
        raise SystemExit("use game with sandbox or darkrp, or mixed with sandbox, without --change-map")
    for label, _ in opt.server:
        if label != label.lower() or label.startswith(("turbo","both")) != (
                "turbo" in label or label in ("both","both_nofs")):
            raise SystemExit("use lowercase labels, prefix Turbo labels with turbo or use both/both_nofs")
    return opt


def console_mark(path):
    if not path.exists():
        return None
    with path.open("rb") as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - 1024))
        return path.stat().st_ino, size, f.read()


def console_delta(path, mark):
    # -condebug normally appends. Detect a replaced or truncated log, including
    # a new log that has already grown past the previous end of file.
    with path.open("rb") as f:
        if mark and path.stat().st_ino == mark[0]:
            _, size, tail = mark
            f.seek(size - len(tail))
            if f.read(len(tail)) != tail:
                f.seek(0)
        return f.read()


def package(game):
    files = sorted((game / "addons/srcds_turbo").rglob("*.lua"))
    if not files:
        raise ValueError("missing_turbo_addon")
    native = game / "lua/bin/gmsv_srcds_turbo_linux64.dll"
    return b"".join(sha256(p.read_bytes()).digest() for p in [native, *files])


def record_config(path, out, prefix, row):
    data = path.read_bytes()
    (out / "config.json").write_bytes(data)
    digest = sha256(data)
    row["config_sha256"] = digest.hexdigest()
    row["package_sha256"] = sha256(prefix + digest.digest()).hexdigest()
    if not isinstance(json.loads(data), dict):
        raise ValueError("invalid_turbo_config")


def trial(opt, label, root, rep, scene):
    out, game = opt.out, root / "garrysmod"
    console, config = game / "console.log", game / "data/srcds_turbo/config.json"
    row = dict(id="launch", scope="exploratory", round=rep, arm=label, variant=label, scene=scene,
               mode=opt.mode, map=opt.map, cpus=opt.cpus, bots=opt.bots[0], seconds_plan=opt.seconds,
               warmup=opt.warmup, seed=opt.seed, profile_hash=sha256(opt.scenario.encode()).hexdigest()[:16],
               status="interrupted")
    started = None
    try:
        row["binary_sha256"] = sha256((root / opt.exe).read_bytes()).hexdigest()
        row["probe_sha256"] = sha256(opt.probe.read_bytes()).hexdigest()
        turbo = label.startswith(("turbo", "both"))
        if turbo:
            prefix = package(game)
            row["config_generated"] = not config.exists()
            if not row["config_generated"]:
                record_config(config, out, prefix, row)
        mark = console_mark(console)
        started = time.time_ns()
        run.run(opt, root, row)
        row["status"] = ("ok" if row["bots"] == row["live_bots"] == row["active_bots"] == row["moving_bots"]
                         else "invalid_activity")
    except Exception as exc:
        row.update(status="failed", error=f"{type(exc).__name__}: {exc}"[:240])
    finally:
        if started is not None:
            try:
                delta = console_delta(console, mark)
                (out / "console.txt").write_bytes(delta)
                if not delta:
                    raise ValueError("empty_console_delta")
                row["lua_errors"] = delta.count(b"[ERROR]") + delta.count(b"Lua Error:")
                if row["lua_errors"] and row["status"] == "ok":
                    row["status"] = "invalid_lua"
                if turbo:
                    if row["config_generated"]:
                        record_config(config, out, prefix, row)
                    elif sha256(config.read_bytes()).hexdigest() != row["config_sha256"]:
                        raise ValueError("turbo_config_changed")
                    stats = config.with_name("stats.json")
                    if stats.is_file() and stats.stat().st_mtime_ns >= started:
                        shutil.copyfile(stats, out / "turbo.json")
            except (OSError, ValueError) as exc:
                row["capture_error"] = f"{type(exc).__name__}: {exc}"[:240]
                row.setdefault("error", row["capture_error"])
                row["status"] = "failed"
        run.save(out / "row.json", row)
    return row


def main(arguments=None):
    opt = parse(arguments)
    opt.out.mkdir(parents=True, exist_ok=True)
    scene = opt.mode if opt.scene == "game" else opt.scene
    failed = False
    for number, (rep, _, label, root) in enumerate(run.sequence(opt), 1):
        current = copy(opt)
        current.seed = (opt.seed + 2119 * (rep - 1)) % 2**31
        current.out = opt.out / f"{number:03d}-{label}-{scene}"
        current.out.mkdir()
        print(f"{current.out.name} seed={current.seed}", flush=True)
        row = trial(current, label, root, rep, scene)
        print(row["status"], row.get("error", ""), flush=True)
        if row["status"] != "ok":
            failed = True
            if not opt.continue_on_error:
                break
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
