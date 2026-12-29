"""Offline release-report tests. All fabricated samples stay in temporary directories."""
import contextlib
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import re
import tempfile
import unittest
from xml.etree import ElementTree

import publish as p


def record(directory, case, launch, cost=1):
    """Build a deterministic test trace with a 1% CPU tail."""
    row = dict(launch, status="ok", clean_exit=True, quit_delivered=True, exit_code=0,
               shutdown_hook=True, holy_version="0.8" if launch["variant"] == "holy_nofs" else "",
               turbo_version="", game_version="261211", game_branch="x86-64", lua_version="LuaJIT 2.1.0-beta3",
               slots=128, active_bots=launch["bots"], live_bots=launch["bots"], moving_bots=launch["bots"],
               props=0, startup_s=1.5, target_hz=1000 / 15, use_requests=0, awake_peak=0, entities=200,
               lua_work_sum=0, heap_start_kib=200, heap_end_kib=210, extra="private")
    n = round(case.seconds * row["target_hz"])
    if launch["variant"].startswith("turbo"):
        row.update(turbo_version=p.RELEASE, queue_end=0, queue_peak=0, queue_samples=math.ceil(n / 67) + 1, dropped=0,
                   worker_count=0 if launch["variant"] == "turbo_safe" else min(2, case.cpus - 1))
    row["seconds"] = n * .015
    tick = [f"{i},15,{cost if i < n * .99 else 10},-1,0,0,0.125,-1,0.1,-1" for i in range(n)]
    ticks = ("\n".join([p.TICKS, *tick]) + "\n").encode("ascii")
    (directory / (row["id"] + ".csv")).write_bytes(ticks)
    row.update(p.tick_metrics(p.table(ticks, p.TICKS)[0], row, case))
    host = [dict(seconds=0.25, process_pct=5.0, rss_mib=250.0, host_cpu_pct=[0] * 20, extra="private")]
    (directory / (row["id"] + ".host.json")).write_bytes(p.encode(host))
    row.update(process_pct=5.0, rss_mib=250.0, rss_peak_mib=250.0)
    if case.scene in p.FIXTURES:
        row.update(execution="worker", drain_ms=15, pending_peak=2, fixture_crc=p.FIXTURES[case.scene])
        jobs = [f"{i+1},{i%8+1},0.01,0.11,0.1,15,0" for i in range(2 * n)]
        data = ("\n".join([p.REQUESTS, *jobs]) + "\n").encode("ascii")
        (directory / (row["id"] + ".jobs.csv")).write_bytes(data)
        row.update(p.job_metrics(p.table(data, p.REQUESTS)[0], row))
    return row


class PublicationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_plan_matches_source(self):
        here = Path(__file__).parent
        scenario = (here / "scenario.lua").read_text(encoding="utf-8")
        jobs = (here / "synthetic.lua").read_text(encoding="utf-8") + "\n" + scenario
        self.assertEqual(hashlib.sha256(scenario.encode()).hexdigest()[:12], p.REVISION)
        self.assertEqual(hashlib.sha256(jobs.encode()).hexdigest()[:12], p.JOB_REVISION)
        self.assertEqual((here.parent / "VERSION").read_text().strip(), p.RELEASE)
        self.assertEqual(len(p.CASES), 19)
        self.assertEqual(len(list(p.CASES["matrix"].launches())), 33)
        self.assertEqual(p.CASES["capacity"], p.Case((80, 100), 18, 5, 5))
        self.assertEqual(len(list(p.CASES["capacity"].launches())), 30)
        launches = list(p.CASES["boundary"].launches())
        self.assertEqual([r["variant"] for r in launches[::3]],
                         ["vanilla", "holy_nofs", "turbo", "vanilla", "holy_nofs"])

    def test_verified_metrics_and_corruption(self):
        case = p.CASES["boundary"]
        expected = next(case.launches())
        row = record(self.root, case, expected)
        verified = p.validate(self.root, case, expected, row, {})
        self.assertEqual(verified["actual_hz"], 66.66667)
        self.assertEqual(verified["thread_p99_ms"], 1)
        self.assertEqual(verified["thread_p999_ms"], 10)
        self.assertEqual(verified["thread_avg_ms"], 1.09)
        for key, wrong in (("thread_p99_ms", 10), ("sample_count", 1999), ("actual_hz", 66),
                           ("rss_peak_mib", 0), ("id", "private"), ("game_branch", "private"),
                           ("startup_s", float("nan")), ("scenario_revision", "old")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.validate(self.root, case, expected, dict(row, **{key: wrong}), {})
        ticks = self.root / (row["id"] + ".csv")
        clean = ticks.read_bytes()
        for source, bad in ((b"0,15,", b"1,15,"), (b"tick,", b"private,"),
                            (b"0,15,", b"0,15,private,"), (b"0,15,", b"0,nan,")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ticks.write_bytes(clean.replace(source, bad, 1))
                p.validate(self.root, case, expected, row, {})

    def test_rate_uses_total_elapsed_time(self):
        case = p.CASES["boundary"]
        row = record(self.root, case, next(case.launches()))
        path = self.root / (row["id"] + ".csv")
        trace, _ = p.table(path.read_bytes(), p.TICKS)
        trace["interval_ms"] = [5, 25] * 1000
        metrics = p.tick_metrics(trace, row, case)
        self.assertEqual(metrics["actual_hz"], 66.66667)
        self.assertEqual(metrics["interval_p99_ms"], 25)
        self.assertEqual(metrics["interval_over_1_5x"], 1000)

    def test_release_and_affinity(self):
        for name, variant, workers in (("overhead", "turbo_safe", 0), ("scale1", "turbo", 0),
                                       ("scale2", "turbo", 1), ("scale20", "turbo", 2)):
            case = p.CASES[name]
            expected = next(r for r in case.launches() if r["variant"] == variant)
            row = record(self.root, case, expected)
            self.assertEqual(p.validate(self.root, case, expected, row, {})["worker_count"], workers)
            for bad in (dict(worker_count=workers + 1), dict(turbo_version="pilot"), dict(cpus=[42]),
                        dict(queue_samples=0)):
                with self.subTest(name=name, bad=bad), self.assertRaises(ValueError):
                    p.validate(self.root, case, expected, {**row, **bad}, {})

    def test_job_replay(self):
        case = p.CASES["spatial"]
        expected = next(r for r in case.launches() if r["variant"] == "turbo")
        row = record(self.root, case, expected)
        clean = p.validate(self.root, case, expected, row, {})
        self.assertEqual(clean["jobs"], 1334)
        self.assertEqual(clean["response_p99_ms"], 15)
        self.assertEqual(clean["jobs_per_s"], round(1334 / 10.02, 3))
        for bad in (dict(fixture_crc="private"), dict(queue_end=1), dict(jobs=0), dict(response_p99_ms=0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                p.validate(self.root, case, expected, {**row, **bad}, {})

    def test_capacity_is_strict_at_each_load(self):
        results = {}
        for name in ("matrix", "capacity", "boundary"):
            results[name] = [dict(r, status="ok", clean_exit=True, shutdown_hook=True, target_hz=66.66667,
                                  actual_hz=66.66, thread_p99_ms=5, interval_max_ms=18, over_250ms=0,
                                  moving_bots=r["bots"], active_bots=r["bots"])
                             for r in p.CASES[name].launches()]
        for row in results["boundary"] + results["capacity"]:
            if row["round"] == 3:
                if row["variant"] == "holy_nofs" and row["bots"] == 128:
                    row["moving_bots"] = 126
                if row["variant"] == "turbo" and row["bots"] > 80:
                    row["status"] = "error"
                if row["variant"] == "vanilla" and row["bots"] == 80:
                    row["thread_p99_ms"] = 16
        files = {}
        table = "\n".join(p.capacity(results, files))
        svg = files["assets/bench/capacity/confirmed.svg"].decode()
        self.assertIn("80/100 bots × 18 s", svg)
        self.assertIn("128 bots × 30 s", svg)
        self.assertIn("HolyLib (FS off), highest passing load: 100 bots", svg)
        self.assertIn("SRCDS Turbo, highest passing load: 80 bots", svg)
        self.assertIn("Vanilla, highest passing load: 128 bots", svg)
        self.assertIn("| 80 | Vanilla | 80 | 66.660 | 16.000 | 18.000 | Unconfirmed |", table)
        self.assertIn("| 128 | HolyLib (FS off) | 126 | 66.660 | 5.000 | 18.000 | Unconfirmed |", table)
        for row in results["capacity"] + results["boundary"]:
            row["moving_bots"] = 0
        files = {}
        table = "\n".join(p.capacity(results, files))
        self.assertFalse(files)
        self.assertIn("No tested load passed", table)
        self.assertEqual(table.count("Unconfirmed"), 9)

    def test_rebuild_filters_fields_and_keeps_failures(self):
        source, first, second = (self.root / key for key in ("input", "first", "second"))
        for name, case in p.CASES.items():
            folder = source / name
            folder.mkdir(parents=True)
            attempts = []
            for launch in case.launches():
                ok = name == "boundary" and not (launch["variant"] == "turbo" and launch["round"] == 5)
                if ok or name in ("scale1", "scale20", "capacity") or (name == "matrix" and launch["bots"] == 128):
                    cost = {"matrix": 5, "capacity": 3}.get(name, 1)
                    row = record(folder, case, launch, cost=cost)
                    if name == "boundary" and launch["variant"] == "holy_nofs" and launch["round"] == 2:
                        row["moving_bots"] = 126
                    attempts.append(row)
                else:
                    attempts.append(dict(launch, status="error", error="private", path="private"))
            (folder / "summary.json").write_bytes(p.encode(attempts))
            (folder / "console.log").write_text("private")
        with contextlib.redirect_stdout(io.StringIO()):
            p.publish(source, first)
            p.publish(first / "results", second)
        report = (first / "MEASUREMENTS.md").read_text(encoding="utf-8")
        self.assertIn("4/5", report)
        self.assertIn("failed with `other`", report)
        self.assertIn("Unconfirmed", report)
        self.assertIn("126 of 128 bots moved", report)
        self.assertIn("| 128 | Vanilla | 128 | 66.667 | 1.000 | 15.000 | Passed |", report)
        for path in re.findall(r"\]\(((?:results|assets)/[^)]+)\)", report):
            self.assertTrue((first / path).exists(), path)
        matrix = (first / "assets/bench/matrix/thread-avg-ms.svg").read_text(encoding="utf-8")
        capacity = (first / "assets/bench/capacity/thread-avg-ms.svg").read_text(encoding="utf-8")
        boundary = (first / "assets/bench/boundary/thread-avg-ms.svg").read_text(encoding="utf-8")
        self.assertFalse((first / "assets/bench/boundary/confirmed.svg").exists())
        self.assertIn("5.05 ms", matrix)
        self.assertIn("3.07 ms", capacity)
        self.assertNotIn("3.07 ms", boundary)
        self.assertIn("1.09 ms", boundary)
        self.assertNotIn("5.05 ms", boundary)
        for path in first.rglob("*"):
            if path.is_file():
                raw = path.read_bytes()
                self.assertEqual(raw, (second / path.relative_to(first)).read_bytes())
                if path.suffix == ".gz":
                    self.assertEqual(raw[4:8], bytes(4))
                    raw = gzip.decompress(raw)
                elif path.suffix == ".svg":
                    ElementTree.fromstring(raw)
                self.assertNotIn(b"private", raw)
        (source / "checksum/summary.json").write_text("[]")
        with self.assertRaisesRegex(ValueError, "incomplete series"):
            p.publish(source, self.root / "invalid")
        self.assertFalse((self.root / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
