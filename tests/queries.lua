-- Exercise the same wrapper path with the Lua VM's C functions as stand-ins.
local queries = dofile("addon/lua/srcds_turbo/queries.lua")
local tick,invalidated=0,0
engine={TickCount=function() return tick end}
InvalidateInternalEntityCache=function(value) invalidated=invalidated+1 return value end
local saved = InvalidateInternalEntityCache
ents={FindByClass=string.byte}
player={GetAll=function() return {} end}
util={Compress=string.upper}
-- C stand-in for an API that emits a new array, with arbitrary input.
ents.FindByClass=function(name) return {{name=name}} end
local info=debug.getinfo
local previous=ents.FindByClass
local all=player.GetAll
debug.getinfo=function(f,what)
    if f==previous or f==all then return {what="C"} end
    return info(f,what)
end
local settings={queries=true,compression=true}
queries.start(settings)
local a=ents.FindByClass("sent")
local b=ents.FindByClass("sent")
assert(a~=b and a[1]==b[1])
a[1]=false
assert(ents.FindByClass("sent")[1]==b[1])
assert(InvalidateInternalEntityCache(123)==123 and invalidated==1)
assert(ents.FindByClass("sent")[1]~=b[1])
local p=player.GetAll()
p[1]="spoof"
assert(#player.GetAll()==0)
local n=queries.stats().hits
tick=1
player.GetAll()
ents.FindByClass("sent")
ents.FindByClass("npc_*")
ents.FindByClass("npc_*")
assert(queries.stats().hits==n)
local bytes=string.rep("a"..string.char(0),2048)
assert(util.Compress(bytes)==string.upper(bytes) and util.Compress(bytes)==string.upper(bytes))
assert(queries.stats().hits==n+1)
-- Cold requests stop retaining new strings and copying arrays. Invalidation
-- and fast recovery still apply to the first burst that follows a cold run.
for i=1,48 do
    tick = tick + 1
    player.GetAll()
    ents.FindByClass("sent")
    local input = bytes .. tostring(i)
    assert(util.Compress(input)==string.upper(input))
end
assert(queries.stats().bypasses>=60)
local hits=queries.stats().hits
local once=ents.FindByClass("sent")
assert(ents.FindByClass("sent")[1]==once[1])
player.GetAll()[1]="invalid"
assert(#player.GetAll()==0)
local input=bytes .. "48"
assert(util.Compress(input)==string.upper(input) and util.Compress(input)==string.upper(input))
assert(queries.stats().hits==hits+3)
InvalidateInternalEntityCache()
assert(ents.FindByClass("sent")[1]~=once[1])
local replacement=function() return {"new"} end
local stale=ents.FindByClass
ents.FindByClass=replacement
queries.stop()
assert(InvalidateInternalEntityCache==saved and player.GetAll==all)
assert(ents.FindByClass==replacement and stale("gone")[1].name=="gone")
ents.FindByClass=previous
_HOLYLIB=true
queries.start(settings)
assert(ents.FindByClass==previous and util.Compress==string.upper)
queries.stop()
debug.getinfo=info
print("Query, aliasing, fallback and codec cache tests passed")
