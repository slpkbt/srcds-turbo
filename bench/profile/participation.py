"""Quantify observed Lua stack participation. An overlap is not a removable workload."""
import csv
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
import report
import re

L="lua_shared.so"
S="server.so"
U="unmapped"
NAMES=("sandbox","darkrp","mixed")
ROOT,LIB,OUT=map(Path,sys.argv[1:4])
resolve,hashes=report.resolver(LIB,[],[L,S],True)
is_api=re.compile(r"^lua_shared\.so!lua(?:_|L_|JIT_)\w+").match
def examine(name):
    base=ROOT/name
    meta,marks,samples=report.read_trace(base/"perf.tsv")
    row=json.loads((base/"row.json").read_text())
    with (base/"profile.csv").open(encoding="utf-8-sig") as f:
        ticks=[float(r['thread_ms']) for r in csv.DictReader(f)]
    if (not ticks or len(ticks)!=row["sample_count"] or not 0.975<sum(ticks)*1e6/meta["thread_ns"]<1.025):
        raise ValueError("Mismatched profile.csv and sampler")
    if not marks or not meta["chains"] or meta.get("depth")!=64:
        raise ValueError("Expected a marked capture with up to 64 frames")
    if not row.get("clean_exit") or not row.get("shutdown_hook") or row.get("exit_code")!=0:
        raise ValueError("Incomplete session "+name)
    if row.get("variant")!="vanilla" or row.get("kind")!=name or row["bots"]!=row["active_bots"]:
        raise ValueError("Unexpected workload "+name)
    n=len(samples)
    depth=meta.get("depth",16)
    mean=sum(ticks)/len(ticks)
    u=meta['user_us']/(meta['user_us']+meta['system_us'])
    a=Counter()
    api,api_self,group,forward,backward=[Counter() for i in range(5)]
    phase_counts=Counter()
    first_edge_phases=defaultdict(Counter)
    by_phase=defaultdict(Counter)
    index=phase=0
    for ns,frames in samples:
        while index<len(marks) and marks[index][0]<=ns:
            phase=marks[index][1]
            index+=1
        phase_counts[phase]+=1
        names=[m for m,p in frames]
        l=L in names
        un=U in names
        s=S in names
        frm=[resolve(m,p)[0] if m in (L,S) else m for m,p in frames]
        pairs=list(zip(names,names[1:]))
        ls=[i for i,pair in enumerate(pairs) if pair==(S,L)]
        sl=[i for i,pair in enumerate(pairs) if pair==(L,S)]
        for occ,grp in ((ls,forward),(sl,backward)):
            if occ:
                ix=occ[0]
                pair=f"{frm[ix+1]} -> {frm[ix]}"
                grp[pair]+=1
                if grp is forward:first_edge_phases[pair][phase]+=1
        seen_api={z for z in frm if is_api(z)}
        api.update(seen_api)
        if is_api(frm[0]):api_self[frm[0]]+=1
        if names[0]==L: group["in_lua_shared"]+=1
        elif l and names[0]==S:group["in_server_below_lua"]+=1
        elif l:group["other_below_lua"]+=1
        elif un:group["unknown_in_stack_no_lua"]+=1
        else:group["no_lua_or_unknown_visible"]+=1
        for label,flag in {
           "lua_leaf":names[0]==L, "unknown_leaf":names[0]==U, "lua_any":l,
           "lua_any_or_unresolved_leaf":l or names[0]==U,
           "lua_any_or_any_unknown":l or un, "both_modules":l and s,
           "direct_lua_to_server":ls,"direct_server_to_lua":sl,
           "bidirectional":ls and sl, "api_leaf":is_api(frm[0]),
           "api_any":seen_api, "pcall_any": L+"!lua_pcall" in seen_api,
           "rawgeti_any":L+"!lua_rawgeti" in seen_api,
           "at_depth_cap":len(frames)>=depth, "lua_at_depth_cap":l and len(frames)>=depth,
           "cap_without_lua_or_unknown":len(frames)>=depth and not l and not un,
           "all":True,
        }.items():
            if flag:
                a[label]+=1
                by_phase[phase][label]+=1
    if sum(group.values())!=n: raise ValueError("Observation partition failed")
    def share(k):
        f=u*k/n
        return dict(n=k,user_pct=round(100*k/n,4),thread_pct=round(100*f,4),
                    ms_tick=round(mean*f,6),speedup_if_eliminated=round(1/(1-f),5) if f<1 else None)
    def ranked(c):return {k:share(v) for k,v in c.most_common()}
    if not a["lua_any"]:
        raise ValueError("No observed Lua frames in marked capture")
    def sensitivity(k):
        f=u*k/n
        return dict(**share(k),required_removed_pct=round(100/(3*f),2) if f else None,
                 additional_thread_pct=max(0,round(100/3-100*f,4)),
                 cap_if_all_system_included=round(1/(u-f),5) if u>f else None,
                 required_factor_if_feasible=round(f/(f-1/3),4) if f>1/3 else None)
    data=dict(samples=n,ticks=len(ticks),stack_cap=depth,elapsed_s=round(meta['elapsed_ns']/1e9,4),
              edge_phases={k:dict(c) for k,c in first_edge_phases.items()},
              markers=dict(Counter(code for _,code in marks)),phase={k:ranked(v) for k,v in sorted(by_phase.items())},active_bots=row["active_bots"],moving_bots=row["moving_bots"],
              mean_ms=round(mean,6),system_pct=round(100*(1-u),4),
              sample_coverage=round(n*meta['period_ns']/(u*meta['thread_ns']),5),
              disjoint=ranked(group),overlaps=ranked(a),
              counterfactuals={k:sensitivity(a[k]) for k in ("lua_leaf","lua_any","lua_any_or_any_unknown")},
              top_lua_to_server=ranked(forward),top_server_to_lua=ranked(backward),
              api_any=ranked(api),api_leaf=ranked(api_self),
              sha256={file:hashlib.sha256((base/file).read_bytes()).hexdigest() for file in ("perf.tsv","profile.csv")})
    print(name,n,"samples",row["moving_bots"],"moving")
    return data

