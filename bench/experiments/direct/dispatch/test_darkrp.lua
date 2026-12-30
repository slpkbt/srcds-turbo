-- Ordinary player chat, hook order and return checks using the unmodified local chat source.
local original=g_DarkRPOldHookCall
local wrapper=hook.Call
local registry=hook.GetTable()
local log={}
local function event(kind,...)
    local out={kind,tostring(select("#",...))}
    for i=1,select("#",...)do out[#out+1]=tostring(select(i,...)) end
    log[#log+1]=table.concat(out,"/")
end
assert(type(DarkRP)=="table")
fn={}
function fn.Compose(parts)
    return function(v) for i=#parts,1,-1 do v=parts[i](v) end return v end
end
function fn.Flip(f)return function(k,s)return f(s,k)end end
function fn.GetValue(k,t)return t[k]end
function fn.Curry(f,n) assert(n==2) return function(k)return function(v)return f(k,v)end end end
function string.Explode(delim,text) assert(delim==" ") return {text:match("^%S+") or ""} end
function DarkRP.log(txt)event("DarkRP.log",txt)end
function DarkRP.getChatCommand(cmd)
    event("lookup",cmd)
    if cmd=="g" then return {callback=function(ply,text)event("group",ply,text) return "",function(s)event("group_cb",s)end end} end
    if cmd=="echo" then return {command=cmd,callback=function(ply,text)event("echo",text) return "",function(s)event("callback",s)end end} end
end
function CurTime()return 3 end
function DarkRP.talkToRange(p,name,txt,r) event("range",p,name,txt,r) end
function DarkRP.talkToPerson(p,col,name,col2,txt,ply)event("person",p,col,name,col2,txt,ply)end
function Color()return "dead"end
color_white="white"
game={IsDedicated=function()return true end}
team={GetName=function()return "Group"end,GetColor=function()return "color"end}
function ServerLog(msg)event("server",msg)end
local p={Alive=function(self)return not self.dead end,Team=function()return 1 end,Nick=function()return "Example"end,
         SteamID=function()return "mock"end,UserID=function()return 2 end}
player={GetAll=function()return {p}end}
function GM:PlayerSay(...)event("gm_chat",...)end
hook.Add("PlayerSay","chat",function(pl,text,group,dead,...)
    assert(pl==p and group~=nil and dead==p.dead and select("#",...)==0)
    event("chat",pl,text,group,dead)
    if text=="replace" then return "replaced" end
    if text=="false" then return false end
end)
hook.Add("PostPlayerSay","after",function(...)event("after",...)end)
local function exercise()
    log={}
    for i,text in ipairs({"hello world","replace","false","group","/echo hi","dead","alltalk",""}) do
        p.dead=i==6
        GM.Config.deadtalk=i~=6
        GM.Config.alltalk=i==7
        local response=hook.Call("PlayerSay",GM,p,text,i==4)
        assert(response=="")
        event("returned",response)
    end
    local input={"a",nil,false,nil,"tail",nil,315}
    for i=0,7 do
        hook.Add("Move","ordinary",function(...)event("ordinary",...)end)
        GM.Move=function(self,...)event("gm_move",...)return false,nil,3,4,5,6,7,nil end
        event("results",hook.Call("Move",GM,unpack(input,1,i)))
        hook.Remove("Move","ordinary")
        event("without",hook.Run("Move",unpack(input,1,i)))
    end
    return table.concat(log,"|")
end
local baseline=exercise()
assert(baseline:find("range",1,true) and baseline:find("hello world",1,true) and baseline:find("after",1,true))
local off,details=SSTHookSitesInstall()
assert(off,details)
assert(details.target=="g_DarkRPOldHookCall" and wrapper==hook.Call and g_DarkRPOldHookCall~=original)
assert(hook.GetTable()==registry)
assert(exercise()==baseline)
assert(off() and not off() and g_DarkRPOldHookCall==original and wrapper==hook.Call)
assert(exercise()==baseline)
local function reject(reason)
    local old,outer=g_DarkRPOldHookCall,hook.Call
    local u,why=SSTHookSitesInstall()
    assert(not u and why==reason,"unexpected result "..tostring(why))
    assert(old==g_DarkRPOldHookCall and outer==hook.Call)
end
local read=file.Read
file.Read=function(name,scope) return read(name,scope).."\n" end
reject("darkrp_revision")
file.Read=read
local changed=function()return true end
g_DarkRPOldHookCall=changed
reject("hook_override")
g_DarkRPOldHookCall=original
hook.Call=original
reject("darkrp_wrapper_missing")
hook.Call=wrapper
local get=hook.GetTable
hook.GetTable=function()return registry end
reject("darkrp_registry_override")
hook.GetTable=get
local copied=GAMEMODE
GAMEMODE={}
reject("darkrp_chat_chain")
GAMEMODE=copied
local restore,state=SSTHookSitesInstall()
assert(restore,state)
g_DarkRPOldHookCall=changed
assert(restore() and state.conflicts==1 and g_DarkRPOldHookCall==changed and hook.Call==wrapper)
g_DarkRPOldHookCall=original
assert(exercise()==baseline)
print("PASS DarkRP 8 chat paths, 16 dispatches, side effects, closed fallback and conflict-safe restore")
