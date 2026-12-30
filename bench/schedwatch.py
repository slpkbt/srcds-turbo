"""External, unprivileged Linux x86-64 game-thread scheduler diagnostics."""
import bisect
import csv
import ctypes as C
import fcntl
import mmap
import os
from pathlib import Path
import random
import resource
import statistics
import struct
import threading
import time
from collections import Counter

clock=time.monotonic_ns
R=resource.RUSAGE_THREAD
NSLEEP={"hrtimer_nanosleep","do_nanosleep","__hrtimer_nanosleep"}
# Linux perf_event.h. CPU software dummy, per task, context switches with TID and monotonic time.
class Switches:
    def __init__(self,tid):
        self.fd=-1
        self.buf=None
        self.tid=tid
        self.problem=None
        try:
            if os.uname().machine!="x86_64":raise ValueError("Requires Linux x86-64")
            attr=C.create_string_buffer(112)
            flags=1|(1<<5)|(1<<6)|(1<<18)|(1<<21)|(1<<25)|(1<<26)
            struct.pack_into("IIQQQQQ",attr,0,1,112,9,0,6,0,flags)
            struct.pack_into("i",attr,92,time.CLOCK_MONOTONIC)
            libc=C.CDLL(None,use_errno=True)
            libc.syscall.restype=C.c_long
            self.fd=libc.syscall(298,C.byref(attr),tid,-1,-1,8)
            if self.fd<0:raise OSError(C.get_errno(),os.strerror(C.get_errno()))
            for pages in (1024,512,256,128,64,32):
                try:
                    self.buf=mmap.mmap(self.fd,(pages+1)*mmap.PAGESIZE,flags=mmap.MAP_SHARED,
                                       prot=mmap.PROT_READ|mmap.PROT_WRITE)
                    break
                except OSError:
                    if pages==32:raise
            fcntl.ioctl(self.fd,0x2400,0)
        except (OSError,ValueError) as exc:
            self.problem=str(exc)
            self.close()

    def close(self):
        if self.buf is not None:self.buf.close();self.buf=None
        if self.fd>=0:os.close(self.fd);self.fd=-1

    def read(self,start,end):
        if self.problem:raise ValueError(self.problem)
        fcntl.ioctl(self.fd,0x2401,0)
        head,tail,off,size=struct.unpack_from("QQQQ",self.buf,1024)
        if not 0<head<size-4096 or tail or off+size!=len(self.buf):
            raise ValueError("Empty or full switch ring")
        last=0
        state=None
        windows=[]
        while tail<head:
            kind,misc,n=struct.unpack_from("IHH",self.buf,off+tail)
            if kind!=14 or n!=24 or tail+n>head:raise ValueError("Unexpected or lost perf records")
            _,tid,stamp=struct.unpack_from("IIQ",self.buf,off+tail+8)
            if tid!=self.tid or stamp<last:raise ValueError("Invalid switch order or task")
            outgoing=bool(misc & (1<<13))
            if state==outgoing:raise ValueError("Missing complementary switch")
            if outgoing:
                preempt=bool(misc & (1<<14))
            elif min(end,stamp)>max(last,start):
                # A first incoming event may close a wait that began before attachment.
                windows.append((max(start,last),min(end,stamp),preempt if state else None))
            state,last=outgoing,stamp
            tail+=n
        if state and last<end:windows.append((max(start,last),end,preempt))
        if not windows or end<=start:raise ValueError("No off-CPU intervals")
        return windows,head//24

def classify(s):
    if s in NSLEEP:return "nanosleep"
    if "futex" in s:return "futex"
    if s=="0" or not s:return "zero"
    return "other_wait"

def analyze(records,windows,elapsed,ticks):
    """All times are clipped to the conservative interior between benchmark marker files."""
    starts=[a for a,b,p in windows]
    off=sum(b-a for a,b,p in windows)
    preempt=sum(b-a for a,b,p in windows if p)
    unknown=sum(b-a for a,b,p in windows if p is None)
    if not 0<off<=elapsed:raise ValueError("Invalid off-CPU total")
    states=Counter()
    spans={}
    for a,b,s in records:
        i=bisect.bisect_right(starts,a)-1
        if i<0 or b>windows[i][1]:
            states["on_cpu_or_boundary"]+=1
            continue
        if windows[i][2] is None:
            states["unknown_switch"]+=1
            continue
        if windows[i][2]:
            states["preemption"]+=1
            continue
        states[s]+=1
        if s=="nanosleep":
            if i not in spans:spans[i]=[b,a]
            else:spans[i][1]=a
    count=len(records)
    observed=states["nanosleep"]
    # Only the interior between two read brackets lies wholly within one witnessed wait.
    if not count:raise ValueError("No polling observations")
    on_cpu=elapsed-off
    # A hit does not classify the entire off-CPU interval. Estimate occupancy by randomized polls.
    # Exclude intervals in which another wait was directly witnessed, and never remove their cost.
    excluded=set()
    for a,b,s in records:
        if s not in ("futex","other_wait"):continue
        i=bisect.bisect_right(starts,a)-1
        if i>=0 and b<=windows[i][1]:excluded.add(i)
    witness=sum(max(0,b-a) for i,(a,b) in spans.items() if i not in excluded)
    eligible=sum(b-a for i,(a,b,p) in enumerate(windows) if p is False and i not in excluded)
    hits=sum(1 for a,b,s in records if s=="nanosleep" and
             (i:=bisect.bisect_right(starts,a)-1)>=0 and b<=windows[i][1] and windows[i][2] is False and i not in excluded)
    sleeping_est=min(eligible,elapsed*hits/count)
    def ms(ns):return round(ns/1e6/ticks,6)
    return dict(perf_valid=True,intervals=len(windows),observations=count,wchan=dict(states),
                scheduled_ms=ms(on_cpu),off_cpu_ms=ms(off),preempted_off_cpu_ms=ms(preempt),
                unclassified_off_cpu_ms=ms(unknown),other_off_cpu_ms=ms(off-preempt-unknown),witnessed_nanosleep_interior_ms=ms(witness),
                elapsed_minus_witnessed_nanosleep_ms=ms(elapsed-witness),
                nanosleep_point_estimate_ms=ms(sleeping_est),
                elapsed_minus_nanosleep_proxy_ms=ms(elapsed-sleeping_est),
                nanosleep_witnessed_intervals=len(spans),nanosleep_point_pct=round(100*observed/count,4),
                nanosleep_detected=bool(hits),nanosleep_cap_applied=elapsed*hits/count>eligible)

