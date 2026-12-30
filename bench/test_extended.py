"""Offline fixture/runner contracts. Uses LuaJIT and temporary table doubles only."""
import contextlib
import io
from pathlib import Path
from unittest.mock import patch
import unittest

from lupa.luajit21 import LuaRuntime
import run


HERE = Path(__file__).resolve().parent
SOURCE = (HERE / "extended.lua").read_text(encoding="utf-8")
MOCK = r'''
local world, hooks, serial = {}, {}, 0
local vector = {}
vector.__index = vector
function Vector(x,y,z) return setmetatable({x=x,y=y,z=z}, vector) end
function vector.__add(a,b) return Vector(a.x+b.x,a.y+b.y,a.z+b.z) end
function vector.__mul(a,b) return Vector(a.x*b,a.y*b,a.z*b) end
function vector.__sub(a,b) return Vector(a.x-b.x,a.y-b.y,a.z-b.z) end
function vector:DistToSqr(b)
    return (self.x-b.x)^2 + (self.y-b.y)^2 + (self.z-b.z)^2
end
function vector:GetNormalized() return self end

local entity = {}
entity.__index = entity
local function create(class)
    serial = serial + 1
    local e = setmetatable({class=class,id=serial,pos=Vector(0,0,0),sleeping=true},entity)
    world[e] = true
    return e
end
function entity:GetCreationID() return self.id end
function entity:IsBot() return self.class == "player" end
function entity:IsPlayer() return self:IsBot() end
function entity:SetModel(model) self.model = model end
function entity:SetPos(pos) self.pos = pos end
function entity:GetPos() return self.pos end
function entity:WorldSpaceCenter() return self.pos end
function entity:Spawn() self.spawned = true end
function entity:Activate() assert(self.spawned) end
function entity:GetPhysicsObject() assert(self.spawned) return self end
function entity:IsMotionEnabled() return not disabled end
function entity:Wake() self.sleeping = false end
function entity:IsAsleep() return self.sleeping end
function entity:SetVelocity(v) assert(not self.sleeping) end
function entity:Remove()
    assert(world[self])
    if not leaked then
        world[self] = nil
        if hooks.EntityRemoved then hooks.EntityRemoved(self) end
    end
end
function entity:Health() return 100 end
function entity:SetLastPosition(pos) self.target = pos end
function entity:SetSchedule(s) if not immobile then self.pos = self.target end end
function entity:GetShootPos() return self.pos end
function entity:Alive() return true end
function entity:Team() return 1 end
function entity:Armor() return 0 end
function entity:Frags() return 0 end
function entity:Deaths() return 0 end
function entity:FireBullets(info)
    for e in pairs(world) do
        if e:IsBot() and e ~= self then
            info.Callback(self, {Entity=e,Hit=true})
            return
        end
    end
end
function entity:getDarkRPVar(key)
    if key == "job" then return "Citizen" end
    if key == "money" then return 100 end
end
function entity:canAfford(amount) return amount <= 100 end
function entity:GetActiveWeapon() return self.active end
function entity:GetWeapons()
    if not self.weapons then self.weapons = {create("keys"),create("pocket")} end
    return self.weapons
end
function entity:GetClass() return self.class end
function entity:SelectWeapon(name)
    for _, w in ipairs(self.weapons) do if w.class == name then self.active = w end end
end
function SysTime() return 1 end
function IsValid(e) return e and world[e] end
SCHED_FORCED_GO_RUN = 1
ents = {Create=create,GetAll=function() return {} end,FindInSphere=function() return {} end,
        FindByClass=function() return {} end}
hook = {Add=function(name,_,fn) hooks[name] = fn end,
        Call=function(name,owner,p,ammo) assert(name=="canBuyAmmo") return true end}
game = {CleanUpMap=function()
    for e in pairs(world) do if not e:IsPlayer() then e:Remove() end end
    hooks.PostCleanupMap()
end}
constraint = {Weld=function(a,b,_,_,_,noncollide) assert(a~=b and noncollide==false) return create("weld") end}
gamemode = {Call=function(name) assert(name=="canChangeJob") end}
GAMEMODE = {AmmoTypes={{price=10}}}
DarkRP = {hooks={}}
util = {TraceHull=function(t) return {HitWorld=true,Hit=true,HitPos=t.start,HitNormal=Vector(0,0,1)} end,
        AddNetworkString=function() end, TableToJSON=function() return "roster" end,
        Compress=function(p) return p end, Decompress=function(p) return corrupt and "bad" or p end}
net = {Start=function() end, WriteUInt=function() end, WriteEntity=function() end, WriteVector=function() end,
       WriteInt=function() end, BytesWritten=function() return 123 end, Send=function(t) assert(#t==4) end}
local bots = {create("player"), create("player"), create("player"), create("player")}
player = {GetAll=function() return bots end}
local origin, props, report = Vector(0,0,0), {}, {}
local options = {scene=scene, props=nprops, npcs=12, work=8, seed=seed}
local ex = makeExtended(options, error, origin, bots, props)
for i = 1, 70 do ex.step((71-i)*0.015) end
ex.start()
for i = 1, 200 do
    if i == 10 and replaced then props[1].entity.id = -42 end
    ex.step((201-i)*0.015)
end
ex.save(report)
return report
'''


