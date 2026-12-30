"""Offline tests using runner3 row dictionaries and temporary numbered folders."""
import json
from pathlib import Path
import tempfile
import unittest

import pairs


def fixture(arm, scene="sandbox", seed=2718):
    mixed = scene == "mixed"
    n = {"sandbox":128, "darkrp":96, "mixed":64}[scene]
    r = dict(arm=arm, scene=scene, seed=seed, variant="vanilla", mode="darkrp" if scene=="darkrp" else "sandbox",
             game_version="261211", game_branch="x86-64", lua_version="LuaJIT", map="gm_construct", slots=128,
             cpus=[1,2], profile_hash="1"*16, binary_sha256="2"*64, probe_sha256="3"*64,
             status="ok", lua_errors=0, shutdown_hook=True, clean_exit=True, quit_delivered=True, exit_code=0,
             target_hz=66.66666815678282, seconds=6.1, seconds_plan=6, requested_seconds=6, warmup=3, warmup_s=3,
             equal_steps=True, warmup_steps=200, steps=400, first_step=201, last_step=600, sample_count=400,
             bots=n, moving_bots=n, live_bots=n, active_bots=n, commands_per_bot=[400]*n, commands_min=400,
             commands_max=400, commands_total=400*n, jump_requests=200, use_requests=180, respawns=0, respawn_requests=0,
             requested_props=48, props=48 if mixed else 0, awake_peak=41 if mixed else 0, awake_sum=600 if mixed else 0,
             lua_queries=400*64 if mixed else 0, lua_work_sum=1500 if mixed else 0, physics_impulses=0,
             thread_avg_ms=4, turbo_version="", holy_version="")
    totals = {103:0, 89:0, 103*89:0}
    for i in range(1,n+1):
        start = r["warmup_steps"] + i*17 + seed
        for period in totals:
            totals[period] += (start + r["steps"]) // period - start // period
    r.update(jump_requests=totals[89]-totals[103*89], use_requests=totals[103])
    if mixed:
        r["physics_impulses"] = sum((i+s)%41 == 0 for i in range(1,49) for s in range(201,601))
    if arm == "candidate":
        r.update(variant="turbo_c",turbo_version="1.1.0",package_sha256="c"*64,thread_avg_ms=2,
                 queue_peak=3,queue_end=0,queue_samples=7,worker_count=4,dropped=0)
    return r


class Pairs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.serial = 0

    def add(self, arm, scene="sandbox", **changes):
        self.serial += 1
        path = self.root / f"{self.serial:03d}-{arm}-{scene}"
        path.mkdir()
        f = path/"row.json"
        f.write_text(json.dumps(fixture(arm,scene,seed=changes.get("seed",2718))|changes),encoding="utf8")
        return f

    def report(self, scene="sandbox"):
        return pairs.analyse([self.root],"stock","candidate",scene)

    def test_scene_and_singleton(self):
        for scene in ("mixed","sandbox","darkrp"):
            self.add("stock",scene)
            self.add("candidate",scene,**({"awake_sum":777,"lua_work_sum":1750} if scene=="mixed" else {}))
            result = self.report(scene)
            self.assertEqual(result["scope"],"exploratory")
            self.assertEqual(result["invalid"],[])
            self.assertEqual(result["valid_pairs"],1)
            self.assertEqual(result["speedup"],2)
            self.assertIsNone(result["ci95"])
            self.assertEqual(result["pairs"][0]["queues"]["candidate"]["queue_end"],0)
            self.assertEqual(result["pairs"][0]["work"]["steps"],400)
            self.assertEqual(bool(result["pairs"][0]["outcome_differences"]),scene=="mixed")

    def test_paired_resampling_and_ratio_of_means(self):
        for k,cost in zip(("stock","noise","candidate","candidate","stock"),(2,9,1,8,8)):
            self.add(k,thread_avg_ms=cost,seed=1 if cost!=8 else 2)
        r = self.report()
        self.assertEqual(r["valid_pairs"],2)
        self.assertAlmostEqual(r["speedup"],10/9)
        self.assertEqual(r["ci95"],[1,2])
        self.assertEqual(r,self.report())
        self.assertEqual(r["pairs"][1]["order"],["candidate","stock"])

    def test_invalid_inputs(self):
        for k,v in (("map","gm_flatgrass"),("seed",71),("mode","darkrp"),("cpus",[1]),("bots",120),
                    ("probe_sha256","c"*64),("binary_sha256","c"*64),("profile_hash","f"*16),
                    ("use_requests",123),("respawns",9),("jump_requests",12),("sample_count",399)):
            with self.subTest(k=k):
                self.add("stock")
                self.add("candidate",**{k:v})
                r = self.report()
                self.assertIn("different:"+k,r["invalid"][-1]["reasons"])
                self.assertNotIn("speedup",r)

    def test_same_totals_different_per_bot(self):
        for arm,counts in [("stock",[401,399]),("candidate",[399,401])]:
            self.add(arm,commands_per_bot=counts+[400]*126,commands_min=399,commands_max=401)
        self.assertIn("different:commands_per_bot",self.report()["invalid"][0]["reasons"])

    def test_shared_input_loss(self):
        for arm in ("stock","candidate"):
            self.add(arm, commands_per_bot=[399]*128, commands_total=399*128,
                     commands_min=399, commands_max=399)
        result = self.report()
        self.assertEqual(result["valid_pairs"], 0)
        self.assertIn("stock:incomplete_input_stream", result["invalid"][0]["reasons"])

    def test_bad_runs_and_queues(self):
        for k,v in (("equal_steps",False),("clean_exit",False),("lua_errors",1),("queue_end",1),
                    ("dropped",1),("queue_samples",0),("thread_avg_ms",float("nan")),("status","failed"),
                    ("moving_bots",1),("commands_total",3),("physics_impulses",0),("lua_queries",0)):
            with self.subTest(k=k):
                r = fixture("candidate","mixed")
                r[k] = v
                self.assertTrue(pairs.validate(r,"candidate","mixed"))
        for k in ("queue_end","package_sha256","commands_per_bot","worker_count"):
            r = fixture("candidate")
            del r[k]
            self.assertTrue(pairs.validate(r,"candidate","sandbox"))

    def test_no_salvage_or_pooling(self):
        self.add("stock")
        self.add("candidate").write_text("{",encoding="utf8")
        self.add("candidate")
        self.add("stock")
        self.add("stock")
        self.add("candidate",package_sha256="d"*64)
        self.add("stock")
        r = self.report()
        self.assertEqual((r["valid_pairs"],r["invalid_pairs"]),(1,3))
        self.assertIn("unreadable",r["invalid"][0]["reasons"][0])
        self.assertEqual(r["invalid"][1]["reasons"],["series_changed:candidate.package_sha256"])
        self.assertIn("missing_partner",r["invalid"][2]["reasons"])
        self.assertNotIn("speedup",self.report("mixed"))


if __name__ == "__main__":
    unittest.main()
