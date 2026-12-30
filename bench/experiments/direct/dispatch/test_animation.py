"""Differential tests against a supplied local Garry's Mod tree under LuaJIT.
Set GMOD_LUA_ROOT to the garrysmod directory. No game process is launched."""
from hashlib import sha256
import os
from pathlib import Path
import re
import unittest
from lupa.luajit21 import LuaRuntime


HERE = Path(__file__).resolve().parent
ANIM = "gamemodes/base/gamemode/animations.lua"
PLAYER = "lua/includes/extensions/player.lua"
MATH = "lua/includes/extensions/math.lua"


def standard(source):
    return source.replace("!=", "~=").replace("!", "not ").replace("&&", " and ").replace("||", " or ")


def load(count=False):
    root = Path(os.environ["GMOD_LUA_ROOT"])
    sources = {p:(root/p).read_bytes().decode("utf8") for p in (ANIM,PLAYER,MATH)}
    vm = LuaRuntime()
    vm.globals().read_source = lambda p,where: sources[p]
    vm.globals().hash_source = lambda s: sha256(s.encode("utf8")).hexdigest()
    vm.execute(ENGINE)
    player = "\n".join(sources[PLAYER].splitlines()[:35])
    if count:
        player = player.replace("local val = meta[key]", "visits=visits+1 local val = meta[key]")
    vm.execute(standard(player),name="@"+PLAYER)
    for method in ("Approach","NormalizeAngle"):
        src = re.search(r"^function math\."+method+r"\(.*?^end\b",sources[MATH],re.M|re.S)
        vm.execute(standard(src[0]),name="@"+MATH)
    src = "\n"*196+"\n".join(sources[ANIM].splitlines()[196:280])
    vm.execute(standard(src),name="@"+ANIM)
    vm.execute((HERE/"inline.lua").read_text(encoding="utf8"),name="@inline.lua")
    vm.execute(MOCK)
    return vm


ENGINE = r'''
SERVER, CLIENT, visits = true, false, 0
PM,EM,GM = {},{},{}
local originalType = type
function type(value)
    if originalType(value)=="table" and getmetatable(value)==PM then return "Player" end
    return originalType(value)
end
function FindMetaTable(name)
    if name=="Entity" then return EM end
    if name=="Player" then return PM end
end
file = {Read=read_source}
util = {SHA256=hash_source}
GAMEMODE = setmetatable({},{__index=GM})
GESTURE_SLOT_VCD,ACT_GMOD_IN_CHAT = 912,333
'''

MOCK = r'''
local min,max,approach,normalize = math.min, math.max, math.Approach, math.NormalizeAngle
local function value(v)
    if type(v)=="number" then return string.format("%.17g",v) end
    return tostring(v)
end
trace = {}
function note(k,...)
    if not trace then return end
    trace[#trace+1]=k
    for i=1,select("#",...) do trace[#trace+1]=value(select(i,...)) end
end
function math.min(x,y) note("min",x,y) return min(x,y) end
function math.max(x,y) note("max",x,y) return max(x,y) end
function math.Approach(x,y,z) note("Approach",x,y,z) return approach(x,y,z) end
function math.NormalizeAngle(x) note("NormalizeAngle",x) return normalize(x) end
function FrameTime() note("FrameTime") return dt end
function EM:GetTable() note("GetTable") return self.state end
function EM:WaterLevel() note("WaterLevel") return self.water end
function EM:IsOnGround() note("IsOnGround") return self.on end
function EM:SetPlaybackRate(rate)
    note("SetPlaybackRate",rate)
    if change then change() end
end
function PM:InVehicle() note("InVehicle") return self.vehicle~=false end
function PM:GetVehicle() note("GetVehicle") return self.vehicle end
function PM:GetAimVector() note("GetAimVector") return {Angle=function() note("Angle") return {y=350} end} end
function PM:IsPlayingTaunt() note("IsPlayingTaunt") return self.taunt end
function PM:IsTyping() note("IsTyping") return self.typing end
function PM:AnimRestartGesture(...) note("AnimRestartGesture",...) end
function PM:AnimSetGestureWeight(...) note("AnimSetGestureWeight",...) end
function GM:MouthMoveAnimation() error("unexpected client animation") end
function Vector(x,y,z) note("Vector",x,y,z) return {x=x,y=y,z=z} end
local vehicle = {}
function vehicle:GetVelocity() note("GetVelocity") return {x=2,y=-30,z=6} end
function vehicle:GetUp()
    note("GetUp")
    local a=self.negative and -0.9 or 0.9
    return {Dot=function(_,v) note("Dot",v.x,v.y,v.z) return v.x+v.y*0.1+v.z*a end}
end
function vehicle:GetPoseParameter(name) note("GetPoseParameter",name) return 0.75 end
function vehicle:GetClass() note("GetClass") return self.class end
function vehicle:GetAngles() note("GetAngles") return {y=-149} end
function EM:SetPoseParameter(name,v) note("SetPoseParameter",name,v) end
function actor()
    return setmetatable({on=true,water=0,typing=false,taunt=false,vehicle=false,state={}},PM)
end
function velocity(n) return {Length=function() note("Length",n) return n end} end
function runFrame(fn,p,speed,groundSpeed)
    trace={}
    local count=select("#",fn(GAMEMODE,p,velocity(speed),groundSpeed))
    note("returns",count,p.state.ChatGestureWeight)
    return table.concat(trace,"|")
end
function matrix()
    local rows={}
    local i=0
    for _,speed in ipairs({0,0.1,0.2,0.200001,35,99.5,122,999.99,1000,1400,0/0,math.huge}) do
        for _,limit in ipairs({0,-30,120,400,2000,math.huge,0/0}) do
            for water=0,3 do
                for ground=0,1 do
                    for seat=0,2 do
                        i=i+1
                        local p=actor()
                        p.water,p.on,p.typing,p.taunt=water,ground==1,i%3==1,i%5==1
                        p.state.ChatGestureWeight=({false,0,0.2,-1,0.98,1.1})[i%7+1]
                        dt=({0,0.005,0.015,0.2,-0.1})[i%5+1]
                        if seat>0 then
                            vehicle.negative=i%2==1
                            vehicle.class=seat==2 and "prop_vehicle_prisoner_pod" or "prop_vehicle_jeep"
                            p.vehicle=vehicle
                        end
                        rows[i]=runFrame(GAMEMODE.UpdateAnimation,p,speed,limit)
                    end
                end
            end
        end
    end
    local p=actor()
    for t=1,320 do
        dt=0.015
        p.typing=t%40<19
        p.taunt=t%33<3
        rows[#rows+1]=runFrame(GAMEMODE.UpdateAnimation,p,220,180)
    end
    return rows
end
function install(track)
    local undo,s=SSTAnimationInstall(track)
    assert(undo,tostring(s))
    return undo,s
end
dt=0.015
'''


