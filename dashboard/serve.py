"""Optional read-only monitor. Run with --root pointing to the SRCDS install."""
import argparse
import json
import math
import os
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import psutil
except ImportError:
    psutil = None

HERE = Path(__file__).resolve().parent
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/locale.js": ("locale.js", "text/javascript; charset=utf-8"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
COLUMNS = ("variant", "mode", "scene", "map", "bots", "moving_bots", "round", "cpus", "status",
           "target_hz", "actual_hz", "interval_avg_ms", "interval_p99_ms",
           "interval_p95_ms", "thread_avg_ms", "process_pct", "rss_peak_mib",
           "startup_s", "seconds", "interval_p999_ms", "interval_max_ms", "thread_pct",
           "over_50ms", "over_100ms", "over_250ms")


def number(value):
    return type(value) in (int, float) and abs(value) < 1e100 and math.isfinite(value)


def read_json(path, limit):
    """Read one bounded snapshot. A partial write is retried on the next poll."""
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError
    with path.open("rb") as handle:
        stamp = os.fstat(handle.fileno()).st_mtime_ns
        data = handle.read(limit + 1)
        if len(data) > limit or stamp != os.fstat(handle.fileno()).st_mtime_ns:
            raise ValueError
    return stamp, json.loads(data.decode("utf-8-sig"))


def benchmarks(path):
    if not path:
        return {"state": "none"}
    try:
        _, rows = read_json(path, 16 * 1024 * 1024)
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("variant"), str)
            or row.get("status") not in ("ok", "error") for row in rows
        ):
            raise ValueError
        items = [{key: row[key] for key in COLUMNS if key in row} for row in rows]
        result = {"state": "ok", "rows": items}
        json.dumps(result, allow_nan=False)
        return result
    except (OSError, ValueError, RecursionError):
        return {"state": "invalid"}


class Monitor:
    def __init__(self, root):
        self.path = root / "garrysmod/data/srcds_turbo/stats.json"
        self.history = deque(maxlen=901)
        self.recent = None
        self.stamp = None
        self.proc = None
        self.session = None
        self.cpu_ready = False
        self.value = b'{"state":"loading"}'

    def resources(self, now):
        if not psutil:
            return None
        info = {}
        try:
            cores = psutil.cpu_percent(percpu=True)
            if self.cpu_ready:
                info["cores"] = cores
            self.cpu_ready = True
        except (psutil.Error, OSError):
            self.cpu_ready = False
        pid = self.recent.get("pid")
        if not number(pid) or not 0 < pid < 2 ** 31 or int(pid) != pid:
            return info
        try:
            if self.proc is None or self.proc.pid != pid or not self.proc.is_running():
                self.proc = psutil.Process(int(pid))
                if not self.proc.name().lower().startswith("srcds") or self.proc.create_time() > now + 1:
                    self.proc = None
                    return info
                self.proc.cpu_percent()
            else:
                info["cpu"] = self.proc.cpu_percent()
            info["rss"] = self.proc.memory_info().rss / (1024 * 1024)
        except (psutil.Error, OSError, ValueError):
            self.proc = None
        return info

    def sample(self):
        try:
            stamp, data = read_json(self.path, 512 * 1024)
            if not isinstance(data, dict) or not number(data.get("tickrate")):
                raise ValueError
            json.dumps(data, allow_nan=False)
            state = "live" if -2 <= time.time() - stamp / 1e9 < 8 else "stale"
            if stamp != self.stamp:
                session = tuple(data.get(k) for k in ("pid", "map", "mode", "timing", "version", "target"))
                sequence = data.get("sequence")
                previous = (self.recent or {}).get("sequence")
                restarted = number(sequence) and number(previous) and sequence < previous
                if self.session != session or restarted or (self.stamp and stamp < self.stamp):
                    self.history.clear()
                    self.session = session
                    self.proc = None
                self.stamp, self.recent = stamp, data
                point = [stamp // 1_000_000]
                for key in ("avg_ms", "p95_ms", "p99_ms", "tickrate", "interval_ms", "samples"):
                    point.append(data.get(key) if number(data.get(key)) else None)
                self.history.append(point)
        except FileNotFoundError:
            state = "missing"
        except (OSError, ValueError, RecursionError):
            state = "invalid"
        if state != "live":
            self.proc = None
            self.cpu_ready = False
        resources = self.resources(self.stamp / 1e9) if state == "live" else None
        self.value = json.dumps({
            "state": state, "stats": self.recent, "history": list(self.history),
            "resources": resources, "psutil": bool(psutil)
        }, allow_nan=False, separators=(",", ":")).encode()

    def run(self, stop):
        while not stop.is_set():
            self.sample()
            stop.wait(1)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        host = self.headers.get("Host", "")
        port = self.server.server_port
        suffix = "" if port == 80 else f":{port}"
        if host not in {"127.0.0.1" + suffix, "localhost" + suffix}:
            return self.send_error(403)
        if self.path == "/snapshot":
            payload = self.server.monitor.value
            mime = "application/json"
        elif self.path == "/results":
            payload = json.dumps(benchmarks(self.server.bench)).encode()
            mime = "application/json"
        elif self.path in FILES:
            name, mime = FILES[self.path]
            payload = (HERE / name).read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Directory containing garrysmod")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bench", type=Path, help="Optional bench/run.py summary.json")
    args = parser.parse_args()
    if not (args.root / "garrysmod").is_dir():
        parser.error("--root must contain a garrysmod directory")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    stop = threading.Event()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.monitor = Monitor(args.root)
        server.bench = args.bench
        worker = threading.Thread(target=server.monitor.run, args=(stop,), daemon=True)
        worker.start()
        print(f"SRCDS Turbo   http://127.0.0.1:{args.port}/   Ctrl+C", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            worker.join(timeout=2)


if __name__ == "__main__":
    main()
