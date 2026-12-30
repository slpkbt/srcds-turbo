local original=hook.Call
local captured=hook.GetTable()
local n=0
local function pack(...)
    local parts={}
    for i=1,select("#",...) do
        local item=select(i,...)
        parts[#parts+1]=tostring(item)
    end
    return select("#",...).."("..table.concat(parts,",")..")"
end
local input={"alpha",nil,3,false,"z",nil,7,nil,9,10}
local obj={IsValid=function()return true end}
local invalid={IsValid=function()return true end,invalid=true}
local log={}
local function note(s,...)
    log[#log+1]=s..pack(...)
end
local gm={test=function(self,...)note("gm",...)return ...,false,23,nil,"z",3,4,5,nil end}
local function init(mode)
    local hooks={}
    captured.test=hooks
    if mode==0 then captured.test=nil return end
    if mode==1 then return end
    hooks.one=function(...)note("one",...) end
    if mode==2 then return end
    hooks.two=function(...)
        note("two",...)
        if mode==4 then return false,nil,"z",nil,5,6,77 end
        if mode==5 then hooks.two=nil end
        if mode==6 then hooks.one=function(...)note("new",...) end end
        if mode==7 then return true end
    end
    hooks[obj]=function(self,...)assert(self==obj) note("object",...) end
    hooks[invalid]=function()error("should be removed")end
    if mode==8 then hooks.three=function(...) note("three",...) if select("#",...)>0 then hook.Call("test",gm) end end end
    if mode==9 then
        hooks.one=function(...)note("nil gm",...)end
    end
end
local function run(mode,k)
    init(mode)
    local current=mode~=9 and gm or nil
    log={}
    local out=pack(hook.Call("test",current,unpack(input,1,k)))
    return table.concat(log,";").."|"..out.."|"..tostring(captured.test and captured.test[invalid]~=nil)
end
local answers={}
for mode=0,9 do
    for k=0,10 do answers[k*10+mode]=run(mode,k) end
end
local undo,why=SSTHookSitesInstall()
assert(undo,why)
assert(not SSTHookSitesInstall() and captured==hook.GetTable())
for mode=0,9 do
    for k=0,10 do
        local observed=run(mode,k)
        assert(observed==answers[k*10+mode],mode..":"..k.."\n"..observed.."\n"..answers[k*10+mode])
        n=n+1
    end
end
local added=0
hook.Add("live","a",function()added=added+1 return false end)
assert(hook.Run("live")==false and added==1)
hook.Remove("live","a")
assert(hook.Run("live")==nil and added==1)
assert(undo() and not undo() and hook.Call==original)
local changed=function()end
hook.Call=changed
assert(not SSTHookSitesInstall() and hook.Call==changed)
hook.Call=original
local off,s=SSTHookSitesInstall()
assert(off,s)
hook.Call=changed
assert(off() and s.conflicts==1 and hook.Call==changed)
hook.Call=original
print("PASS",n,"hook call stacks, nil args, false and trailing returns, live edits, recursion, invalidation, uninstall")
