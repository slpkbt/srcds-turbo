"""Analyze three completed, marked sessions using matching ELF files. Starts no server."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import windows

HERE=Path(__file__).resolve().parent
NAMES=("sandbox","darkrp","mixed")

def export(out):
    profiles=json.loads((out/"windows.json").read_text())["profiles"]
    observed=json.loads((out/"participation.json").read_text())["profiles"]
    with (out/"summary.csv").open("w",encoding="utf8",newline="") as dest:
        writer=csv.writer(dest,lineterminator="\n")
        writer.writerow(("scene","subset","samples","pct_thread_cpu","lower_pct","upper_pct",
                         "cpu_ms_tick","ideal_speedup","required_pct_removed_for_1_50"))
        for name in NAMES:
            d=profiles[name]
            for key,s in d["sections"].items():
                if key=="total":continue
                f=s["pct"]/100
                writer.writerow((name,key,s["n"],round(s["pct"],4),*[round(b,4) for b in s["band"]],
                    round(s["ms"],6),round(1/(1-f),4) if f<1 else "",round(100/(3*f),2)))
            if not .90<=observed[name]["sample_coverage"]<=1.10:print("Check coverage",name)
            if d["moving_bots"]!=d["active_bots"]:print("Movement check failed",name)

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("batch",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--server",type=Path,required=True,help="Matching benchmark installation")
    args=cli.parse_args()
    if args.out.exists():cli.error("Select a new output directory")
    for name in NAMES:
        for filename in ("perf.tsv","profile.csv","row.json"):
            if not (args.batch/name/filename).is_file():cli.error("Incomplete batch")
    for module in ("server.so","engine.so","vphysics.so","lua_shared.so"):
        if not any((p/module).is_file() for p in windows.report.paths_for(args.server,[])):
            cli.error("Missing ELF module "+module)
    args.out.mkdir(parents=True)
    subprocess.run([sys.executable,"-B",HERE/"participation.py",args.batch,args.server,args.out],check=True)
    windows.write(args.batch,args.server,args.out)
    export(args.out)

if __name__=="__main__":main()