class ExtraTest(unittest.TestCase):
    def simulate(self, name, props=100, seed=17, **flags):
        runtime = LuaRuntime()
        for k,v in dict(scene=name,nprops=props,seed=seed,**flags).items():
            runtime.globals()[k] = v
        report = runtime.execute(SOURCE + "\n" + MOCK)
        row = dict(scene=name, extended=dict(report.extended), work=8, sample_count=200,
                   props=props, requested_props=props, requested_npcs=12, bots=4, moving_bots=4)
        run.check_extended(row)
        return row

    def test_all(self):
        for scene in run.EXTENDED:
            with self.subTest(scene=scene):
                one = self.simulate(scene)
                self.assertEqual(one, self.simulate(scene))
                self.assertEqual(one["extended"]["steps"], 200)

    def test_physics(self):
        for n in (100,250,500,1000):
            with self.subTest(n=n):
                m = self.simulate("heavy", n)["extended"]
                expected = sum((tick + i*17 + 17) % 37 == 0
                               for i in range(1,n+1) for tick in range(1,201))
                self.assertEqual(m["impulses"], expected)
                self.assertEqual(self.simulate("quiet", n)["extended"]["impulses"], 0)
        self.assertEqual(self.simulate("weld", 500)["extended"]["welds"],250)

    def test_failures(self):
        for scene,flag,reason in [("npc","immobile","inactive_npc"),("cleanup","leaked","unfinished_warmup"),
                                  ("glua","corrupt","codec_mismatch"),("heavy","replaced","body_lost"),
                                  ("heavy","disabled","invalid_body")]:
            with self.subTest(scene=scene,flag=flag), self.assertRaisesRegex(Exception,reason):
                self.simulate(scene, **{flag:True})
        row = self.simulate("quiet")
        row["extended"]["awake_sum"] = 1
        with self.assertRaisesRegex(ValueError,"quiet_props_awake"):
            run.check_extended(row)
        row = self.simulate("net")
        row["extended"]["messages"] -= 1
        with self.assertRaisesRegex(ValueError,"net_incomplete"):
            run.check_extended(row)
        row = self.simulate("rp")
        row["moving_bots"] -= 1
        with self.assertRaisesRegex(ValueError, "stationary_bot"):
            run.check_extended(row)

    def parse_options(self, *arguments):
        with (patch.object(Path, "is_file", return_value=True),
              patch.object(Path, "is_dir", return_value=True),
              contextlib.redirect_stderr(io.StringIO())):
            return run.parse(["--server", "vanilla=lab/vanilla", "--out", "lab/missing-results",
                              "--bots", "4", *arguments])

    def test_cli(self):
        for scene in run.EXTENDED:
            with self.subTest(scene=scene):
                extra = ["--mode", "darkrp"] if scene == "rp" else []
                args = self.parse_options("--scene", scene, *extra)
                self.assertTrue(args.scenario.startswith(SOURCE))
                self.assertEqual(args.scene, scene)
        for scene in ("game", "mixed", "physics"):
            args = self.parse_options("--scene", scene)
            self.assertFalse(args.scenario.startswith(SOURCE))
        for n in (100,250,500,1000):
            self.assertEqual(self.parse_options("--scene","heavy","--props",str(n)).props,n)
        for scene, params in (("heavy",["--props","1001"]),("weld",["--props","91"]),
                              ("weld",["--props","502"]),("rp",[]),("combat",["--bots","1"]),
                              ("glua",["--work","129"]),("net",["--bots","0,4"]),
                              ("npc",["--npcs","129"]),("mixed",["--props","97"])):
            with self.subTest(scene=scene), self.assertRaises(SystemExit):
                self.parse_options("--scene",scene,*params)

    def test_integrated_game_clock(self):
        engine = MOCK.split("local bots = {create(")[0]
        glue = r'''
        local bots, now, tick = {}, 0, 0
        local report, errors, done, csv = nil, nil, nil, ""
        local cfg = {scene=scene, id="offline", map="gm_flatgrass", mode=scene=="rp" and "darkrp" or "sandbox",
            props=100,work=8,npcs=8,seed=17,bots=4,seconds=3,warmup=1,extended=true,change=""}
        function SysTime() return now end
        function Angle() return {} end
        function entity:SetEyeAngles() end
        physenv = {}
        function game.IsDedicated() return true end
        function game.GetMap() return cfg.map end
        function game.MaxPlayers() return 128 end
        function GetConVar() return {GetBool=function() return true end} end
        function util.TableToJSON(t) if t.sample_count then report=t end return "roster" end
        engine = {TickCount=function() return tick end, TickInterval=function() return 0.015 end,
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
                if n:match("done.txt$") then done=true end
            end,
            Append=function(_,data) csv=csv..data end}
        local cmd = setmetatable({},{__index=function() return function() end end})
        '''
        drive = r'''
        hooks.InitPostEntity()
        for frame=1,400 do
            now, tick = frame*0.015, frame
            hooks.Tick()
            if errors then error(errors) end
            if done then break end
            for _, b in ipairs(bots) do
                hooks.StartCommand(b,cmd)
                b.pos = b.pos + Vector(1,0,0)
                hooks.FinishMove(b)
            end
            hooks.Think()
        end
        assert(done and report and report.sample_count == 200)
        local _, lines = csv:gsub("\n","")
        assert(lines == report.sample_count)
        return report
        '''
        scenario = (HERE/"scenario_steps.lua").read_text(encoding="utf-8")
        for scene in run.EXTENDED:
            with self.subTest(scene=scene):
                rt = LuaRuntime()
                rt.globals().scene = scene
                summary = rt.execute("\n".join((SOURCE,engine,glue,scenario,drive)))
                row = dict(summary)
                row.update(scene=scene,extended=dict(summary.extended),work=8,bots=4,
                           requested_props=100,requested_npcs=8)
                run.check_extended(row)

    def test_assembly(self):
        runtime = LuaRuntime()
        runtime.compile("local cfg = {}\n" + SOURCE + "\n" +
                        (HERE / "scenario_steps.lua").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
