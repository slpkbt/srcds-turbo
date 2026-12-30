"""Prepare a diagnostic batch. Use --execute only against an idle benchmark installation."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

CALLBACKS = """local function tracing(id)
    return function(ply) if index[ply] then SSTProfileMark(id) end end
end
hook.Add('SetupMove','SSTSetup',tracing(2))
hook.Add('Move','SSTMove',tracing(3))
hook.Add('PlayerPostThink','SSTPost',tracing(5))
hook.Add('CalcMainActivity','SSTActivity',tracing(6))
hook.Add('UpdateAnimation','SSTAnimation',tracing(7))
"""
TEMPLATE = (
    ('local step, uses', CALLBACKS+'local step, uses'),
    ('if not index[ply] then return end','if not index[ply] then return end SSTProfileMark(4)'),
    ('local phase = step','SSTProfileMark(1) local phase = step'),
    ('marker("begin")','marker("begin") assert(SSTProfileBegin()==1)'),
    ('marker("end")','assert(SSTProfileEnd()==1) marker("end")'),
    ('lastThink, thinkTime = engine.TickCount(), SysTime()',
     'lastThink, thinkTime = engine.TickCount(), SysTime() if SSTProfileMark then SSTProfileMark(8) end'),
    ('local now = SysTime()','SSTProfileMark(9) local now = SysTime()'),
    ('awake = exercisePhysics()','SSTProfileMark(10) awake = exercisePhysics()'),
    ('work = exerciseLua(start)','SSTProfileMark(11) work = exerciseLua(start) SSTProfileMark(0)'),
)

def annotate(lua):
    for anchor, tagged in TEMPLATE:
        if lua.count(anchor)!=1:
            raise ValueError("Expected one scenario anchor for "+anchor)
        lua=lua.replace(anchor,tagged)
    return lua

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bench",type=Path,default=Path(__file__).resolve().parent.parent)
    p.add_argument("--server",type=Path,required=True)
    p.add_argument("--probe",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true",help="Launch three isolated benchmark sessions")
    a=p.parse_args()
    if a.out.exists():p.error("Select a new output directory")
    sys.path.insert(0,str(a.bench.resolve()))
    import run
    for kind,bots in (("sandbox",128),("mixed",64),("darkrp",96)):
        case=a.out.resolve()/kind
        opt=run.parse(["--server","vanilla="+str(a.server.resolve()),"--seconds","13","--warmup","6",
            "--mode","darkrp" if kind=="darkrp" else "sandbox","--scene","mixed" if kind=="mixed" else "game",
            "--bots",str(bots),"--out",str(case),"--probe",str(a.probe.resolve())])
        opt.scenario=annotate(opt.scenario)
        opt.scenario_hash=sha256(opt.scenario.encode()).hexdigest()[:12]
        row=dict(variant="vanilla",bots=bots,id="profile",kind=kind,scene=opt.scene,
                 probe_sha256=sha256(a.probe.read_bytes()).hexdigest(),scenario_hash=opt.scenario_hash)
        print("Running" if a.execute else "Validated",kind,bots,opt.scenario_hash,flush=True)
        if not a.execute: continue
        case.mkdir(exist_ok=False,parents=True)
        os.environ.pop("SST_LEAF_ONLY",None)
        os.environ.update(SST_PROFILE=str(case/"perf.tsv"),SST_PERIOD_NS="701173")
        run.run(opt,a.server.resolve(),row)
        run.save(case/"row.json",row)
        if row["moving_bots"]!=bots or row["active_bots"]!=bots:raise ValueError("Activity check failed")

if __name__=="__main__": main()
