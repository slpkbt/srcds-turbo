"""Separate inter-player and post-player windows from phase-tagged perf traces."""
import bisect
from collections import Counter,defaultdict
import csv
import json
from math import ceil
from pathlib import Path
from random import Random
import sys
import report

EDGE={
    (1,2):"StartCommand to SetupMove",
    (2,3):"SetupMove to Move",
    (3,4):"Move to FinishMove",
    (4,5):"FinishMove to PlayerPostThink",
    (5,6):"PlayerPostThink to CalcMainActivity",
    (6,7):"CalcMainActivity to UpdateAnimation",
    (7,1):"UpdateAnimation to next player",
    (7,8):"Last UpdateAnimation to Think",
    (8,9):"Think to Tick",
    (9,10):"Tick to exercise",
    (10,11):"Explicit physics exercise",
    (11,0):"Explicit GLua exercise",
    (0,1):"After exercise to first player"
}
L="lua_shared.so"
E="engine.so"
S="server.so"
P="vphysics.so"
U="unmapped"
OTHER="other"
libs=[S,E,P,L,U,"libc.so.6","libtier0.so","datacache.so","libstdc++.so.6","dedicated.so","linux-vdso.so.1","gmsv_sstprobe_linux64.dll"]
groups=[S,E,P,L,U,OTHER]
DRAWS=4000
def analyze(base,look):
    row=json.loads((base/'row.json').read_text())
    meta,marks,samples=report.read_trace(base/"perf.tsv")
    t=meta['elapsed_ns']/1e9
    sec=round(t)
    if not marks or not (sec>=6 and abs(t-sec)<.10):raise ValueError("Need at least 6 near-complete second blocks")
    with (base/'profile.csv').open(encoding='utf-8-sig') as f:
        ticks=[float(r['thread_ms']) for r in csv.DictReader(f)]
    if len(ticks)!=row["sample_count"]:raise ValueError("Unexpected tick count")
    nt=len(ticks)
    n=len(samples)
    u=meta['user_us']/(meta['user_us']+meta['system_us'])
    mean=sum(ticks)/len(ticks)
    levels=Counter()
    transitions=Counter()
    for (ta,a),(tb,b) in zip(marks,marks[1:]):
        if (a,b) not in EDGE:raise ValueError((a,b))
        transitions[EDGE[a,b]]+=1
        levels[EDGE[a,b]]+=tb-ta
    mt=[x[0] for x in marks]
    def stage(stamp):
        ix=bisect.bisect_right(mt,stamp)
        if ix==0 or ix>=len(marks): return 'Boundary'
        return EDGE[marks[ix-1][1],marks[ix][1]]
    blocks=[Counter() for i in range(sec)]
    totals=Counter()
    symbols=Counter()
    resolved=Counter()
    for stamp,frames in samples:
        leaf,pc=frames[0]
        edge=stage(stamp)
        area=leaf if leaf in groups else OTHER
        part=blocks[min(sec-1,int(stamp*sec/meta["elapsed_ns"]))]
        sym,kind=look(leaf,pc) if leaf in libs else (leaf,'unknown')
        if kind=="named":
            resolved[leaf]+=1
            symbols[sym]+=1
        compact=sym.split('!',1)[-1].split('@',1)[0]
        modules=[x for x,v in frames]
        known=modules[:modules.index(U)] if U in modules else modules
        tags=['total', 'mod '+area,'edge '+edge, 'edge_leaf '+edge+' '+area]
        if leaf=="gmsv_sstprobe_linux64.dll":
            tags.append("sampler ELF leaf")
        if L in modules: tags.append("Lua frame visible")
        if L in known:tags.append("Lua before unknown")
        if L in modules or U in modules:tags.append("Lua or unknown frame")
        if L not in modules and U not in modules:tags.append("Neither Lua nor unknown frame")
        if L not in modules and U not in modules and "srcds" in modules:tags.append("Reached executable, no visible Lua")
        if L not in modules and U not in modules and leaf in (E,S,P):tags.append("Game modules, no visible Lua or unknown")
        if edge==EDGE[11,0] and L in modules:tags.append("Lua in explicit exercise")
        if edge==EDGE[11,0] and leaf==S:tags.append("Server in explicit exercise")
        if edge==EDGE[3,4] and leaf==E:tags.append("Engine in Move to FinishMove")
        if edge==EDGE[7,8] and leaf==P:tags.append("VPhysics after final UpdateAnimation")
        if edge in (EDGE[3,4],EDGE[4,5]) and L not in modules and U not in modules:
            tags.append("Move to PostThink, no visible Lua or unknown")
        if edge==EDGE[7,8] and L not in modules and U not in modules:tags.append("Post-player, no visible Lua or unknown")
        if kind=="named" and leaf=="libc.so.6" and compact in ("malloc","free","realloc","calloc","aligned_alloc","memalign","posix_memalign"):
            tags.append("Named libc allocation")
        if kind=="named" and leaf in ("libc.so.6","libtier0.so") and ("sleep" in compact.lower()):
            tags.append("Named sleep wrapper CPU")
        if kind=="named" and ("mutex" in compact.lower() or "lock" in compact.lower().replace("clock","")):
            tags.append("Named lock code CPU")
        if kind=="named" and leaf==L and compact.startswith(("lua_","luaL_","luaJIT_")):tags.append("Named Lua C API")
        if kind=="named" and leaf in (S,E,P):tags.append("Named game code")
        if leaf in (S,E,P):tags.append("All three game modules")
        if kind!="named" and leaf in (S,E,P):tags.append("Unnamed game code")
        if U in modules and len(modules)>=meta.get("depth",16):tags.append("Depth cap with unknown")
        if U not in modules and len(modules)>=meta.get("depth",16):tags.append("Depth cap with mapped frames")
        totals.update(tags)
        part.update(tags)
    rng=Random(2718)
    draws=[]
    if any(not block['total'] for block in blocks):raise ValueError('Empty sample block')
    for _ in range(DRAWS):
        ids=rng.choices(range(sec),k=sec)
        draws.append((ids,sum(blocks[i]['total'] for i in ids)))
    def band(k):
        p=totals[k]*u/n
        counts=[c[k] for c in blocks]
        if not totals[k]:
            return dict(n=0,pct=0,ms=0,band=None,low_resolution=True)
        v=sorted(u*sum(counts[i] for i in ids)/d for ids,d in draws)
        return dict(n=totals[k],pct=100*p,ms=mean*p,band=[100*v[ceil(.025*DRAWS)-1],100*v[ceil(.975*DRAWS)-1]],
                    low_resolution=totals[k]<25)
    if totals['edge Boundary']:
        transitions['Boundary']=0
    if sum(totals['edge '+k] for k in transitions)!=n: raise ValueError("Incomplete phase accounting")
    table={k:band(k) for k in sorted(totals) if not k.startswith('edge_leaf ')}
    by_edge={}
    for edge in transitions:
        by_edge[edge]=dict(visits=transitions[edge],wall_ms_per_tick=levels[edge]/nt/1e6,
                           stats=band('edge '+edge),
                           leaf_pct={area:100*u*totals['edge_leaf '+edge+' '+area]/n for area in groups})
    return dict(meta=meta,samples=n,mean_cpu_ms=mean,game_version=row.get("game_version"),active_bots=row['active_bots'],
                moving_bots=row['moving_bots'],ticks=len(ticks),system_pct=(1-u)*100,sections=table,events=by_edge,
                blocks=[{k:v for k,v in b.items() if not k.startswith('edge_leaf ')} for b in blocks],
                named_symbols=symbols,resolved_per_module=resolved)
