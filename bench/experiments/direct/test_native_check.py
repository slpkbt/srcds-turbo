"""Exercise the diagnostic driver and its failure reporting with LuaJIT doubles."""
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime


SCRIPT = (Path(__file__).parent / "native_check.lua").read_text(encoding="utf8")
WORLD = r'''
local hooks, world, id = {}, {}, 0
hook = { Add=function(key, _, f) hooks[key]=f end, Remove=function(key) hooks[key]=nil end }
local v = {}
v.__index = v
function Vector(x,y,z) return setmetatable({x=x,y=y,z=z},v) end
function v.__add(a,b) return Vector(a.x+b.x,a.y+b.y,a.z+b.z) end
function v:DistToSqr(b) return (self.x-b.x)^2 + (self.y-b.y)^2 + (self.z-b.z)^2 end
function v:Length() return math.sqrt(self.x^2+self.y^2+self.z^2) end
function Angle(x,y,z) return {x=x,y=y,z=z} end
SOLID_BBOX, SOLID_NONE, SOLID_OBB, FSOLID_FORCE_WORLD_ALIGNED, FSOLID_NOT_SOLID = 2,0,3,64,4
local obj = {}
obj.__index = obj
local function make(class)
    id=id+1
    local o=setmetatable({class=class,id=id,pos=Vector(0,0,0),solid=0,flags=0,valid=true},obj)
    world[id]=o
    return o
end
function isentity(e) return getmetatable(e)==obj end
function IsValid(e) return isentity(e) and e.valid end
function obj:EntIndex() return self.id end
function obj:GetCreationID() return self.id+100 end
function obj:SetModel(m) self.model=m end
function obj:GetClass() return self.class end
function obj:SetPos(pos) self.pos=pos end
function obj:GetPos() return self.parent and self.parent:GetPos()+self.localpos or self.pos end
function obj:SetParent(p) self.parent=p end
function obj:GetParent() return self.parent end
function obj:SetLocalPos(v) self.localpos=v end
function obj:LocalToWorld(v) return self:GetPos()+v end
function obj:SetSolidFlags(v) self.flags=v end
function obj:GetSolidFlags() return self.flags end
function obj:SetCollisionBounds(lo,hi) self.lo,self.hi=lo,hi end
function obj:GetCollisionBounds() return self.lo,self.hi end
function obj:SetSolid(s) self.solid=s end
function obj:GetSolid() return self.solid end
function obj:Spawn() self.spawn=true end
function obj:Activate() assert(self.spawn) end
function obj:SetAngles(a) self.angles=a end
function obj:SetMoveType(m) self.move=m end
function obj:Remove()
    assert(self.valid and self.id>ambient)
    self.marked=true
    if not deferred then self.valid=false end
end
for i=1,ambient do
    make("player"):SetPos(Vector((i%100)*20,(i%50)*20,i%5))
end
local function reference(p,r)
    local t={}
    for i,e in ipairs(world) do
        if e.valid and e:GetPos():DistToSqr(p)<=r*r then t[#t+1]=e end
    end
    return t
end
ents = {FindInSphere=reference,Create=make}
constraint = {Weld=function(a,b)
    if bad=="weld" then return nil end
    return make("phys_constraint")
end}
local tick, done, prints, writes, full, line = 0,false,0,0
file = {Write=function(path,data)
    writes=writes+1
    assert(path=="fixture/native_check.json" and data=="full")
end}
util = {TraceHull=function() return {Hit=bad=="occupied"} end,IsInWorld=function() return true end,
    TableToJSON=function(t)
        if t.cases then full=t return "full" end
        line=t
        return "line"
    end}
function print(tag,data)
    assert(tag=="[NativeCheck]" and data=="line")
    prints=prints+1
end
local reused = {}
function SSTNativeSphere(p,r)
    local t = reference(p,r)
    if bad=="missing" then t[1]=nil return {} end
    if bad=="order" and #t>1 then t[1],t[2]=t[2],t[1] end
    if bad=="extra" and #t>0 then t[#t+1]=t[1] end
    if bad=="wrong_type" and #t>0 then t[1]=t[1].id end
    if bad=="keys" then t.extra=true end
    if bad=="throw" and r<0 then error("bad radius\nfrom native") end
    if bad=="aliases" then
        for k in pairs(reused) do reused[k]=nil end
        for i,v in ipairs(t) do reused[i]=v end
        return reused
    end
    if bad=="mutate" then p.y=p.y+1 end
    if bad=="arity" then return t,0 end
    return t
end
if bad=="absent" then SSTNativeSphere=nil end
if bad=="same" then SSTNativeSphere=ents.FindInSphere end
'''
DRIVE = r'''
-- The diagnostic must continue using the original function.
ents.FindInSphere = function() error("post-install wrapper") end
local r = SSTCheckNative(Vector(0,0,0),{id="fixture",bots=64,props=48},"fixture/",
                         function() return tick,done end)
for i=1,95 do
    tick=i
    for _,e in ipairs(world) do if e.marked then e.valid=false end end
    if bad=="partial" and i==53 then done=true end
    if not hooks.Think then break end
    local count = r.queries
    hooks.Think()
    if hooks.Think then hooks.Think() end
    assert(r.queries-count<=3)
end
assert(prints==1 and writes==1 and not hooks.Think and not hooks.ShutDown)
assert(full==r and line.status==r.status and not line.cases)
for i,e in ipairs(world) do assert(e.valid==(i<=ambient)) end
return r
'''


