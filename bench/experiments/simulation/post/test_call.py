import pathlib,os
from lupa.luajit21 import LuaRuntime
here=pathlib.Path(__file__).resolve().parent
for n in [64,96,128]:
    vm=LuaRuntime()
    vm.execute((here/'timing_call.lua').read_text())
    vm.globals().n=n
    result=vm.execute("""
        local ticks=0
        local ready=false
        local index,players={},{}
        for i=1,n do players[i]={} index[players[i]]=i end
        local readings,panels={},{}
        local clock=0
        local calls={}
        hook={Add=function(key,name,fn) calls[key]=fn end,Remove=function(key,name)calls[key]=nil end}
        engine={TickCount=function()return ticks end}
        system={IsLinux=function()return true end}
        SSTBenchmarkSample=function()clock=clock+1 return clock end
        util={TableToJSON=function(t)return t end}
        print=function(_,data)panels[data.panel]=data end
        local gm={}
        GAMEMODE=gm
        function gm:FinishMove(p,a,b,c)
            assert(a==1 and not b and c==3)
            return nil,p,nil,42,nil
        end
        function gm:PlayerPostThink()end
        function gm:CalcMainActivity()return 2,6 end
        function gm:TranslateActivity()end
        function gm:UpdateAnimation(p)self:GrabEarAnimation(p)end
        function gm:GrabEarAnimation()end
        local original=gm.FinishMove
        function hook.Call(name,obj,...)return obj[name](obj,...)end
        local originalHook=hook.Call
        SSTObservePostCalls(index,n,function()return ready end,8)
        local function check(p,...)
            assert(select("#",...)==5)
            local a,b,c,d,e=...
            assert(not a and p==b and not c and d==42 and not e)
        end
        for i=1,251 do
            ticks=i ready=(ticks>=11)
            calls.Tick()
            if i<251 then
                for j,p in ipairs(players) do
                    calls.StartCommand(p)
                    check(p,hook.Call("FinishMove",gm,p,1,nil,3))
                    hook.Call("PlayerPostThink",gm,p)
                    local a,b=hook.Call("CalcMainActivity",gm,p)
                    assert(a==2 and b==6)
                    hook.Call("TranslateActivity",gm,p)
                    hook.Call("UpdateAnimation",gm,p)
                end
            end
        end
        local r=panels.post
        local count=240*n/8
        assert(r.commands==240*n and r.selected==count and r.rows==count and r.ticks==240)
        assert(r.first_tick==11 and r.last_tick==250 and r.missing==0 and r.interleaved==0 and r.changed==0)
        assert(panels.orders.values.FfPpCcTtUu==count and panels.inclusive.values.U==count)
        assert(hook.Call==originalHook and gm.FinishMove==original and next(calls)==nil)
        assert(panels.clock.read==1000 and panels.clock.empty==1000 and panels.clock.adjacent==1000)
        return r.selected
    """)
    print("PASS",n,result)
