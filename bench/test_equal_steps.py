"""Exercise the actual Tick/StartCommand controller offline with LuaJIT doubles."""
import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from lupa.luajit21 import LuaError, LuaRuntime

import run
from test_extended import MOCK, SOURCE


SCENARIO = (Path(__file__).parent / "scenario_steps.lua").read_text(encoding="utf-8")
ENGINE = MOCK.split('local bots = {create(')[0]
GLUE = r'''
local bots, now, tick, frame = {}, setupDelay, 0, 0
local report, errors, done, csv, opened, ended = nil, nil, nil, "", false, false
local measured, post = 0, 0
local traceCalls, trace = 0, util.TraceHull
function util.TraceHull(data)
    traceCalls = traceCalls + 1
    if traceCalls <= (blocked or 0) then return {Hit=false} end
    return trace(data)
end
function SysTime() return now end
function Angle() return {} end
function entity:SetEyeAngles() end
function entity:Alive() return not self.dead end
local spawn = entity.Spawn
function entity:Spawn()
    spawn(self)
    self.dead = false
    if self:IsBot() and hooks.PlayerSpawn then hooks.PlayerSpawn(self) end
end
physenv = {}
function game.IsDedicated() return true end
function game.GetMap() return cfg.map end
function game.MaxPlayers() return 128 end
function GetConVar() return {GetBool=function() return true end} end
function util.TableToJSON(t) if t.sample_count then report=t end return "roster" end
engine = {TickCount=function() return tick end, TickInterval=function() return interval end,
          ActiveGamemode=function() return cfg.mode end}
timer = {Simple=function(_,fn) fn() end}
player = {GetHumans=function() return {} end, GetBots=function() return bots end,
          GetAll=function() return bots end, CreateNextBot=function()
    local bot=create("player")
    bots[#bots+1]=bot
    return bot
end}
file = {CreateDir=function() end,Exists=function() return false end,
    Write=function(n,data)
        if n:match("error.txt$") then errors=data end
        if n:match("ticks.txt$") then csv=data end
        if n:match("begin.txt$") then opened=true end
        if n:match("end.txt$") then opened=false ended=true end
        if n:match("done.txt$") then done=true end
    end,
    Append=function(_,data) csv=csv..data end}
local cmd = setmetatable({},{__index=function() return function() end end})
local function makeWorkload()
    local warm, jobs = 0, 0
    return {
        step=function(i,w) if w then warm=warm+1 else assert(i==jobs) jobs=jobs+1 end end,
        outstanding=function() return ended and post < 3 and 1 or 0 end,
        save=function(info) info.warm_jobs,info.jobs=warm,jobs return true end
    }
end
'''
DRIVE = r'''
hooks.InitPostEntity()
for t=1,20000 do
    now, tick = now + wall, t
    if errors then error(errors) end
    hooks.Tick()
    if errors then error(errors) end
    if done then break end
    if opened then measured = measured + 1 end
    if ended then post = post + 1 end
    for i,b in ipairs(bots) do
        if not opened and i == 1 then b:Spawn() end
        if not (uneven and opened and measured==6 and i==2) then hooks.StartCommand(b,cmd) end
        if uneven and opened and measured==5 and i==1 then hooks.StartCommand(b,cmd) end
        if death and opened and measured==16 and i==1 then b.dead=true end
        b.pos = b.pos + Vector(1,0,0)
        hooks.FinishMove(b)
    end
    hooks.Think()
end
assert(done and report and ended and measured==report.sample_count)
return report,csv,post
'''