class NativeCheckTest(unittest.TestCase):
    def simulate(self,bad="",ambient=64,deferred=False):
        rt = LuaRuntime()
        rt.globals().bad = bad
        rt.globals().ambient = ambient
        rt.globals().deferred = deferred
        return rt.execute("\n".join((WORLD,SCRIPT,DRIVE)))

    def test_stock_and_coverage(self):
        r = self.simulate(ambient=2048,deferred=True)
        self.assertEqual(r.status,"ok")
        self.assertEqual(r.max_ref,2048)
        self.assertEqual(r.created,r.removed)
        self.assertGreater(r.fixture_hits,0)
        self.assertEqual(len(r.cases),r.queries)
        by_tag = {q.tag:q for q in r.cases.values()}
        self.assertEqual(len(by_tag),r.queries)
        self.assertTrue(all("mixed_"+str(i) in by_tag for i in range(1,17)))
        self.assertLess(by_tag["radius_1"].radius,0)
        self.assertLess(by_tag["large_negative"].center[1],0)
        self.assertTrue(by_tag["moved_to"].fixture)
        self.assertFalse(by_tag["moved_from"].fixture)
        self.assertTrue(by_tag["parent_new"].fixture)
        self.assertTrue(by_tag["replacement"].fixture)
        self.assertGreater(by_tag["remove_immediate"].reference,by_tag["remove_next"].reference)
        print(f"diagnostic frames={r.frames} queries={r.queries} created={r.created}")

    def test_results(self):
        for bad,field in (("order","order_mismatch"),("extra","extra"),("missing","missing"),
                          ("aliases","aliases"),("keys","invalid"),("wrong_type","invalid"),
                          ("mutate","invalid"),("arity","invalid")):
            with self.subTest(bad=bad):
                r = self.simulate(bad)
                self.assertEqual(r.status,"mismatch")
                self.assertTrue(r.first)
                self.assertGreater(r[field],0)
                if bad=="order":
                    self.assertEqual(r.set_mismatch,0)

    def test_errors_and_cleanup(self):
        for bad,expected in (("partial","partial"),("absent","missing"),("same","error"),
                             ("weld","error"),("occupied","error"),("throw","error")):
            with self.subTest(bad=bad):
                r = self.simulate(bad)
                self.assertEqual(r.status,expected)
                if expected=="error":self.assertTrue(r.first_error)
                if bad=="throw":
                    self.assertEqual(r.errors,3)
                    self.assertIn("bad radius from native",r.first_error)


if __name__ == "__main__":
    unittest.main()