results={name:examine(name) for name in NAMES}
OUT.mkdir(exist_ok=True,parents=True)
(OUT/'participation.json').write_text(json.dumps(dict(modules=hashes,profiles=results),separators=(",",":"))+'\n')
lines=[
    "# Lua participation in three instrumented profiles", "",
    "One instrumented Vanilla process per scene. Tick counts and activity are listed below. "
    "Linux software CPU-clock sampling of the game thread, user mode only. The elapsed CPU values belong "
    "to these diagnostic captures. Use the neutral probe for comparisons.", "",
    "| Scene | Samples | CPU per tick, ms | Lua library leaf | Lua anywhere | Lua → server edge | Named Lua API anywhere | Unmapped leaf | Depth cap |",
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
for name,d in results.items():
    def value(key):return f"{d['overlaps'].get(key,{}).get('thread_pct',0):.2f}%"
    vals=[value(key) for key in ("lua_leaf","lua_any","direct_lua_to_server","api_any","unknown_leaf")]
    lines.append(f"| {name} | {d['samples']} | {d['mean_ms']:.4f} | "+" | ".join(vals)+f" | {d['overlaps'].get('at_depth_cap',{}).get('user_pct',0):.1f}% |")
lines+=["","All percentages except depth cap are estimated **whole-thread** shares. Depth cap counts sample records. "
         "The user fraction of thread time comes from getrusage. Every estimate includes unmapped leaves in its denominator. "
         "Columns overlap. The Lua library includes the VM and other code. "
         "An edge is a pair of adjacent frames in an observed caller chain. A Lua → server edge means a server "
         "frame appears immediately below a lua_shared frame. A named Lua API requires an explicit sized ELF symbol. "
         "These are counts of interrupted samples, never invocation counts.", "",
         "## Disjoint observations", "",
         "| Scene | In lua_shared | In server below Lua | Elsewhere below Lua | Unknown frame, no Lua | Other user frames | System time |",
         "|---|---:|---:|---:|---:|---:|---:|"]
for name,d in results.items():
    vals=[f"{d['disjoint'].get(k,{}).get('thread_pct',0):.3f}%" for k in ('in_lua_shared','in_server_below_lua','other_below_lua','unknown_in_stack_no_lua','no_lua_or_unknown_visible')]
    lines.append(f"| {name} | "+" | ".join(vals)+f" | {d['system_pct']:.3f}% |")
lines+=["","## Conditional Amdahl limits", "",
        "Each calculation uses the observed fraction f of the whole game-thread CPU. "
        "Removing it entirely gives 1/(1−f). To reach 1.50×, at least one third of baseline CPU has to disappear. "
        "The final hypothetical includes every observed Lua-related stack plus every chain containing an unknown frame, counted once. "
        "Neither model says these samples could actually be eliminated. A Lua call that reaches simulation can perform mandatory work.", "",
        "| Scene | Remove Lua library leaves | Remove all observed Lua stacks | Required removal of that category | Remove Lua or unknown stacks |",
        "|---|---:|---:|---:|---:|"]
for name,d in results.items():
    c=d['counterfactuals']
    lines.append(f"| {name} | {c['lua_leaf']['speedup_if_eliminated']:.3f}× | {c['lua_any']['speedup_if_eliminated']:.3f}× | {c['lua_any']['required_removed_pct']:.1f}% | {c['lua_any_or_any_unknown']['speedup_if_eliminated']:.3f}× |")
lines+=["","The callchain depth is finite. Frames beyond it, JIT traces, imperfect frame-pointer walks, "
        "inlined code, kernel work and Lua-driven state changes outside a call can alter attribution. The conditional limits "
        "therefore cannot establish a hard upper bound on all possible optimizations. Compare dedicated DWARF and phase-tag "
        "profiles with the same workload before assigning meaning to any unnamed group.", "",
        "## Symbols and repeated groups", "",
        "Every entry below counts samples that contain at least one corresponding named API. The same sample may appear in several rows.", "",
        "| Public API | Sandbox | DarkRP | Mixed |","|---|---:|---:|---:|"]
for api in ("lua_rawgeti","lua_rawseti","lua_type","lua_pcall","lua_settable","lua_pushnumber","lua_newuserdata"):
    vals=[str(d["api_any"].get(L+"!"+api,{}).get("n",0)) for d in results.values()]
    lines.append(f"| {api} | "+" | ".join(vals)+" |")
lines+=["","For the first Lua → server edge per sample, the two most frequent Mixed pairs are shown as anonymous unwind ranges "
        "below. A range may cover several semantic operations. The address alone cannot identify a query or game operation.", "",
        "| ELF unwind range pair | Sandbox | DarkRP | Mixed |","|---|---:|---:|---:|"]
for pair in list(results['mixed']['top_lua_to_server'])[:2]:
    vals=[str(d["top_lua_to_server"].get(pair,{}).get("n",0)) for d in results.values()]
    lines.append(f"| \x60{pair}\x60 | "+" | ".join(vals)+" |")
lines+=["","A future controlled diagnostic could mark each query class inside the already bracketed GLua exercise. "
        "Correlate these windows with the observed edge counts and verify that mark cost did not materially distort the untagged control. "
        "Do not assign the full cost of a stack that traverses a Lua binding to Lua dispatch.", ""]
lines+=["## Capture checks", "",
        "| Scene | Seconds | Ticks | Active | Moved | Depth | Period coverage | Activity |",
        "|---|---:|---:|---:|---:|---:|---:|---|"]
for name,d in results.items():
    status="Movement check passed" if d["active_bots"]==d["moving_bots"] else "Movement failed"
    lines.append(f"| {name} | {d['elapsed_s']:.2f} | {d['ticks']} | {d['active_bots']} | {d['moving_bots']} | {d['stack_cap']} | {d['sample_coverage']:.3f} | {status} |")
if any(d["markers"] for d in results.values()):
    labels=['After Lua exercise','StartCommand','SetupMove','Move','FinishMove','PlayerPostThink','CalcMainActivity','UpdateAnimation','Think','Tick','Physics exercise','GLua exercise']
    lines+=["","## Last phase marker before interruption","",
            "The captured phase lasts until the next marker. Except where explicitly bracketed these intervals include engine work and later callbacks. "
            "Percentages are estimated shares of total game-thread CPU. The Lua and Lua-to-server columns overlap. "
            "Marker counts are observed callbacks or explicit boundaries, not sample counts.","",
            "| Scene | Marker | Phase begins at | Markers | Samples | Total | With Lua | Lua → server |",
            "|---|---:|---|---:|---:|---:|---:|---:|"]
    for name,d in results.items():
        for k in sorted(d["markers"]):
            r=d['phase'].get(k,{})
            def pct(key):return r.get(key,{}).get('thread_pct',0)
            title=labels[k] if k<len(labels) else 'Unassigned'
            lines.append(f"| {name} | {k} | {title} | {d['markers'][k]} | {r.get('all',{}).get('n',0)} | {pct('all'):.2f}% | {pct('lua_any'):.2f}% | {pct('direct_lua_to_server'):.2f}% |")
    lines+=["","Top two mixed Lua-to-server edges grouped by the last phase marker. The GLua exercise is immediately bounded by markers 11 and 0. "
            "Association with the exercise does not establish which individual API was called.", "",
            "| Observed Mixed edge | Inside exercise | Total |", "|---|---:|---:|"]
    for pair in list(results["mixed"]["top_lua_to_server"])[:2]:
        hist=results["mixed"]["edge_phases"][pair]
        lines.append(f"| \x60{pair}\x60 | {hist.get(11,0)} | {sum(hist.values())} |")
lines.append("")
(OUT/'PARTICIPATION.md').write_text('\n'.join(lines),encoding="utf-8")
