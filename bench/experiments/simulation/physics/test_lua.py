"""Offline scenario bridge tests. Requires Lupa with LuaJIT 2.1."""
from pathlib import Path
import json
from lupa.luajit21 import LuaRuntime

here=Path(__file__).resolve().parent
for action in ("success","missing","stale","invalid","skipped","partial","empty","mismatch"):
    vm=LuaRuntime(unpack_returned_tuples=True)
    vm.globals().kind=action
    logs=[]
    vm.globals().record=lambda msg:logs.append(dict(msg.items()))
    vm.execute("""
        package.loaded.sstcpp=true
        util={TableToJSON=function(t)record(t)return "output" end}
        hook={Add=function(_,_,f)callback=f end,Remove=function()callback=nil end}
        tick=0
        engine={TickCount=function()return tick end}
        measuring=false
        finished=false
        cfg={props=kind=="empty" and 0 or 48}
        props={}
        for i=1,cfg.props do
            props[i]={entity={EntIndex=function()return i+128 end,GetCreationID=function()return i end},serial=i}
        end
        if kind=="stale" then props[1].serial=70 end
        if kind=="missing" then props[1]=nil props={} end
        IsValid=function()return true end
        SSTBenchmarkSample=os.clock
        print=function()end
        function SSTWorldProbe(ids,call)
            if kind=="invalid" then return false,"invalid" end
            assert(#ids==cfg.props*2 and call==tick)
            for i=1,cfg.props do assert(ids[2*i]==i and ids[2*i-1]==i+128) end
            return {active=112,fixtures=cfg.props,delta=kind=="mismatch" and 1 or 0,
                    a0M=tick%7,a0n=48,f1n=42,brute=20,sap=8}
        end
    """)
    vm.execute((here/"prep.lua").read_text())
    vm.execute((here/"atstart.lua").read_text())
    vm.execute("""
        callback()
        measuring=true
        for n=1,96 do
            tick=n
            if kind=="skipped" and n>1 then tick=tick+1 end
            if kind=="partial" and n>1 then finished=true end
            if callback then callback()end
            if callback then callback()end
        end
        assert(not callback)
    """)
    expected=dict(success="complete",missing="fixture_count",stale="stale",invalid="invalid",
                  skipped="skipped_tick",partial="incomplete",empty="complete",mismatch="mismatch")[action]
    assert len(logs)==4 and all(msg["status"]==expected for msg in logs)
    assert all(len(json.dumps(msg))<920 for msg in logs)
    if expected=="complete":
        assert logs[0]["active"]==112*96 and logs[2]["a0M"]==6 and logs[2]["a0n"]==48*96
print("PASS 8 diagnostic callback and rejection cases")
