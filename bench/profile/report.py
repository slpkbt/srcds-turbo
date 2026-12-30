"""Decode the Linux game-thread profiler without inferring function names across gaps."""
import bisect
import hashlib
import json
import sysconfig
from pathlib import Path
import re
import subprocess
import sys

def counters(items):
    return {k:int(v) for k,v in (item.split("=",1) for item in items)}

def read_trace(source):
    marks, samples = [], []
    names={0: "unmapped"}
    with source.open(encoding="utf8") as f:
        magic,*fields=next(f).rstrip().split("\t")
        if magic!="sst-sample-v1":
            raise ValueError("Not a benchmark sampler capture")
        data=counters(fields)
        for line in f:
            kind,*fields=line.rstrip().split("\t")
            if kind=="end":
                data.update(counters(fields))
                if f.read(): raise ValueError("Unexpected records after footer")
                break
            if kind=="t":
                stamp,number=map(int,fields)
                if stamp<0 or stamp>data["elapsed_ns"] or (marks and stamp<marks[-1][0]):raise ValueError("Timestamp order")
                marks.append((stamp,number))
            elif kind=="m":
                ident,name=fields
                if not re.fullmatch("[A-Za-z0-9_+.-]{1,190}",name) or name.startswith("."):
                    raise ValueError("Expected an ELF basename")
                if int(ident) in names: raise ValueError("Repeated module ID")
                names[int(ident)]=name
            elif kind=="s":
                stamp=int(fields[0])
                if samples and samples[-1][0]>stamp: raise ValueError("Sample order")
                frames=[]
                for field in fields[1:]:
                    k,v=field.split(":")
                    frames.append((names[int(k)],int(v,16)))
                if not frames or stamp<0 or stamp>data["elapsed_ns"]: raise ValueError("Bad sample")
                samples.append((stamp,frames))
            else:raise ValueError("Unexpected record")
    if (not samples or data.get("valid")!=1 or len(samples)!=data["count"]
        or data["missed_marks"]!=0 or data["used"]>data["capacity"]-4096):
        raise ValueError("Missing, empty, truncated or overfull capture. Raise SST_PERIOD_NS.")
    return data,marks,samples

def paths_for(root,extra):
    libdir=Path(sysconfig.get_config_var("LIBDIR") or sys.base_prefix)
    return [*extra,root/"bin/linux64",root/"garrysmod/lua/bin",root/"linux64",root,
            libdir,libdir/sysconfig.get_config_var("MULTIARCH")]

def symbol_table(path,dynamic=False):
    if not path:return [],[]
    args=["nm","-n","-S","-C","--defined-only"]
    if dynamic:args.append("-D")
    result=subprocess.run([*args,"--",path],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          text=True,errors="replace")
    functions=[]
    for line in result.stdout.splitlines():
        fields=line.split(maxsplit=3)
        if len(fields)!=4 or fields[2] not in ("T","t","W","w","i","I"):continue
        try:start,size=int(fields[0],16),int(fields[1],16)
        except ValueError:continue
        if size: functions.append((start,start+size,fields[3]))
    if not functions and not dynamic:return symbol_table(path,True)
    functions.sort()
    return [row[0] for row in functions],functions

def unwind_ranges(path):
    if not path:return [],[]
    result=subprocess.run(["readelf","--debug-dump=frames-interp","--",path],
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,errors="replace")
    pairs=sorted((int(a,16),int(b,16)) for a,b in re.findall(r"\bFDE\b[^\n]*?\bpc=([A-Fa-f0-9]+)\.\.([A-Fa-f0-9]+)",result.stdout))
    return [a for a,b in pairs],pairs

def resolver(root,extra,names,unwind):
    tables={}
    files={}
    for name in names:
        if name=="unmapped":continue
        # The runner swaps out the benchmark DLL after exit. Never hash a later launch.
        folders=extra if name=="gmsv_sstprobe_linux64.dll" else paths_for(root,extra)
        path=next((p/name for p in folders if (p/name).is_file()),None)
        if path:
            files[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        sym=symbol_table(path)
        fde=unwind_ranges(path) if unwind and name in (
            "server.so","engine.so","vphysics.so","lua_shared.so","tier0.so","libtier0.so",
            "datacache.so","dedicated.so","studiorender.so","materialsystem.so","vstdlib.so"
        ) else ([],[])
        tables[name]=(sym,fde)
    pages={}
    def lookup(name,pc):
        if name=="unmapped": return name,"unknown"
        (starts,functions),(rstarts,ranges)=tables[name]
        i=bisect.bisect_right(starts,pc)-1
        if i>=0 and functions[i][0]<=pc<functions[i][1]:
            return f"{name}!{functions[i][2]}","named"
        j=bisect.bisect_right(rstarts,pc)-1
        if j>=0 and ranges[j][0]<=pc<ranges[j][1]:
            return f"{name}!unwind-group-{j+1}","unwind"
        # Labels for unresolved sites carry no address. They are local to this decode.
        bucket=pages.setdefault((name,pc//4096),len(pages)+1)
        return f"{name}!anonymous-group-{bucket}","page"
    return lookup,files
