"""Build the independent research-only addon in a new directory."""
from pathlib import Path
import argparse
from shutil import copytree

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("destination", type=Path)
src = Path(__file__).resolve().parent
base = src.parents[1] / "addon"
out = parser.parse_args().destination.resolve()
if out.is_relative_to(base) or out.exists():
    parser.error("Choose a new directory outside the source addon")
copytree(base, out)
stride=(src/'stride.lua').read_text(encoding='utf-8').replace('function SSTLabStrideInstall','local function installActivity')
movement=(src/'movement.lua').read_text(encoding='utf-8').replace('function SSTLabMovementInstall','local function installMovement')
# No profiler inside the candidate under test.
a=movement.index('    if profile then')
b=movement.index('    if modifyUse then',a)
movement=movement[movement.index('local function moveCheck'):a]+movement[b:]
assert 'SSTBenchmark' not in movement
script=stride+'\n'+movement+"""
local key="SRCDSTurbo.Fast"
local a,m
local function reset()
    if m then m() m=nil end
    if a then a() a=nil end
end
local function enable()
    if not SRCDSTurbo or _HOLYLIB or a or m then return end
    local reason
    a,reason=installActivity(false)
    print("[Activity]",a and "active" or reason)
    m,reason=installMovement("moves",false)
    print("[Movement]",m and "active" or reason)
end
local function shutdown()
    reset()
    hook.Remove("InitPostEntity",key)
    hook.Remove("ShutDown",key)
end
hook.Add("ShutDown",key,shutdown)
hook.Add("InitPostEntity",key,function() timer.Simple(0,enable) end)
return shutdown
"""
p=out/'lua/autorun/server/srcds_turbo.lua'
t=p.read_text(encoding='utf-8')
def patch(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f"Unexpected addon revision at {old}")
    return text.replace(old, new)


t = patch(t, "local precise,compat", "local precise,compat,fastStop")
t = patch(t, "    queries.stop()", "    if fastStop then fastStop() fastStop=nil end\n    queries.stop()", 2)
t = patch(t, "    guard.start(c)", """    guard.start(c)
    if not _HOLYLIB and c.profile=="balanced" then
        fastStop=(function()
""" + script + """
        end)()
    end""")
p.write_text(t, newline="\n", encoding="utf-8")
