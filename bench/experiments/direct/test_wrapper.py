"""Offline contract tests for the assembled direct sphere wrapper.

Only the engine and native query are doubles. The production query lifecycle,
the inserted wrapper and the assembly path are the same as in a direct trial.
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from lupa.luajit21 import LuaRuntime


HERE = Path(__file__).resolve().parent
MOCK = r'''
local function pack(...) return {n=select("#",...), ...} end
local V = {}
local function vector(x,y,z) return setmetatable({x=x,y=y,z=z},V) end
function isvector(p) return getmetatable(p)==V end
function IsValid(e) return e and e.valid end
local function finite(n) return type(n)=="number" and n==n and math.abs(n)<=3.402823466e38 end

local p = vector(0,0,0)
local a,b,world = {id=9,x=2,valid=true},{id=2,x=6,valid=true},{id=0,x=20,valid=false}
local entities, order = {[9]=a,[2]=b,[0]=world}, {9,2,0}
local count = {native=0,cold=0,warm=0,resolve=0,stock=0,invalidate=0,class=0,rejected=0}
local args,unresolved,unavailable,onQuery,throwStock
local function ids(x,y,z,r)
    local out = {}
    for _,id in ipairs(order) do
        local dx = math.max(0,math.abs(x-entities[id].x)-(entities[id].extent or 0))
        if dx*dx+y*y+z*z < r*r then out[#out+1]=id end
    end
    return out
end
local function lookup(id)
    count.resolve=count.resolve+1
    if unresolved==id then return {valid=false} end
    return entities[id]
end
local function original(...)
    count.stock=count.stock+1
    args=pack(...)
    if throwStock then error("stock argument error",0) end
    local c,r=...
    if args.n~=2 or not isvector(c) or not finite(r)
        or not finite(c.x) or not finite(c.y) or not finite(c.z) then
        return "original",nil,42
    end
    local out = ids(c.x,c.y,c.z,r)
    for i,id in ipairs(out) do out[i]=entities[id] end
    return out
end
local function invalidate(...)
    count.invalidate=count.invalidate+1
    return ...
end
local function byClass()
    count.class=count.class+1
    return {entities[9]}
end
local function native(x,y,z,r,refs)
    count.native=count.native+1
    assert(type(refs)=="table")
    if unavailable or not finite(x) or not finite(y) or not finite(z) or not finite(r) then
        count.rejected=count.rejected+1
        return nil
    end
    -- spatial.cpp walks live geometry every time. A single absent reference
    -- requests translation of the entire ordered list, including cached IDs.
    local indices = ids(x,y,z,r)
    local hits = {}
    for i,id in ipairs(indices) do
        if refs[id]==nil then
            count.cold=count.cold+1
            return indices,true
        end
        hits[i]=refs[id]
    end
    count.warm=count.warm+1
    if onQuery then onQuery() end
    return hits
end

Entity,InvalidateInternalEntityCache=lookup,invalidate
ents={FindInSphere=original,FindByClass=byClass}
player,util,engine={},{},{TickCount=function() return 17 end}
SSTSpatial={query=native}
local info=debug.getinfo
debug.getinfo=function(f,what)
    if f==original or f==lookup or f==byClass then return {what="C"} end
    return info(f,what)
end
local function start()
    queries.start({queries=true})
    assert(queries.stats().sphere==true and ents.FindInSphere~=original)
    return ents.FindInSphere
end
local function check(t,...)
    assert(type(t)=="table" and #t==select("#",...),"wrong number of hits")
    for i=1,#t do assert(t[i]==select(i,...),"wrong object at position "..i) end
end
'''


class DirectWrapperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as temp:
            addon = Path(temp) / "assembled"
            subprocess.run([sys.executable, "-B", str(HERE / "assemble.py"), str(addon)], check=True)
            cls.source = (addon / "lua/srcds_turbo/queries.lua").read_text(encoding="utf8")

    def exercise(self, case):
        vm = LuaRuntime()
        vm.globals().queries = vm.execute(self.source)
        vm.execute(MOCK + "\n" + case)

    def test_live_geometry_order_and_fresh_arrays(self):
        self.exercise(r'''
        local find=start()
        local first=find(p,10)
        check(first,a,b)
        first[1],first[2],first[3]=false,nil,"caller"
        local nextList=find(p,10)
        assert(first~=nextList)
        check(nextList,a,b)
        assert(count.cold==1 and count.warm==1 and count.resolve==2)
        a.x=50
        check(find(p,10),b)
        check(find(vector(50,0,0),1),a)
        check(find(vector(50,-4,7),1))
        a.x=2
        order={2,9,0}
        check(find(p,-10),b,a)
        check(find(p,0))
        assert(count.resolve==2 and count.cold==1)
        check(find(p,25.5),b,a,world)
        check(find(p,25.5),b,a,world)
        assert(count.resolve==5 and count.cold==2 and count.native==9)
        assert(count.stock==0 and count.invalidate==0)
        ''')

    def test_changed_bounds_without_id_or_tick_change(self):
        self.exercise(r"""
        local find=start()
        check(find(p,10),a,b)
        a.x=12
        a.extent=2
        check(find(p,10),b)
        a.extent=3
        check(find(p,10),a,b)
        a.extent=1
        check(find(p,10),b)
        assert(count.native==4 and count.warm==3 and count.resolve==2)
        assert(count.stock==0 and count.invalidate==0)
        """)

    def test_reused_id_and_class_cache_invalidation(self):
        self.exercise(r'''
        local find=start()
        local first=find(p,10)
        check(first,a,b)
        check(ents.FindByClass("prop"),a)
        check(ents.FindByClass("prop"),a)
        assert(count.class==1)
        local replacement={id=9,x=4,valid=true}
        a.valid=false
        entities[9]=replacement
        local ret=pack(InvalidateInternalEntityCache("replacement",nil,9))
        assert(count.invalidate==1 and ret.n==3 and ret[1]=="replacement" and ret[2]==nil and ret[3]==9)
        check(find(p,10),replacement,b)
        check(find(p,10),replacement,b)
        check(first,a,b)
        check(ents.FindByClass("prop"),replacement)
        assert(count.class==2 and count.cold==2 and count.warm==1 and count.stock==0)
        ''')

    def test_reentrant_invalidation_discards_old_result(self):
        self.exercise(r'''
        local find=start()
        check(find(p,10),a,b)
        local replacement={id=9,x=3,valid=true}
        onQuery=function()
            onQuery=nil
            entities[9]=replacement
            InvalidateInternalEntityCache()
        end
        check(find(p,10),replacement,b)
        assert(count.stock==1 and count.invalidate==1)
        check(find(p,10),replacement,b)
        assert(count.cold==2 and count.stock==1)
        ''')

    def test_native_decline_and_unresolved_id(self):
        self.exercise(r'''
        local find=start()
        unavailable=true
        check(find(p,10),a,b)
        assert(count.stock==1 and count.resolve==0 and count.rejected==1)
        unavailable=false
        unresolved=2
        check(find(p,10),a,b)
        assert(count.stock==2 and count.resolve==2)
        unresolved=nil
        check(find(p,10),a,b)
        check(find(p,10),a,b)
        assert(count.stock==2 and count.cold==2 and count.warm==1)
        ''')

    def test_install_conflicts(self):
        for conflict in ("SSTSpatial=nil", "SSTSpatial={query=false}", "_HOLYLIB=true",
                         "InvalidateInternalEntityCache=nil", "Entity=function() end",
                         "ents.FindInSphere=function() return {'third party'} end"):
            with self.subTest(conflict=conflict):
                self.exercise(conflict + r'''
                local saved=ents.FindInSphere
                queries.start({queries=true})
                assert(not queries.stats().sphere and ents.FindInSphere==saved)
                queries.stop()
                assert(ents.FindInSphere==saved)
                ''')
        self.exercise(r'''
        queries.start({queries=false})
        assert(not queries.stats().sphere and ents.FindInSphere==original)
        ''')

    def test_late_conflicts_stop_and_reload(self):
        self.exercise(r'''
        local old=start()
        check(old(p,10),a,b)
        _HOLYLIB=true
        check(old(p,10),a,b)
        _HOLYLIB=nil
        Entity=function() error("foreign resolver") end
        check(old(p,10),a,b)
        Entity=lookup
        local wrappedInvalidate=InvalidateInternalEntityCache
        InvalidateInternalEntityCache=function() end
        check(old(p,10),a,b)
        InvalidateInternalEntityCache=wrappedInvalidate
        assert(count.native==1 and count.stock==3)
        queries.stop()
        assert(ents.FindInSphere==original and InvalidateInternalEntityCache==invalidate)
        assert(not queries.stats().sphere)
        local fresh=start()
        check(old(p,10),a,b)
        check(fresh(p,10),a,b)
        assert(count.stock==4 and count.native==2 and count.cold==2)
        local foreign=function() return "third party" end
        ents.FindInSphere,InvalidateInternalEntityCache=foreign,foreign
        queries.stop()
        queries.stop()
        assert(ents.FindInSphere==foreign and InvalidateInternalEntityCache==foreign)
        check(fresh(p,10),a,b)
        assert(count.native==2 and count.stock==5)
        ''')

    def test_argument_forwarding_and_nonfinite_values(self):
        self.exercise(r'''
        local find=start()
        local function forwarded(...)
            local input=pack(...)
            local out=pack(find(...))
            assert(out.n==3 and out[1]=="original" and out[2]==nil and out[3]==42)
            assert(args.n==input.n)
            for i=1,input.n do
                assert(args[i]==input[i] or args[i]~=args[i] and input[i]~=input[i])
            end
        end
        forwarded(nil,10)
        forwarded({x=0,y=0,z=0},10)
        forwarded(p,nil)
        forwarded(p,"10")
        forwarded(p,false)
        forwarded(p,10,nil,7)
        assert(count.native==0 and count.stock==6)
        for _,bad in ipairs({0/0,math.huge,-math.huge,1e99}) do
            forwarded(p,bad)
            forwarded(vector(bad,1,1),10)
            forwarded(vector(1,bad,1),10)
            forwarded(vector(1,1,bad),10)
        end
        assert(count.rejected==16 and count.stock==22 and count.resolve==0)
        throwStock=true
        local ok,msg=pcall(find,p,"bad radius")
        assert(not ok and msg=="stock argument error")
        ''')


if __name__ == "__main__":
    unittest.main()
