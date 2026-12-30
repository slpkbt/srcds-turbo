"""Exercise the Linux paired driver with files and a stub runner. No game launches."""
from contextlib import ExitStack, redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import paired_run
import pairs
import run


class PairedRunTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.base = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(sys, "platform", "linux"))
        stack.enter_context(patch.object(run, "WINDOWS", False))
        stack.enter_context(patch.object(run, "launch", side_effect=AssertionError("unexpected launch")))
        stack.enter_context(patch.object(run, "run", side_effect=self.simulate))
        self.out = self.base / "results"
        self.probe = self.base / "neutral.dll"
        self.probe.write_bytes(b"neutral")
        self.args = ["--out",str(self.out),"--bots","8","--seconds","6","--warmup","3"]
        for arm in ("vanilla","turbo_c"):
            root = self.base / arm
            self.args += ["--server",f"{arm}={root}"]
            exe = root / "bin/linux64/srcds"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"exe")
            game = root / "garrysmod"
            game.mkdir()
            (game / "console.log").write_bytes(b"[ERROR] stale log\n")
        for name,data in (("lua/bin/gmsv_srcds_turbo_linux64.dll",b"module"),
                          ("addons/srcds_turbo/b.lua",b"b"),("addons/srcds_turbo/a.lua",b"a")):
            path = game / name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        self.config = game / "data/srcds_turbo/config.json"
        self.config.parent.mkdir(parents=True)
        self.args += ["--probe",str(self.probe)]
        self.calls = []

    def simulate(self, opt, root, row):
        self.assertTrue(opt.equal_steps)
        self.calls.append((row["arm"], opt.seed))
        with (root/"garrysmod/console.log").open("ab") as f:
            f.write(b"this run\n")
        phases = [s + 17*i + opt.seed for i in range(1,9) for s in range(201,601)]
        row.update(equal_steps=True,requested_seconds=6,warmup_s=3,requested_props=48,
                   warmup_steps=200,first_step=201,last_step=600,steps=400,sample_count=400,
                   commands_per_bot=[400]*8,commands_min=400,commands_max=400,commands_total=3200,
                   jump_requests=sum(p%103!=0 and p%89==0 for p in phases),
                   use_requests=sum(p%103==0 for p in phases),respawns=0,respawn_requests=0,
                   props=0,physics_impulses=0,awake_sum=0,awake_peak=0,lua_queries=0,lua_work_sum=0,
                   target_hz=66.66666815678282,seconds=6.02,thread_avg_ms=3,
                   active_bots=8,moving_bots=8,live_bots=8,slots=128,clean_exit=True,exit_code=0,
                   quit_delivered=True,shutdown_hook=True,game_branch="x86-64",game_version="261211",
                   lua_version="LuaJIT",turbo_version="",holy_version="")
        if root.name == "turbo_c":
            if not self.config.exists():
                self.config.write_bytes(b'{"workers":2}')
            row.update(turbo_version="test",queue_peak=1,queue_end=0,queue_samples=7,dropped=0,worker_count=2)

    def rows(self):
        return [json.loads(p.read_text(encoding="utf8")) for p in sorted(self.out.glob("*/row.json"))]

    def test_pair_compatibility_and_hashes(self):
        self.assertEqual(paired_run.main(self.args+["--repeat","2","--mode","darkrp"]),0)
        self.assertEqual(self.calls,[("vanilla",2718),("turbo_c",2718),("turbo_c",4837),("vanilla",4837)])
        report = pairs.analyse([self.out],"vanilla","turbo_c","darkrp")
        self.assertEqual(report["invalid"],[])
        self.assertEqual(report["valid_pairs"],2)
        old, fresh = self.rows()[1:3]
        self.assertTrue(old["config_generated"])
        self.assertFalse(fresh["config_generated"])
        content = [b"module", b"a", b"b", self.config.read_bytes()]
        expected = sha256(b"".join(sha256(data).digest() for data in content)).hexdigest()
        self.assertEqual(fresh["package_sha256"],expected)
        self.assertEqual(fresh["config_sha256"],sha256(content[-1]).hexdigest())
        self.assertEqual(fresh["binary_sha256"],sha256(b"exe").hexdigest())
        self.assertEqual(fresh["probe_sha256"],sha256(b"neutral").hexdigest())
        dest = self.out / "002-turbo_c-darkrp"
        self.assertEqual((dest/"config.json").read_bytes(),content[-1])
        self.assertEqual((dest/"console.txt").read_bytes(),b"this run\n")

    def test_failed_launch_and_error_delta(self):
        def fail(opt,root,row):
            if root.name == "vanilla":
                raise ValueError("startup_failed")
            self.simulate(opt,root,row)
            with (root/"garrysmod/console.log").open("ab") as f:
                f.write(b"[ERROR] new\nLua Error: detail\n")
        run.run.side_effect = fail
        self.assertEqual(paired_run.main(self.args+["--scene","mixed","--continue-on-error"]),1)
        a,b = self.rows()
        self.assertEqual((a["status"],b["status"],b["lua_errors"]),("failed","invalid_lua",2))
        self.assertIn("startup_failed",a["error"])
        self.assertIn("empty_console_delta",a["capture_error"])
        self.assertEqual(pairs.analyse([self.out],"vanilla","turbo_c","mixed")["invalid_pairs"],1)

    def test_config_change_and_stale_stats(self):
        self.config.write_bytes(b"{}")
        stats = self.config.with_name("stats.json")
        stats.write_bytes(b"{}")
        os.utime(stats,(1,1))
        def changed(opt,root,row):
            self.simulate(opt,root,row)
            if root.name=="turbo_c" and row["round"]==2:
                self.config.write_bytes(b'{"workers":1}')
        run.run.side_effect = changed
        self.assertEqual(paired_run.main(self.args+["--repeat","2"]),1)
        self.assertFalse(list(self.out.glob("*/turbo.json")))
        self.assertEqual(len(self.rows()),3)
        self.assertIn("turbo_config_changed",self.rows()[-1]["error"])

    def test_console_truncation(self):
        path = self.base / "console.log"
        mark = paired_run.console_mark(path)
        path.write_bytes(b"old")
        self.assertEqual(paired_run.console_delta(path,mark),b"old")
        mark = paired_run.console_mark(path)
        path.write_bytes(b"new longer log")
        self.assertEqual(paired_run.console_delta(path,mark),b"new longer log")

    def test_inputs(self):
        for opts in (self.args[:-2], self.args[:-4]+self.args[-2:], self.args+["--bots","0"],
                     self.args+["--bots","4,8"], self.args+["--scene","cluster"],
                     self.args+["--scene","mixed","--mode","darkrp"], self.args+["--change-map","gm_flatgrass"]):
            with self.subTest(opts=opts), self.assertRaises(SystemExit):
                paired_run.parse(opts)
        self.assertEqual(self.calls,[])


if __name__ == "__main__":
    unittest.main()