class AnimationTest(unittest.TestCase):
    def test_differential(self):
        result = load().execute(r'''
            local expected=matrix()
            local undo,s=install(true)
            local actual=matrix()
            assert(#expected==#actual and #actual==s.updates and #actual==s.ear and s.fallback==0)
            for i=1,#expected do
                assert(expected[i]==actual[i],i.." original="..expected[i].." replacement="..actual[i])
            end
            undo()
            return #actual,s.vehicles
        ''')
        self.assertEqual(result,(2336,1344))
        print("Differential callbacks and outputs:",result)

    def test_method_changes_mid_call(self):
        load().execute(r'''
            local p=actor()
            local initial,index=PM.InVehicle,PM.__index
            local function compare()
                change=function()
                    PM.InVehicle=function(self) note("customVehicle") return false end
                    PM.__index=function(self,k)
                        note("customIndex",k)
                        return index(self,k)
                    end
                end
                local line=runFrame(GAMEMODE.UpdateAnimation,p,35,110)
                PM.InVehicle,PM.__index=initial,index
                return line
            end
            local a=compare()
            local undo=install()
            local b=compare()
            assert(a==b,a.."\n"..b)
            undo()
        ''')

    def test_undo_conflicts_and_origins(self):
        load().execute(r'''
            local gm=GAMEMODE
            local original=gm.UpdateAnimation
            local undo,stats=install(true)
            assert(not SSTAnimationInstall())
            local stale=gm.UpdateAnimation
            local foreign=function() return "other" end
            gm.UpdateAnimation=foreign
            undo()
            undo()
            assert(gm.UpdateAnimation==foreign and rawget(gm,"GrabEarAnimation")==nil)
            local p=actor()
            assert(runFrame(stale,p,100,55)==runFrame(original,p,100,55))
            assert(stats.fallback==1 and stats.updates==0)
            assert(not SSTAnimationInstall())
            gm.UpdateAnimation=nil
            undo=install()
            undo()
            assert(rawget(gm,"UpdateAnimation")==nil and gm.UpdateAnimation==original)
            CLIENT=true
            assert(not SSTAnimationInstall())
            CLIENT=false
            _HOLYLIB=true
            assert(not SSTAnimationInstall())
            _HOLYLIB=nil
            util.SHA256=function() return "changed" end
            assert(not SSTAnimationInstall())
            assert(gm.UpdateAnimation==original)
        ''')

    def test_custom_ear_callback_and_state(self):
        load().execute(r'''
            local gm=GAMEMODE
            local p=actor()
            local function custom(self,...)
                assert(self==gm and select("#",...)==1 and (...)==p)
                note("customEar")
            end
            gm.GrabEarAnimation=custom
            local reference=runFrame(gm.UpdateAnimation,p,150,300)
            local undo,s=install(true)
            assert(not s.replace_ear and gm.GrabEarAnimation==custom)
            assert(reference==runFrame(gm.UpdateAnimation,p,150,300))
            undo()
            assert(gm.GrabEarAnimation==custom)
            gm.GrabEarAnimation=nil
            undo,s=install(true)
            local state={ChatGestureWeight=0.3}
            gm:GrabEarAnimation(p,state)
            assert(state.ChatGestureWeight<0.3 and p.state.ChatGestureWeight==nil)
            gm.GrabEarAnimation=custom
            assert(reference==runFrame(gm.UpdateAnimation,p,150,300))
            undo()
            assert(gm.GrabEarAnimation==custom)
        ''')

    def test_lookup_counts(self):
        result=load(count=True).execute(r'''
            local p=actor()
            visits=0
            local a=runFrame(GAMEMODE.UpdateAnimation,p,160,220)
            local before=visits
            local undo=install()
            visits=0
            assert(a==runFrame(GAMEMODE.UpdateAnimation,p,160,220))
            undo()
            return before,visits
        ''')
        self.assertEqual(result,(7,0))
        print("Player.__index calls on a regular walking frame:",result)


if __name__=="__main__":
    unittest.main()
