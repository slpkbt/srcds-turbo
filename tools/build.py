"""Reproducible cross builds using Zig's Clang and libc++."""
from pathlib import Path
import argparse, os, subprocess
ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / 'VERSION').read_text().strip()

def build(target, out, tests=False):
    win = target == "win64"
    triple = "x86_64-windows-gnu" if win else "x86_64-linux-gnu.2.28"
    out.mkdir(exist_ok=True,parents=True)
    dest = out / (("native_tests.exe" if win else "native_tests") if tests
                  else f"gmsv_srcds_turbo_{target}.dll")
    cmd = ["zig","c++","-std=c++20","-target",triple,"-O2","-g0","-s",
           "-fvisibility=hidden","-Wall","-Wextra","-Wpedantic",
           '-DTURBO_VERSION="' + VERSION + '"', "-Inative"]
    if tests:
        cmd += ["tests/native_tests.cpp"]
    else:
        cmd += ["-shared","native/module.cpp"]
        cmd += ["-lwinmm"] if win else ["-ldl","-pthread","-fPIC"]
    if not win:
        cmd += ["-Wl,--build-id=none"]
    print("Building",dest,flush=True)
    subprocess.run(cmd+["-o",str(dest.resolve())],cwd=ROOT,check=True)
    return dest

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target",choices=["win64","linux64","all"],default="all")
    parser.add_argument("--out",type=Path,default=ROOT/"build")
    parser.add_argument("--tests",action="store_true")
    args=parser.parse_args()
    for platform in (["win64","linux64"] if args.target=="all" else [args.target]):
        build(platform,args.out,args.tests)
