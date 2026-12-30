"""Validate the archived native controls separately from the timing trials."""
import json
from pathlib import Path
from collections import Counter


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(root):
    root = Path(root)
    ledger = json.loads((root/"support/records.json").read_text(encoding="utf8"))
    events = json.loads((root/"support/diagnostics.json").read_text(encoding="utf8"))
    indexed = {r["suite"]+"/"+r["run"]:r for r in ledger}
    check(len(indexed)==len(ledger), "duplicate launch")
    for key, values in events.items():
        lines = (root/key/"active.log").read_text(encoding="utf8").splitlines()
        parsed = [json.loads(line.split("]",1)[1]) for line in lines
                  if line.startswith(("[SSTCpp]", "[NativeCheck]", "[Direct]"))
                  and line.split("]",1)[1].strip().startswith("{")]
        check(key in indexed and values==parsed, key)
    print(len(ledger),"launches", dict(Counter(r["status"] for r in ledger)))
    windows = []
    hybrid = []
    for key, row in indexed.items():
        group = row["suite"]
        scene = row["scene"]
        if group=="cpp_steadycpu":
            data, = events[key]
            commands = data["ticks"]*row["bots"]
            check(data["ticks"]==400 and data["commands"]==commands, key)
            check(not data["lost"] and not data["bypass"] and not data["replaced"], key)
            check(data["stride"]*data["samples"]==commands, key)
            check(0 < data["overhead"] < data["cpu"] < data["all_cpu"], key)
            share = data["cpu"]*data["stride"]/data["all_cpu"]
            check(0 < share < 1, key)
            windows.append((scene, data["stride"]))
            print(scene,"stride",data["stride"],"command window",round(100*share,2),
                  "%, ideal ratio",round(1/(1-share),4))
        if group.startswith("cpp_hy_"):
            data, raw, detail = events[key]
            check([d["panel"] for d in events[key]]==["summary","raw","list"],key)
            check(data["samples"]==48 and not data["skips"],key)
            check(data["rays"]==row["bots"]*data["sweeps"]*48, key)
            check(data["raw"]==sum(raw[k] for k in ["both_hit","both_miss","direct_miss","list_miss"]),key)
            check(data["raw"]==sum(detail["raw"+str(i)] for i in range(1,7)),key)
            check(data["hits"]-data["list_hits"]==raw["list_miss"]-raw["direct_miss"],key)
            check(data["direct_us"]>0 and data["list_us"]>0, key)
            if data["mode"]==0 and data["sweeps"]==6:
                hybrid.append(scene)
            print(group,"raw",data["raw"],"after retries",data["mismatches"],
                  "ratio",round(data["direct_us"]/data["list_us"],4))
        if group in ("cpp_batch2","cpp_batch20"):
            *rows, end = events[key]
            check(end["status"]=="ok" and len(rows)==14, key)
            check(all(r["n"]==24 and not r["mismatch"] for r in rows), key)
            check(Counter(r["request"] for r in rows)=={n:2 for n in (-1,0,1,2,4,6,8)},key)
        if group.startswith("cpp_checklive"):
            initial, result, stop = events[key]
            check(all(initial.values()) and result["queries"]==74 and result["status"]=="ok", key)
            check(result["created"]==result["removed"]==6, key)
            check(stop["calls"]>=74 and stop["restored"] and stop["fallback"] and stop["reloaded"], key)
    scenes = ["darkrp","mixed","sandbox"]
    check(sorted(hybrid)==scenes, "missing hybrid cases")
    check(sorted(windows)==sorted([(s,8) for s in scenes]+[("sandbox",4)]), "missing command windows")
    for group in ["cpp_batch2","cpp_batch20","cpp_checklive1","cpp_checklive2","cpp_checklive3"]:
        check(sum(r["suite"]==group for r in ledger)==1, group)
