"""Compare the guarded path with the installed unmodified sandbox Lua implementation."""
from pathlib import Path
from lupa.luajit21 import LuaRuntime
import hashlib
folder=Path(__file__).parent
import argparse
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("garrysmod", type=Path, help="Path to the unmodified app 4020 garrysmod directory")
base = parser.parse_args().garrysmod
animation=base/'gamemodes/base/gamemode/animations.lua'
def stock(p,lines):
    data='\n'.join(p.read_text(encoding='utf8').splitlines()[:lines])
    return data.replace('!=','~=').replace('!','not ').replace('&&',' and ').replace('||',' or ')
vm=LuaRuntime(unpack_returned_tuples=True)
vm.globals().hash=hashlib.sha256(animation.read_bytes()).hexdigest()
vm.execute("""
function CurTime() return 100 end
function IsValid(x) return false end
function isvector(t) return t.kind=="Vector" end
local luaType=type
function type(x) if luaType(x)=="table" and rawget(x,"kind") then return x.kind else return luaType(x) end end
file={Read=function()return true end}
util={SHA256=function()return hash end}
GM={}
GAMEMODE=setmetatable({},{__index=GM})
for i,n in ipairs{"ACT_MP_STAND_IDLE","ACT_MP_WALK","ACT_MP_RUN","ACT_MP_CROUCHWALK","ACT_MP_CROUCH_IDLE","ACT_MP_JUMP","ACT_MP_SWIM","FL_ANIMDUCKING","MOVETYPE_NOCLIP"} do _G[n]=i end
P,E,V={},{},{}
local meta={Player=P,Entity=E,Vector=V}
function FindMetaTable(k)return meta[k] end
local natives={[CurTime]=true}
local fninfo=debug.getinfo
function debug.getinfo(fn,s) if natives[fn] then return {what="C"} end return fninfo(fn,s) end
local function native(meta,k,v)meta[k]=v natives[v]=true end
native(E,"GetTable",function(p)return p.state end)
native(E,"GetMoveType",function(p)return p.move end)
native(E,"IsOnGround",function(p)return p.ground end)
native(E,"OnGround",function(p)return p.ground2 end)
native(P,"InVehicle",function(p)return p.vehicle end)
native(E,"IsFlagSet",function(p,flag)return p.duck end)
native(E,"WaterLevel",function(p)return p.water end)
native(V,"LengthSqr",function(v)return v.speed+v.extra end)
native(V,"Length2DSqr",function(v)return v.speed end)
V.__index=V
function E:GetParent() return nil end
function P:AnimRestartGesture() self.fx=self.fx.."a" end
function P:AnimResetGestureSlot() self.fx=self.fx.."r" end
function P:AnimRestartMainSequence() self.fx=self.fx.."s" end
""")
vm.execute(stock(base/'lua/includes/extensions/player.lua',35),name='@lua/includes/extensions/player.lua')
vm.execute(stock(animation,330),name='@gamemodes/base/gamemode/animations.lua')
vm.execute((folder/'stride.lua').read_text())
vm.execute("""
local remove,counts=SSTLabStrideInstall(true)
assert(remove,counts)
local runs=0
for n=0,8191 do
    local function b(i) return bit.band(n,bit.lshift(1,i))~=0 end
    for _,speed in ipairs{0,0.249,0.25,0.251,22499,22500,22501,999999,1000000,1000001} do
        local v=setmetatable({kind="Vector",speed=speed,extra=b(12) and 1100000 or 0},V)
        local function user()
            local state={m_bWasOnGround=b(0),m_bJumping=b(1),m_bWasNoclipping=b(2),m_fGroundTime=b(10) and 10 or nil,m_flJumpStartTime=b(11) and 5 or 99.95,m_bFirstJumpFrame=b(3),m_bInSwim=true,CalcIdeal=200,CalcSeqOverride=80}
            return setmetatable({kind="Player",state=state,move=b(4) and MOVETYPE_NOCLIP or 1,ground=b(5),ground2=b(6),vehicle=b(7),water=b(8) and 2 or 0,duck=b(9),fx=""},P)
        end
        local a,b=user(),user()
        local act,seq=GM.CalcMainActivity(GAMEMODE,a,v)
        local x,y=GAMEMODE:CalcMainActivity(b,v)
        assert(act==x and seq==y and a.fx==b.fx)
        for k,z in pairs(a.state) do assert(b.state[k]==z,k) end
        for k,z in pairs(b.state) do assert(a.state[k]==z,k) end
        runs=runs+1
    end
end
assert(counts.fast>0 and counts.air>0 and counts.fast+counts.fallback==runs)
local custom=0
GAMEMODE.HandlePlayerDriving=function() custom=custom+1 return true end
local a=setmetatable({kind="Player",state={m_bWasOnGround=true},move=1,ground=true,ground2=true,vehicle=false,water=0,duck=false,fx=""},P)
local x,y=GAMEMODE:CalcMainActivity(a,setmetatable({kind="Vector",speed=1,extra=0},V))
assert(custom==1 and counts.fast+counts.fallback==runs+1)
remove()
assert(GAMEMODE.CalcMainActivity==GM.CalcMainActivity)
print("PASS",runs,"fast",counts.fast,"air",counts.air,"fallback",counts.fallback)
""")