def snapshot(task):
    runtime,delay,slices=map(int,(task/"schedstat").read_text().split())
    counts={}
    for line in (task/"status").read_text().splitlines():
        if line.startswith(("voluntary_ctxt_switches:","nonvoluntary_ctxt_switches:")):
            k,v=line.split(":")
            counts[k]=int(v)
    return dict(runtime_ns=runtime,runqueue_ns=delay,slices=slices,**counts)

def observe(tid,data,stop,result,seed=2718):
    task=Path("/proc")/str(tid)/"task"/str(tid)
    begin,end=data/"begin.txt",data/"end.txt"
    rng=random.Random(seed)
    channel=-1
    switches=None
    try:
        while not (data/"ready.txt").is_file():
            if stop.wait(.01):raise ValueError("No ready marker")
        switches=Switches(tid)
        channel=os.open(task/"wchan",os.O_RDONLY|os.O_CLOEXEC)
        before=None
        while True:
            check=clock()
            if begin.is_file():break
            before=check
            if stop.wait(.001):raise ValueError("No begin marker")
        if before is None or end.is_file():raise ValueError("Missed begin marker")
        first=clock()
        initial=snapshot(task)
        observer=resource.getrusage(R)
        origin=clock()
        records=[]
        while True:
            stamp=clock()
            if end.is_file():
                finish=clock()
                break
            if stop.is_set():raise ValueError("No end marker")
            last=stamp
            a=clock()
            value=os.pread(channel,128,0).decode().strip()
            records.append((a,clock(),classify(value)))
            time.sleep(rng.uniform(.0003,.0011))
        final=snapshot(task)
        cost=resource.getrusage(R)
        elapsed=last-origin
        if elapsed<=0:raise ValueError("Empty interior")
        measurements=[x for x in records if x[1]<=last]
        delta={k:final[k]-v for k,v in initial.items()}
        result.update(elapsed_ns=elapsed,setup_us=(origin-first)/1000,
                      marker_start_bracket_us=(first-before)/1000,marker_end_bracket_us=(finish-last)/1000,
                      schedstat=delta,runqueue_positive=delta["runqueue_ns"]>0,
                      wchan_raw_counts=dict(Counter(s for a,b,s in measurements)),
                      observer_cpu_ms=round(1000*(cost.ru_utime-observer.ru_utime+cost.ru_stime-observer.ru_stime),4))
        windows,n=switches.read(origin,last)
        result.update(analyze(measurements,windows,elapsed,1),perf_records=n)
    except Exception as exc:
        result.update(perf_valid=False,reason=str(exc)[:100])
    finally:
        if channel>=0:os.close(channel)
        if switches is not None:switches.close()

def monitor(original,proc,opt,data,row,start):
    flags={"usable_proxy":False}
    stop=threading.Event()
    watch=threading.Thread(target=observe,args=(proc.pid,data,stop,flags,opt.seed),daemon=True)
    watch.start()
    try:
        samples=original(proc,opt,data,row,start)
    finally:
        stop.set()
        watch.join(timeout=4)
    if watch.is_alive():flags={"perf_valid":False,"reason":"Observer did not stop"}
    try:
        with (data/"ticks.txt").open() as src: ticks=list(csv.DictReader(src))
        total=sum(float(t['interval_ms']) for t in ticks)
        cpu=sum(float(t['thread_ms']) for t in ticks)
        flags.update(ticks=len(ticks),tick_elapsed_avg_ms=total/len(ticks),thread_avg_ms=cpu/len(ticks))
        for field in ('tick_then_think_ms','think_then_tick_ms','bot_span_ms'):
            valid=[float(t[field]) for t in ticks if float(t[field])>=0]
            flags[field]={"valid":len(valid),"mean":statistics.fmean(valid) if valid else None}
        if flags.get("perf_valid"):
            for key in list(flags):
                if key.endswith("_ms") and key not in ("observer_cpu_ms","tick_elapsed_avg_ms","thread_avg_ms",
                    "tick_then_think_ms","think_then_tick_ms","bot_span_ms"):
                    flags[key]=round(flags[key]/len(ticks),6)
            flags.update(interior_avg_ms=flags["elapsed_ns"]/1e6/len(ticks),
                         scheduled_minus_thread_ms=flags["scheduled_ms"]-cpu/len(ticks),
                         coverage=flags["elapsed_ns"]/1e6/total)
            # Require full activity from the benchmark separately. This only checks sampling quality.
            flags["usable_proxy"]=bool(flags["nanosleep_detected"] and flags["observations"]>=500
                and 0.99<=flags["coverage"]<=1.01 and abs(flags["scheduled_minus_thread_ms"])<0.25
                and flags["wchan"].get("nanosleep",0)>=50 and not flags["nanosleep_cap_applied"])
    except Exception as exc:
        flags.update(perf_valid=False,reason=str(exc)[:100])
    row["scheduler"]=flags
    return samples
