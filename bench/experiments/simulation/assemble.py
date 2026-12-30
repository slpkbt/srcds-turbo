"""Create a research payload in an empty output directory, never in the addon."""
from pathlib import Path
import argparse
import subprocess
import sys


def patch(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Unexpected addon revision at {before}")
    return text.replace(before, after)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("destination", type=Path)
out = parser.parse_args().destination.resolve()
src = Path(__file__).resolve().parent
subprocess.run([sys.executable, "-B", src.parent/"assemble.py", out], check=True)
post = (src/"post/special/prep.lua").read_text(encoding="utf-8")
post = patch(post, 'require("sstcpp")', 'local installPost')
post = patch(post, "function SSTInstallPost(", "function installPost(")
path = out/"lua/autorun/server/srcds_turbo.lua"
data = patch(path.read_text(encoding="utf-8"), "local a,m\nlocal function reset()",
             post + """
local a,m,restorePost
local function reset()
    if restorePost then restorePost() restorePost=nil end""")
needle = '    print("[Movement]",m and "active" or reason)'
data = patch(data, needle, needle + """
    if not (a and m) then return end
    restorePost,reason=installPost("both",false)
    print("[Post]",restorePost and "active" or reason)""")
path.write_text(data, encoding="utf-8", newline="\n")
