"""Offline tests. No SRCDS, Steam, or external network required."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import charts
import run


class RunnerTest(unittest.TestCase):
    def test_thread_cost(self):
        row = {}
        run.thread_cost([
            dict(threads={"7":.10,"9":.05}, seconds=0, process_seconds=.15, rss_mib=78),
            dict(threads={"7":.23,"9":.07}, seconds=.30, process_seconds=.30, rss_mib=80),
            dict(threads={"7":.33,"17":.05}, seconds=.60, process_seconds=.45, rss_mib=81)
        ], row)
        self.assertEqual(row["thread_cpu_ms"], {"7":230,"9":20,"17":50})
        self.assertEqual(row["rss_delta_mib"], 3)
        self.assertEqual(row["process_cpu_ms"], 300)
        self.assertEqual(row["process_pct"], 50)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "root"
        (self.root / "garrysmod").mkdir(parents=True)
        binary = self.root / ("srcds_win64.exe" if run.WINDOWS else "bin/linux64/srcds")
        binary.parent.mkdir(exist_ok=True, parents=True)
        binary.touch()
        self.options = ["--server", f"clean={self.root}", "--out", str(self.base / "results")]

    def test_timer_state_needs_current_matching_data(self):
        path = self.base / "stats.json"
        run_info = dict(turbo_version="1.0.0", bots=64, mode="sandbox", map="gm_construct", worker_count=2)
        record = dict(run_info)
        record["version"] = record.pop("turbo_version")
        for flag in (True, False):
            path.write_text(json.dumps(dict(record, modules=dict(precision=flag))), encoding="utf-8")
            self.assertIs(run.timer_state(path, 0, run_info), flag)
        with self.assertRaisesRegex(ValueError, "stale_telemetry"):
            run.timer_state(path, path.stat().st_mtime_ns, run_info)
        with self.assertRaisesRegex(ValueError, "wrong_telemetry"):
            run.timer_state(path, 0, dict(run_info, bots=8))
        path.write_text(json.dumps(dict(record, modules=dict(precision=0))), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "missing_precision"):
            run.timer_state(path, 0, run_info)

    def test_shutdown_grace(self):
        self.assertEqual(run.parse(self.options).shutdown_timeout, 20)
        opt = run.parse(self.options + ["--shutdown-timeout", "60"])
        with patch.object(run, "WINDOWS", False), patch.object(run.psutil, "Popen") as factory:
            proc = factory.return_value
            proc.poll.return_value = None
            proc.wait.return_value = 0
            row = {}
            self.assertTrue(run.close_server(proc, row, opt.shutdown_timeout))
            proc.wait.assert_called_once_with(60)
            proc.wait.side_effect = run.psutil.TimeoutExpired(60)
            self.assertFalse(run.close_server(proc, row, opt.shutdown_timeout))
            self.assertTrue(row["shutdown_timeout"])

    def test_flags(self):
        opt = run.parse(self.options)
        with patch.object(run.psutil, "Popen") as proc, patch.object(run.socket, "socket"):
            run.launch(self.root, opt)
            cmd = proc.call_args.args[0]
            self.assertEqual(cmd[cmd.index("-ip") + 1], "127.0.0.1")
            self.assertEqual(cmd[cmd.index("+sv_lan") + 1], "1")
            self.assertIn("-nomaster", cmd)
            self.assertIn("-insecure", cmd)
            self.assertIn("-noworkshop", cmd)
            self.assertEqual(cmd[cmd.index("+maxplayers") + 1], "128")
            self.assertNotIn("-holylib_enable_filesystem", cmd)
            for label in ("holy_nofs", "both_nofs"):
                run.launch(self.root, opt, label)
                cmd = proc.call_args.args[0]
                self.assertEqual(cmd[cmd.index("-holylib_enable_filesystem") + 1], "0")

    def test_bad_inputs(self):
        for args in (["--bots", "-1"], ["--slots", "129"], ["--bots", "8", "--slots", "4"],
                     ["--map", "../folder"], ["--change-map", "test;invalid"], ["--props", "97"],
                     ["--seconds", "0"], ["--cpus", "999999"], ["--server", "bad/name=abc"]):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                run.parse(self.options + args)

    def test_rotation(self):
        opt = argparse.Namespace(server=[("a", 1), ("b", 2), ("c", 3)], repeat=3, bots=[8, 32])
        launch_order = [(n, bots, label) for n, bots, label, _ in run.sequence(opt)]
        self.assertEqual(len(launch_order), 18)
        self.assertEqual(launch_order[::6], [(1, 8, "a"), (2, 8, "b"), (3, 8, "c")])

    def test_metrics(self):
        raw = self.base / "test.csv"
        raw.write_text("tick,interval_ms,thread_ms,cycles,lua_work_ms,awake\n"
                       "8,10,0,1500,0,0\n9,20,5,2500,0,0\n", encoding="ascii")
        row = dict(sample_count=2, seconds=.030, target_hz=66.6667, bots=8, live_bots=8, active_bots=8,
                   scene="game", props=0)
        with patch.object(run, "WINDOWS", True):
            run.analyse(raw, row, True)
        self.assertEqual(row["interval_avg_ms"], 15)
        self.assertEqual(row["interval_p99_ms"], 20)
        self.assertEqual(row["thread_avg_ms"], 2.5)
        self.assertEqual(row["tick_cycles_p99"], 2500)
        self.assertNotIn("thread_p99_ms", row)
        self.assertAlmostEqual(row["actual_hz"], 66.66667)
        self.assertEqual(row["interval_over_budget"], 1)
        self.assertEqual(row["interval_over_1_5x"], 0)
        with patch.object(run, "WINDOWS", False):
            run.analyse(raw, row, True)
        self.assertEqual(row["thread_p99_ms"], 5)
        with self.assertRaisesRegex(ValueError, "wrong_bot_count"):
            run.analyse(raw, dict(row, active_bots=7), False)
        with self.assertRaisesRegex(ValueError, "missing_samples"):
            run.analyse(raw, dict(row, sample_count=3), False)
        with self.assertRaisesRegex(ValueError, "tick_gap"):
            raw.write_text(raw.read_text().replace("9,20", "10,20"))
            run.analyse(raw, row, False)

    def test_existing_script_is_preserved(self):
        opt = run.parse(self.options)
        path = self.root / "garrysmod/lua/autorun/server/zz_sst_benchmark.lua"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            run.run(opt, self.root, dict(bots=0))
        self.assertEqual(path.read_bytes(), b"original")

    def test_shutdown_failure_still_cleans_script_and_probe(self):
        source = self.base / "source.dll"
        source.write_bytes(b"test probe")
        opt = run.parse(self.options + ["--probe", str(source)])
        script = self.root / "garrysmod/lua/autorun/server/zz_sst_benchmark.lua"
        probe = self.root / "garrysmod/lua/bin" / run.PROBE
        for failure in (BrokenPipeError(), subprocess.TimeoutExpired("quit", 5), run.psutil.TimeoutExpired(10)):
            with (self.subTest(error=type(failure).__name__),
                  patch.object(run, "launch") as launch,
                  patch.object(run, "monitor", side_effect=ValueError("startup")),
                  patch.object(run, "close_server") as close):
                proc = launch.return_value
                proc.cpu_affinity.return_value = opt.cpus
                proc.poll.return_value = None
                if isinstance(failure, run.psutil.TimeoutExpired):
                    close.return_value = False
                    proc.wait.side_effect = failure
                else:
                    close.side_effect = failure
                with self.assertRaises(type(failure)):
                    run.run(opt, self.root, dict(bots=0))
                proc.kill.assert_called_once()
                self.assertFalse(script.exists())
                self.assertFalse(probe.exists())
                self.assertEqual(source.read_bytes(), b"test probe")

    def test_cleanup_attempts_every_file_after_unlink_error(self):
        source = self.base / "source.dll"
        source.write_bytes(b"test probe")
        opt = run.parse(self.options + ["--probe", str(source)])
        attempted = []
        original_unlink = Path.unlink

        def unlink(path, **kwargs):
            attempted.append(path.name)
            if len(attempted) == 1:
                raise PermissionError("busy")
            original_unlink(path, **kwargs)

        with (patch.object(run, "launch", side_effect=ValueError("launch")),
              patch.object(Path, "unlink", unlink), self.assertRaises(PermissionError)):
            run.run(opt, self.root, dict(bots=0))
        self.assertCountEqual(attempted, ["zz_sst_benchmark.lua", run.PROBE])

    def test_job_accounting(self):
        raw = self.base / "test.jobs.csv"
        raw.write_text("job,fixture,request_ms,native_ms,worker_ms,response_ms,verify_ms\n"
                       "1,1,0.1,0.35,0.32,15,0.002\n2,2,0.1,0.21,0.11,15,0.002\n")
        row = dict(sample_count=1, seconds=.015, drain_ms=5, jobs=2,
                   queue_end=0, dropped=0, execution="worker")
        run.analyse_jobs(raw, row)
        self.assertEqual(row["jobs_per_s"], 100)
        self.assertEqual(row["request_avg_ms"], 0.1)
        self.assertEqual(row["response_avg_ms"], 15)
        self.assertEqual(row["worker_avg_ms"], .215)
        with self.assertRaisesRegex(ValueError, "worker_backlog"):
            run.analyse_jobs(raw, dict(row, queue_end=1))
        with self.assertRaisesRegex(ValueError, "job_sequence"):
            raw.write_text(raw.read_text().replace("2,2,0.1", "2,1,0.1"))
            run.analyse_jobs(raw, row)

    def test_svg(self):
        data = {("Vanilla", 0): [10, 20], ("Turbo", 0): [9, 11], ("Turbo", 8): [3, 6]}
        svg = charts.chart("Left & right", "ms", "test", "loopback", data, "Bots", {0: "0", 8: "8"})
        parsed = ET.fromstring(svg)
        self.assertIn("Left & right", parsed[0].text)
        self.assertIn("Vanilla, 0: 15 ms", parsed[1].text)
        self.assertNotIn("Vanilla, 8", parsed[1].text)
        self.assertIn("prefers-color-scheme:dark", svg)

    def test_cadence_uses_all_repetitions(self):
        r = dict(variant="test", bots=8, active_bots=8, moving_bots=8, status="ok",
                 clean_exit=True, actual_hz=66, target_hz=66, over_250ms=0)
        self.assertEqual(charts.cadence([r]), {("test", 0): [8]})
        for failed in (dict(r, status="error"), dict(r, moving_bots=7),
                       dict(r, actual_hz=60), dict(r, over_250ms=1)):
            self.assertEqual(charts.cadence([r, failed]), {})

    def test_full_check_needs_active_time_and_five_repeats(self):
        r = dict(variant="turbo", bots=32, active_bots=32, moving_bots=32, status="ok",
                 clean_exit=True, actual_hz=66, target_hz=66, over_250ms=0, shutdown_hook=True,
                 turbo_version="test", queue_end=0, dropped=0, thread_p99_ms=11)
        self.assertEqual(charts.cadence([r] * 5, strict=True), {("turbo", 0): [32]})
        self.assertEqual(charts.cadence([r] * 4, strict=True), {})
        for bad in (dict(r, thread_p99_ms=16), dict(r, dropped=1), dict(r, queue_end=2),
                    {k:v for k,v in r.items() if k != "thread_p99_ms"}):
            self.assertEqual(charts.cadence([r] * 4 + [bad], strict=True), {})


if __name__ == "__main__":
    unittest.main()
