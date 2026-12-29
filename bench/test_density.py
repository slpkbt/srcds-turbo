"""Exercise the density experiment offline. No engine or sockets involved."""
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import os
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

import density
import publish


def trial(spec, **updates):
    row = dict(spec, status="ok", clean_exit=True, shutdown_hook=True, quit_delivered=True, exit_code=0,
               seconds=18., slots=128, startup_s=3., target_hz=1000/15, actual_hz=66.66667, active_bots=64,
               live_bots=64, moving_bots=64, props=48, awake_peak=48, use_requests=120, entities=800,
               thread_avg_ms=4., thread_p99_ms=5., over_250ms=0, process_pct=27., rss_peak_mib=250.,
               turbo_version="", holy_version="", game_version="261211", game_branch="x86-64",
               lua_version="LuaJIT 2.1.0-beta3", lua_work_sum=5, heap_start_kib=8, heap_end_kib=9,
               begin_s=0, end_s=18)
    if spec["variant"] == "turbo":
        row.update(turbo_version=publish.RELEASE, worker_count=1, queue_end=0, dropped=0,
                   queue_peak=0, queue_samples=19)
    row.update(updates)
    return row


class DensityTest(unittest.TestCase):
    def test_shared_allocation_and_order(self):
        pairs = list(density.schedule())
        self.assertEqual([pair[0]["variant"] for pair in pairs],
                         ["vanilla", "turbo", "turbo", "vanilla", "vanilla", "turbo"])
        self.assertEqual(len({r["id"] for pair in pairs for r in pair}), 12)
        for pair in pairs:
            self.assertEqual([r["lane"] for r in pair], [1, 2])
            self.assertEqual(pair[0]["variant"], pair[1]["variant"])
            self.assertTrue(all(r["cpus"] == [0, 1] and r["bots"] == 64 for r in pair))

    def test_longer_window_and_distinct_report(self):
        case = density.plan_for(Namespace(extended=True))
        self.assertEqual((case.seconds, case.warmup, case.cpus), (42, 6, 2))
        pairs = [[trial(spec, seconds=42, end_s=42) for spec in pair] for pair in density.schedule()]
        pairs[0][1].update(begin_s=3.2, end_s=45.2)
        self.assertTrue(density.valid_pair(pairs[0]))
        text = density.render(pairs, case)
        self.assertIn("results/density-42/summary.json", text)
        self.assertIn("--extended", text)
        self.assertNotIn("results/density/summary.json", text)
        pairs[0][1].update(begin_s=4.3, end_s=46.3)
        self.assertFalse(density.valid_pair(pairs[0]))

    def test_window_overlap(self):
        pair = next(density.schedule())
        ns = 1_000_000_000
        rows = density.align([(trial(pair[0]), (9*ns, 27*ns)), (trial(pair[1]), (8*ns, 26*ns))])
        self.assertEqual(rows[0]["begin_s"], 1)
        self.assertEqual(density.overlap(rows), 17.)
        self.assertTrue(density.valid_pair(rows))
        rows[0].update(begin_s=2., end_s=20.)
        self.assertFalse(density.valid_pair(rows))
        rows[0].update(begin_s=0., end_s=18.25)
        self.assertIsNone(density.overlap(rows))
        rows[0].update(status="error")
        self.assertFalse(density.valid_pair(rows))

    def test_trial_checks_and_pair_reduction(self):
        pair = list(density.schedule())[1]
        one, two = trial(pair[0]), trial(pair[1], thread_avg_ms=8., thread_p99_ms=16., actual_hz=64.)
        self.assertTrue(density.passes(one))
        self.assertEqual(density.paired_metrics([one, two]), [64, 6, 16, 54, 250])
        for changes in (dict(thread_p99_ms=16), dict(over_250ms=1), dict(queue_end=1), dict(dropped=1),
                        dict(moving_bots=63), dict(actual_hz=61), dict(shutdown_hook=False)):
            self.assertFalse(density.passes(dict(one, **changes)))

    def test_separate_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            roots = [Path(directory) / str(i) for i in range(4)]
            for i, root in enumerate(roots):
                game = root / "garrysmod"
                (game / "lua/bin").mkdir(parents=True)
                (game / "steam.inf").write_bytes(b"test")
                if i > 1:
                    (game / "lua/bin/gmsv_srcds_turbo_linux64.dll").write_bytes(b"module")
            density.preflight(roots)
            with self.assertRaisesRegex(ValueError, "independent"):
                density.preflight([roots[0], roots[0], *roots[2:]])
            (roots[0] / "garrysmod/steam.inf").write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "builds"):
                density.preflight(roots)

    def test_error_keeps_all_rows_and_blocks_comparison(self):
        pairs = [[trial(spec) for spec in pair] for pair in density.schedule()]
        pairs[-1][-1].update(status="error", error="unexpected_exit")
        doc = density.render(pairs)
        self.assertIn("unexpected_exit", doc)
        self.assertIn("| 6 | Turbo 2 |", doc)
        self.assertNotIn("Median across", doc)

    def test_dual_launch(self):
        # A second barrier inside the runner stub would time out on a serial driver.
        concurrent = Barrier(2, timeout=3)
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            base = Path(directory)
            roots = [base / str(i) for i in range(4)]
            opt = Namespace(vanilla=roots[:2], turbo=roots[2:], out=base / "runs",
                            probe="probe", ports=[27971, 27981])

            def parse(argv):
                port = int(argv[argv.index("--port") + 1])
                self.assertEqual(argv[argv.index("--cpus") + 1], "0,1")
                return Namespace(port=port, scenario_hash=publish.REVISION)

            def pending(options, root, row):
                self.assertEqual(options.port, opt.ports[row["lane"] - 1])
                self.assertEqual(root, getattr(opt, row["variant"])[row["lane"] - 1].resolve())
                concurrent.wait()
                folder = root / "garrysmod/data" / ("sst_" + row["id"])
                folder.mkdir(parents=True)
                row.update(trial(row))
                for name, delta in (("begin", 0), ("end", 18)):
                    marker = folder / (name + ".txt")
                    marker.touch()
                    t = 1800000000 + row["lane"] + delta
                    os.utime(marker, (t, t))

            runner = Namespace(parse=parse, run=pending, save=lambda p, rows: p.write_bytes(publish.encode(rows)))
            with (patch.object(density, "preflight"), patch.object(os, "geteuid", return_value=123, create=True),
                  patch.object(sys, "platform", "linux"), patch.dict(sys.modules, {"run": runner})):
                self.assertEqual(density.measure(opt), 0)
            records = json.loads((opt.out / "summary.json").read_text())
            self.assertEqual(len(records), 12)
            self.assertEqual([r["begin_s"] for r in records], [0, 1] * 6)
            self.assertEqual([r["end_s"] for r in records], [18, 19] * 6)

    def test_public_round_trip(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            root = Path(directory)
            ticks = (publish.TICKS + "\n" + "".join(
                f"{i},15,3,-1,0.1,48,0.4,-1,0.2,2\n" for i in range(1200))).encode("ascii")
            columns, _ = publish.table(ticks, publish.TICKS)
            host = publish.encode([dict(seconds=.25, process_pct=20, rss_mib=250,
                                        host_cpu_pct=[17] * 20, private="private_info")])
            records = []
            for pair in density.schedule():
                for spec in pair:
                    row = trial(spec, private="private_info")
                    row.update(publish.tick_metrics(columns, row, density.CASE))
                    row.update(publish.host_metrics(host)[0])
                    records.append(row)
                    (root / (row["id"] + ".csv")).write_bytes(ticks)
                    (root / (row["id"] + ".host.json")).write_bytes(host)
            (root / "summary.json").write_bytes(publish.encode(records))
            out = root / "docs"
            self.assertEqual(density.report(Namespace(input=root, output=out)), 0)
            data = out / "results/density"
            summary = (data / "summary.json").read_text()
            self.assertNotIn("private_info", summary)
            self.assertEqual(len(json.loads(summary)), 12)
            clean = publish.read_trace(data, records[0]["id"] + ".host.json")
            self.assertNotIn(b"private_info", clean)
            self.assertEqual(density.report(Namespace(input=data, output=root / "rebuilt")), 0)
            self.assertEqual((out / "DENSITY.md").read_bytes(), (root / "rebuilt/DENSITY.md").read_bytes())
            records[-1]["thread_avg_ms"] += 1
            (root / "summary.json").write_bytes(publish.encode(records))
            with self.assertRaisesRegex(ValueError, "trace mismatch"):
                density.report(Namespace(input=root, output=out))


if __name__ == "__main__":
    unittest.main()
