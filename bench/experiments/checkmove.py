"""Differential tests. Use the actual Lua source locations, preserve line numbers and emulate native methods."""
from pathlib import Path
from lupa.luajit21 import LuaRuntime
import hashlib
folder=Path(__file__).parent
import argparse
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("garrysmod", type=Path, help="Path to the unmodified app 4020 garrysmod directory")
base = parser.parse_args().garrysmod
vm=LuaRuntime(unpack_returned_tuples=True)
sources=vm.table()
vm.globals().sources=sources
def stock(path, start, end, prefix=""):
    data=(base/path).read_bytes()
    sources[path]=hashlib.sha256(data).hexdigest()
    src='\n'*(start-1)+ '\n'.join(data.decode().splitlines()[start-1:end])
    src=src.replace('!=','~=').replace('!','not ').replace('&&',' and ').replace('||',' or ')
    vm.execute(prefix+src,name='@'+path)
vm.execute("""
local luaType=type
function type(x) if luaType(x)=="table" and rawget(x,"kind") then return x.kind else return luaType(x) end end
file={Read=function(p)return sources[p] end}
util={SHA256=function(s)return s end, NetworkIDToString=function()return nil end}
system={IsLinux=function()return true end}
SSTBenchmarkSample=os.clock
GM={}
GAMEMODE=setmetatable({},{__index=GM})
P,E={},{}
local meta={Player=P,Entity=E}
function FindMetaTable(k)return meta[k] end
local natives={}
local fninfo=debug.getinfo
function debug.getinfo(fn,s) if natives[fn] then return {what="C"} end return fninfo(fn,s) end
local function native(meta,k,v)meta[k]=v natives[v]=true end
native(E,"GetTable",function(p)return p.state end)
native(P,"IsDrivingEntity",function(p)return p.driving end)
native(P,"GetDrivingEntity",function(p)return p.car end)
native(P,"GetDrivingMode",function(p)return 71 end)
native(P,"GetClassID",function(p)return p.class end)
native(P,"GetShootPos",function(p)return p.pos end)
native(P,"GetAimVector",function(p)return p.aim end)
function P:isArrested()return self.arrested end
function PlayerStopDriving(p)p.log=p.log.."stop" end
function IsValid(x)return x and x.valid end
function ErrorNoHaltWithStack(msg) errorlog=errorlog..msg end
native(util,"TraceLine",function(args)
    local p=args.filter
    assert(args.start==p.pos and args.endpos==p.pos+p.aim*72)
    p.log=p.log.."trace"
    if p.nest then
        p.nest=false
        local other={valid=true}
        local backup=p.hit
        p.hit=other
        assert(GAMEMODE:FindUseEntity(p,{valid=false})==other)
        p.hit=backup
    end
    local out=args.output or {}
    out.Entity=p.hit
    return out
end)
""")
stock('lua/includes/extensions/player.lua',1,35)
stock('gamemodes/base/gamemode/player_shd.lua',103,120)
stock('gamemodes/base/gamemode/shared.lua',168,194)
stock('lua/includes/modules/drive.lua',56,101)
stock('lua/includes/modules/drive.lua',169,209)
stock('lua/includes/modules/player_manager.lua',255,384)
vm.execute("""
drive={GetMethod=GetMethod, StartMove=StartMove, Move=Move, FinishMove=FinishMove}
player_manager={RunClass=RunClass}
baseGM=GM
GM=setmetatable({Sandbox=baseGM,Config={arrestspeed=56}},{__index=baseGM})
""")
vm.execute("""
function GM:SetupMove(ply, mv, cmd)
    if ply:isArrested() then
        mv:SetMaxClientSpeed(self.Config.arrestspeed)
    end
    return self.Sandbox.SetupMove(self, ply, mv, cmd)
end
""".lstrip(),name='@gamemodes/darkrp/gamemode/modules/base/sh_gamemode_functions.lua')
vm.execute((folder/'movement.lua').read_text())
vm.execute("""
local rp=GM
local function user(n)
    local function b(i)return bit.band(n,bit.lshift(1,i))~=0 end
    local p=setmetatable({kind="Player",state={},log="",class=b(0) and 3 or 0,driving=b(1),
        car={valid=b(2)},pos=n+2,aim=n*0.5,nest=b(2),hit={valid=b(3)},arrested=b(4)},P)
    local function handle(t,...)
        p.log=p.log..tostring(t==p.m_CurrentPlayerClass)..select('#',...)..tostring(select(2,...) or '')
        if b(5) then return 0 elseif b(6) then return false end
    end
    p.m_CurrentDriverMethod={Entity=p.car,ModeID=71,StopDriving=b(7),StartMove=handle,Move=handle,FinishMove=handle}
    local k={Player=p,ClassID=b(8) and 3 or 42,Func=true,ClassChanged=function() p.log=p.log.."changed" end}
    if b(9) then k.StartMove=handle k.Move=handle k.FinishMove=handle end
    p.m_CurrentPlayerClass=k
    return p
end
local function pack(...)return select('#',...)..tostring((...)) end
local names={"SetupMove","Move","FinishMove","FindUseEntity"}
local function call(fn,name,n)
    local p=user(n)
    errorlog=""
    if name=="FindUseEntity" then
        local ent={valid=bit.band(n,1)==1}
        local result=fn(GAMEMODE,p,ent)
        return tostring(result==ent)..tostring(result==p.hit)..p.log
    end
    local mv={SetMaxClientSpeed=function(self,s)p.log=p.log..s end}
    local ret
    if n%7==0 then ret=pack(fn(GAMEMODE,p,mv)) else ret=pack(fn(GAMEMODE,p,mv,'cmd','ignored')) end
    return ret..p.log..errorlog
end
for _,kind in ipairs{"sandbox","darkrp"} do
    local isRP=kind=="darkrp"
    GAMEMODE=isRP and rp or setmetatable({},{__index=baseGM})
    local orig={}
    for _,key in ipairs(names)do orig[key]=GAMEMODE[key] end
    local expected={}
    for _,key in ipairs(names)do
        expected[key]={}
        for n=0,1023 do expected[key][n]=call(orig[key],key,n) end
    end
    for _,mode in ipairs{"profile","use","setup","moves","both"}do
        local undo,stats=SSTLabMovementInstall(mode,true)
        assert(undo,stats)
        local runs=0
        for _,key in ipairs(names)do
            for n=0,1023 do
                local result=call(GAMEMODE[key],key,n)
                assert(result==expected[key][n],string.format("mode=%s type=%s key=%s n=%s got=%s expected=%s",mode,kind,key,n,result,expected[key][n]))
                runs=runs+1
            end
        end
        local standard=drive.StartMove
        drive.StartMove=function(p,m,c)p.log="custom" return true end
        assert(call(GAMEMODE.SetupMove,"SetupMove",1)=="1truecustom")
        drive.StartMove=standard
        local oldtrace=util.TraceLine
        local hit={valid=true}
        util.TraceLine=function(args)assert(not args.output) return {Entity=hit}end
        assert(GAMEMODE:FindUseEntity(user(0),nil)==hit)
        util.TraceLine=oldtrace
        undo()
        for _,key in ipairs(names)do assert(GAMEMODE[key]==orig[key]) end
        print("PASS",kind,mode,runs,stats.fast,stats.fallback,stats.used)
    end
    local origSetup=GAMEMODE.SetupMove
    GAMEMODE.SetupMove=function()error("not called")end
    local undo,why=SSTLabMovementInstall("moves",true)
    assert(not undo and why=="modified_move")
    GAMEMODE.SetupMove=origSetup
    undo=assert(SSTLabMovementInstall("use",true))
    local custom=function()return "custom"end
    GAMEMODE.FindUseEntity=custom
    undo()
    assert(GAMEMODE.FindUseEntity==custom)
end
""")