class EqualSteps(unittest.TestCase):
    def simulate(self, scene="game", *, warmup=1, seconds=3, wall=.015, bots=4,
                 equal=True, interval=0.014999999664723873, **flags):
        runtime = LuaRuntime()
        cfg = dict(scene=scene, id="offline", map="gm_flatgrass", mode="darkrp" if scene=="rp" else "sandbox",
                   props=48, work=8, npcs=8, seed=17, bots=bots, seconds=seconds, warmup=warmup,
                   extended=scene in run.EXTENDED, change="")
        if equal:
            cfg["equal_steps"] = True
        settings = dict(wall=wall, interval=interval, setupDelay=865, **flags)
        for k, v in settings.items():
            runtime.globals()[k] = v
        runtime.globals().cfg = runtime.table_from(cfg)
        report, csv, post = runtime.execute("\n".join((SOURCE, ENGINE, GLUE, SCENARIO, DRIVE)))
        row = dict(report)
        row.update(scene=scene, bots=bots, requested_seconds=seconds, warmup_s=warmup,
                   requested_props=cfg["props"], requested_npcs=cfg["npcs"], work=cfg["work"], equal_steps=equal)
        if equal:
            row["commands_per_bot"] = list(report.commands_per_bot.values()) if bots else {}
        if scene in run.EXTENDED:
            row["extended"] = dict(report.extended)
        with patch.object(Path, "open", return_value=io.StringIO(csv)):
            run.analyse(Path("ticks.txt"), row, False)
        self.assertEqual(post, 3 if scene in ("spatial", "checksum") else 0)
        return row

    def test_occupied_grid_and_no_space(self):
        row = self.simulate(blocked=2)
        self.assertEqual(row["alternate_spawns"], 2)
        self.assertEqual(row["moving_bots"], 4)
        with self.assertRaisesRegex(LuaError, "insufficient_player_space"):
            self.simulate(blocked=1000)

    def test_integer_boundaries(self):
        for seconds, count in [(1,67), (2,134), (3,200), (15,1000), (123,8200)]:
            with self.subTest(seconds=seconds):
                row = self.simulate(warmup=0, seconds=seconds, wall=.025, bots=0)
                self.assertEqual((row["warmup_steps"],row["steps"],row["last_step"]), (0,count,count))
                self.assertEqual(row["commands_min"],0)
                self.assertEqual(row["commands_per_bot"],[])
        row = self.simulate(seconds=2, warmup=2, interval=1/64)
        self.assertEqual((row["warmup_steps"],row["steps"]), (128,128))

    def test_pairs(self):
        for scene in ("game","mixed","physics","lua","cluster","spatial","checksum",*run.EXTENDED):
            with self.subTest(scene=scene):
                a = self.simulate(scene, wall=.010)
                b = self.simulate(scene, wall=.025)
                self.assertNotEqual(a["seconds"], b["seconds"])
                for key in ("warmup_steps","first_step","last_step","steps","commands_per_bot","commands_total",
                            "jump_requests","use_requests","respawns","physics_impulses","lua_queries","extended"):
                    self.assertEqual(a.get(key), b.get(key), key)
                self.assertEqual((a["warmup_steps"],a["first_step"],a["last_step"]), (67,68,267))
                self.assertEqual(a["commands_per_bot"], [200]*4)
                self.assertEqual(a["commands_total"],800)
                phases = [s+17*i+17 for s in range(68,268) for i in range(1,5)]
                self.assertEqual(a["jump_requests"],sum(v%103!=0 and v%89==0 for v in phases))
                self.assertEqual(a["use_requests"],sum(v%103==0 for v in phases))
                self.assertEqual(a["respawns"],0)
                if scene in ("spatial","checksum"):
                    self.assertEqual((a["warm_jobs"],a["jobs"]), (51,200))
                if scene == "mixed":
                    self.assertEqual(a["lua_queries"],200*16*4)
                    self.assertEqual(a["physics_impulses"],
                                     sum((s+i)%41==0 for s in range(68,268) for i in range(1,49)))

    def test_observed_not_assumed(self):
        row = self.simulate("checksum",warmup=0,uneven=True,death=True)
        self.assertEqual(row["commands_per_bot"],[201,199,200,200])
        self.assertEqual((row["commands_min"],row["commands_max"],row["commands_total"]), (199,201,800))
        self.assertEqual((row["respawn_requests"],row["respawns"]), (1,1))

    def test_tampered_counters(self):
        row = self.simulate("mixed")
        for key in ("warmup_steps","steps","first_step","last_step","sample_count","commands_min",
                    "commands_max","commands_total","props","lua_queries"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                run.check_steps({**row, key:row[key]+1})
        for key in ("respawns","respawn_requests","jump_requests","use_requests","physics_impulses"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                run.check_steps({**row, key:-1})

    def test_cli_legacy(self):
        params = ["--server","a=dummy","--out","missing"]
        with (patch.object(Path, "is_file", return_value=True), patch.object(Path,"is_dir",return_value=True),
              contextlib.redirect_stderr(io.StringIO())):
            self.assertFalse(run.parse(params).equal_steps)
            self.assertTrue(run.parse(params + ["--equal-steps"]).equal_steps)
        legacy = self.simulate("game",equal=False,warmup=0,seconds=2,wall=.03125)
        self.assertEqual(legacy["sample_count"],64)
        self.assertNotIn("steps",legacy)
        legacy = self.simulate("glua",equal=False,seconds=2,wall=.03125)
        self.assertEqual(legacy["sample_count"],133)

    def test_slow_progress(self):
        opt = SimpleNamespace(equal_steps=True, change_map="", startup_timeout=30, warmup=30, seconds=30)
        proc = Mock()
        proc.poll.return_value = None
        proc.threads.return_value = []
        proc.cpu_times.return_value = SimpleNamespace(user=.1, system=.05)
        now = [0]
        markers = {"ready.txt":0, "begin.txt":100, "end.txt":210, "done.txt":210}
        def advance(_):
            now[0] += 10
        proc.memory_info.return_value = SimpleNamespace(rss=4096)
        proc.cpu_percent.return_value = 12
        with (patch.object(run.time,"monotonic",side_effect=lambda:now[0]),
              patch.object(run.time,"sleep",side_effect=advance),
              patch.object(run.psutil,"cpu_percent",return_value=[10]),
              patch.object(Path,"exists",lambda p: now[0] >= markers.get(p.name,999))):
            self.assertTrue(run.monitor(proc,opt,Path("markers"),{},0))
            opt.equal_steps, now[0] = False, 0
            with self.assertRaisesRegex(ValueError,"timeout_ready"):
                run.monitor(proc,opt,Path("markers"),{},0)


if __name__ == "__main__":
    unittest.main()