def desc(s):
    if not s or s['n']==0:return "0 observed"
    return f"{s['ms']:.3f} ms · {s['pct']:.2f}% [{s['band'][0]:.2f}, {s['band'][1]:.2f}]"+(" *" if s['low_resolution'] else "")
def write(source,root,out):
    lookup,hashes=report.resolver(root,[],libs,False)
    profiles={name:analyze(source/name,lookup) for name in ('sandbox','darkrp','mixed')}
    out.mkdir(parents=True,exist_ok=True)
    (out/'windows.json').write_text(json.dumps(dict(profiles=profiles),separators=(",",":"),sort_keys=True)+"\n")
    md=["# Game-thread CPU between observed callbacks","",
        "One instrumented run per workload. **Shares of total game-thread CPU**, including system time in the denominator. "
        "These are observational profiles. Bootstrap intervals describe within-run sample dispersion only. "
        "They cannot establish a difference between variants or substitute for repeated trials.", "",
        "| Interrupted module | Sandbox | DarkRP | Mixed |","|---|---:|---:|---:|"]
    for name in groups:md.append("| "+name+" | "+" | ".join(desc(d['sections'].get('mod '+name)) for d in profiles.values())+" |")
    md.append("| System CPU | "+" | ".join(f"{d['system_pct']*d['mean_cpu_ms']/100:.3f} ms · {d['system_pct']:.2f}%" for d in profiles.values())+" |")
    md+=["","## Overlapping subsets","",
         "A row can overlap other rows. Named allocation, locking and sleep sites show CPU spent at resolvable instructions. "
         "They cannot measure allocation frequency, retained bytes, off-CPU blocking or all wrappers.", "",
         "| Observed subset | Sandbox | DarkRP | Mixed |","|---|---:|---:|---:|"]
    for key in ('Lua frame visible','Lua before unknown','Lua or unknown frame','Neither Lua nor unknown frame',
                'Reached executable, no visible Lua','Move to PostThink, no visible Lua or unknown','Post-player, no visible Lua or unknown',
                'Engine in Move to FinishMove','VPhysics after final UpdateAnimation','Lua in explicit exercise',
                'Server in explicit exercise','Named Lua C API','Named libc allocation','Named lock code CPU',
                'Named sleep wrapper CPU','All three game modules','Named game code','Unnamed game code',
                'Game modules, no visible Lua or unknown','Depth cap with mapped frames','Depth cap with unknown','sampler ELF leaf'):
        md.append("| "+key+" | "+" | ".join(desc(d['sections'].get(key)) for d in profiles.values())+" |")
    md+=["","## Callback intervals by workload","",
         "Each sample is assigned to its surrounding pair of consecutive phase markers. A row measures the entire interval. "
         "It includes other callbacks, C++ work and measurement code. The final player's UpdateAnimation to Think window is "
         "kept separate from transitions between players. A wall-clock interval can include intentional sleep. "
         "Only the CPU samples are apportioned in the table. Module columns are absolute percentages of total thread CPU.", ""]
    for name,d in profiles.items():
        md+=["### "+name.title(),"",
             f"{d['active_bots']} bots, {d['moving_bots']} moving, {d['ticks']} tick intervals and {d['samples']} user samples. "
             f"{d['mean_cpu_ms']:.4f} ms mean thread CPU per tick. "
             f"{d['meta']['voluntary']} voluntary and {d['meta']['involuntary']} involuntary context switches.", "",
             "| Interval | Occurrences | Estimated CPU per tick and share | Server | Engine | VPhysics | Lua library | Unmapped | Other |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for e in [*EDGE.values(),'Boundary']:
            if e not in d['events']:continue
            w=d['events'][e]
            md.append(f"| {e} | {w['visits']:,} | {desc(w['stats'])} | "+" | ".join(f"{w['leaf_pct'][k]:.2f}" for k in groups)+" |")
        md.append("")
    md+=["## Limits","",
         "The CPU estimate multiplies each leaf or group fraction by the user fraction from getrusage and the mean thread "
         "time from the matching CSV. Kernel time remains unassigned. The 95% percentile bands use 4,000 bootstrap draws with "
         "seed 2718 over whole approximately one-second blocks. Blocks are resampled within each run, preserving all "
         "samples in each block. Bands condition on the measured user fraction. Rare subsets with fewer than 25 samples "
         "are marked with an asterisk. A zero count does not establish zero cost.", "",
         "Visible Lua frames can include essential simulation called from Lua. Unmapped frames can contain JIT code or "
         "ambiguous stack data. The assigned sample fraction is conditional on the observed callchain. A capped or "
         "invalid chain can hide a caller. Even an intact frame-pointer chain can omit optimized or inlined work.", "",
         "The installed engine, server and physics libraries expose only a small subset of named instruction ranges. "
         "The phase boundaries do not identify broadphase, narrowphase, visibility, snapshots, allocator stalls, "
         "garbage collection or hook dispatch separately. Specific attribution requires a controlled change to the "
         "workload or instrumented engine symbols and tracepoints. A job queue alone cannot move calls that require "
         "live mutable player state and ordered Lua callbacks off-thread.", "",
         "This capture changes the workload by adding markers. Use a separate neutral-probe run for performance claims.",""]
    (out/'WINDOWS_CPU.md').write_text('\n'.join(md),encoding="utf8")
    print("Captured",len(profiles),"scenes",sum(d['samples'] for d in profiles.values()),"samples")
if __name__=="__main__":write(*map(Path,sys.argv[1:4]))
