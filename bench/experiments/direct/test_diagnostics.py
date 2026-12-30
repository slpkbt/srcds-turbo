"""Run the trace and timing controls in a separate LuaJIT state per case."""
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime


HERE = Path(__file__).resolve().parent


class DiagnosticTests(unittest.TestCase):
    def test_trace_dispatch(self):
        for folder in ["trace", "trace/hybrid"]:
            for sweeps in (2, 6):
                for status in ("equal", "mismatch", "engine_interface", "missing_function"):
                    with self.subTest(folder=folder, sweeps=sweeps, status=status):
                        vm = LuaRuntime()
                        vm.execute("print=function()end")
                        for name in ["test.lua", "prep.lua"]:
                            vm.execute((HERE/folder/name).read_text(encoding="utf8"), name="@"+name)
                        vm.globals().run(status, sweeps)

    def test_command_windows(self):
        vm = LuaRuntime()
        vm.execute((HERE/"movement_cpu.lua").read_text(encoding="utf8"))
        vm.execute("""
            local n,step=0,0
            local function move(self,p,x,y,z)
                assert(self==GAMEMODE and p==x and y==nil and z==42)
                n=n+1
                return nil,p,nil,42,nil
            end
            GAMEMODE=setmetatable({},{__index={Move=move}})
            system={IsLinux=function() return true end}
            SSTBenchmarkSample=function()step=step+1 return step, -1 end
            local calls,report={},nil
            hook={Add=function(k,_,f)calls[k]=f end,Remove=function(k)calls[k]=nil end}
            util={TableToJSON=function(t)report=t end}
            print=function()end
            SSTMoveWindow(8)
            local function result(p,...)
                assert(select("#",...)==5)
                local a,b,c,d,e=...
                assert(not a and p==b and not c and d==42 and not e)
            end
            for i=1,460 do
                calls.Tick()
                if i<460 then
                    for p=1,16 do
                        result(p,GAMEMODE:Move(p,p,nil,42))
                        calls.FinishMove(p)
                    end
                end
            end
            assert(n==459*16 and not next(calls) and not rawget(GAMEMODE,"Move"))
            assert(report.commands==6400 and report.samples==800)
            assert(report.overhead==800 and report.cpu==800 and report.lost==0)
            assert(report.bypass==0 and not report.replaced)
        """)
