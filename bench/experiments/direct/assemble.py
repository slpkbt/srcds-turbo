"""Assemble a research-only payload in a new output directory."""
import argparse
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("destination",type=Path)
parser.add_argument("--dispatch",action="store_true",help="Also enable guarded callback specialization")
args = parser.parse_args()
root = Path(__file__).resolve().parent
subprocess.run([sys.executable,"-B",root.parent/"assemble.py",args.destination],check=True)
p = args.destination/"lua/srcds_turbo/queries.lua"
body = p.read_text(encoding="utf-8")
wrapper = (root/"wrapper.lua").read_text(encoding="utf-8")
def replace_once(src,before,after):
    if src.count(before)!=1:
        raise RuntimeError(f"Unexpected source for {before}")
    return src.replace(before,after)
body = replace_once(body,"local recent = {}","local recent = {}\n    local spatialRefs")
body = replace_once(body,"if h.enabled then invalidate() end",
                    "if h.enabled then spatialRefs = nil invalidate() end")
needle = "        if stock(ents.FindByClass) then"
body = replace_once(body,needle,"\n".join("        "+line if line else "" for line in wrapper.splitlines())+"\n"+needle)
p.write_text(body,encoding="utf-8",newline="\n")
boot = args.destination/"lua/autorun/server/srcds_turbo.lua"
text = replace_once(boot.read_text(encoding="utf-8"),"    queries.start(c)",
                    '    queries.start(c)\n    print("[Direct] Live sphere", queries.stats().sphere == true)')
boot.write_text(text,encoding="utf-8",newline="\n")

if args.dispatch:
    folder = root/"dispatch"
    special = (folder/"hooksites.lua").read_text(encoding="utf-8")
    animate = (folder/"inline.lua").read_text(encoding="utf-8")
    special = replace_once(special,"function SSTHookSitesInstall()", "function installDispatch()")
    animate = replace_once(animate,"function SSTAnimationInstall(track)",
                           "local function installAnimation(track)")
    code = "local installDispatch\n"+special+"\n"+animate+"\n"
    text = replace_once(text, "local a,m\nlocal function reset()",
                        code+"""local a,m,undoDispatch,undoAnimation
local function reset()
    if undoDispatch then undoDispatch() undoDispatch=nil end
    if undoAnimation then undoAnimation() undoAnimation=nil end""")
    text = replace_once(text,'    print("[Movement]",m and "active" or reason)', """
    print("[Movement]",m and "active" or reason)
    if not (a and m) then return end
    undoAnimation,reason=installAnimation(false)
    print("[Animation]",undoAnimation and "active" or reason)
    undoDispatch,reason=installDispatch()
    print("[Arity]",undoDispatch and reason.target or reason)""")
    boot.write_text(text, encoding="utf-8", newline="\n")
