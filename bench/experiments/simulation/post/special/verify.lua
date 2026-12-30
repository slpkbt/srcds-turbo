if mode=="rate" then
    assert(not SSTInstallPost(mode,true))
    math.min,math.max=standardMin,standardMax
end
local update,ear=GAMEMODE.UpdateAnimation,GAMEMODE.GrabEarAnimation
local expected=matrix()
local undo,s=SSTInstallPost(mode,true)
assert(undo,tostring(s))
local actual=matrix()
assert(#actual==2336 and #actual==#expected)
for i=1,#expected do assert(expected[i]==actual[i],i.." expected "..expected[i].." actual "..actual[i]) end
if mode=="both" then
    assert(debug.getinfo(GAMEMODE.UpdateAnimation,"S").what=="C")
    assert(debug.getinfo(GAMEMODE.GrabEarAnimation,"S").what=="C")
end
local p=actor()
local oldVehicle=PM.InVehicle
local function compare(fn)
    change=function() PM.InVehicle=function() return false end end
    local sample=runFrame(fn,p,123,100)
    change=nil
    PM.InVehicle=oldVehicle
    p.state={}
    return sample
end
assert(compare(update)==compare(GAMEMODE.UpdateAnimation))
local saved=GAMEMODE.UpdateAnimation
local custom=function()end
GAMEMODE.UpdateAnimation=custom
undo()
assert(GAMEMODE.UpdateAnimation==custom and GAMEMODE.GrabEarAnimation==ear)
GAMEMODE.UpdateAnimation=update
assert(compare(saved)==compare(update))
local original=SSTPost
SSTPost=nil
assert(not SSTInstallPost(mode,true))
SSTPost=original
local hash=util.SHA256
util.SHA256=function()return "other" end
assert(not SSTInstallPost(mode,true))
util.SHA256=hash
assert(not SSTInstallPost("invalid",false))
assert(SSTPost.rate(1,-1,0,true)==nil)
assert(SSTPost.rate(1000,120,0,false)==0.1)
assert(SSTPost.rate(0,120,3,true)==1)
assert(SSTPost.rate(1,120,3,true)==0.5)
print("PASS",mode,#expected,s.updates,s.gestures,s.fallback)

math.min,math.max,math.Approach=standardMin,standardMax,standardApproach
local before=matrix()
local off,r=SSTInstallPost(mode,true)
assert(off and r.math,tostring(r))
local after=matrix()
for i=1,#before do assert(before[i]==after[i],i.." expected "..before[i].." actual "..after[i]) end
local oldIndex=PM.__index
local custom=function(p,k)
    if k=="InVehicle" then return function()return false end end
    return oldIndex(p,k)
end
change=function() PM.__index=custom end
local function result(fn)
    PM.__index=oldIndex
    local sample=runFrame(fn,actor(),122,180)
    PM.__index=oldIndex
    return sample
end
assert(result(update)==result(GAMEMODE.UpdateAnimation))
change=nil
off()
