#include "lua_api.hpp"
#include "core.hpp"
#include <filesystem>
#include <fstream>
#ifndef TURBO_VERSION
#error "Use tools/build.py or CMake to set the version"
#endif
#ifndef _WIN32
# include <sched.h>
#endif

namespace {
using namespace turbo;
Lua lua{};
unsigned cpuCount() {
#ifdef _WIN32
    DWORD_PTR allowed{},system{};
    if (GetProcessAffinityMask(GetCurrentProcess(),&allowed,&system)) {
        unsigned count=0;
        for (;allowed;allowed>>=1) count+=allowed&1u;
        if (count) return count;
    }
#else
    cpu_set_t allowed{};
    if (!sched_getaffinity(0,sizeof(allowed),&allowed)) return std::max(1,CPU_COUNT(&allowed));
#endif
    return std::max(1u,std::thread::hardware_concurrency());
}
double cpuTime() {
#ifdef _WIN32
    FILETIME c,e,k,u;
    if (!GetThreadTimes(GetCurrentThread(),&c,&e,&k,&u)) return -1;
    auto ms=[](FILETIME a) {return ((uint64_t(a.dwHighDateTime)<<32)|a.dwLowDateTime)*.0001;};
    return ms(k)+ms(u);
#else
    timespec time{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID,&time)) return -1;
    return time.tv_sec*1e3+time.tv_nsec*1e-6;
#endif
}

struct Runtime {
    Pool pool;
    std::filesystem::path exportDirectory;
    Window interval,active,overhead;
    Clock::time_point last{};
    double lastCpu{-1};
    bool precise{};
#ifdef _WIN32
    PROCESS_POWER_THROTTLING_STATE original{};
    bool overrideTimer{};
    void enableTimer() {
        // Windows 11 can ignore timer requests made by hidden windows. Only
        // override the default policy. An explicit host choice wins.
        auto process=GetCurrentProcess();
        constexpr DWORD flag=PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION;
        original={PROCESS_POWER_THROTTLING_CURRENT_VERSION,0,0};
        if (GetProcessInformation(process,ProcessPowerThrottling,&original,sizeof(original)) &&
             !(original.ControlMask&flag)) {
            auto opt=original;
            opt.ControlMask|=flag;
            opt.StateMask&=~flag;
            overrideTimer=SetProcessInformation(process,ProcessPowerThrottling,&opt,sizeof(opt));
        }
        precise=timeBeginPeriod(1)==TIMERR_NOERROR;
    }
#endif
    void reset() {
        pool.stop();
#ifdef _WIN32
        if (precise) timeEndPeriod(1);
        if (overrideTimer) {
            PROCESS_POWER_THROTTLING_STATE current{PROCESS_POWER_THROTTLING_CURRENT_VERSION,0,0};
            auto process=GetCurrentProcess();
            constexpr DWORD flag=PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION;
            if (GetProcessInformation(process,ProcessPowerThrottling,&current,sizeof(current)) &&
                !(current.StateMask&flag) && (current.ControlMask&flag)) {
                current.ControlMask&=~flag;
                SetProcessInformation(process,ProcessPowerThrottling,&current,sizeof(current));
            }
            overrideTimer=false;
        }
#endif
        precise=false;
        interval.clear();active.clear();overhead.clear();
        last={};lastCpu=-1;
    }
    ~Runtime(){reset();}
};
// SRCDS owns one server Lua state. Do not initialise threads in DllMain.
State owner{};
Runtime* runtime{};
int start(State L) {
    if (!runtime) return 0;
    auto& r=*runtime;
    double n=lua.tonumber(L,1);
    if (!std::isfinite(n) || n<0 || n>8) return 0;
    r.reset();
#ifdef _WIN32
    if (lua.tonumber(L,2)==1) r.enableTimer();
#endif
    try {
        // Only use the conventional layout. Other installations keep the
        // game's own DATA mount as their synchronous fallback.
        auto dir=std::filesystem::absolute("garrysmod/data/srcds_turbo");
        r.exportDirectory.clear();
        if (std::filesystem::is_regular_file(dir/"config.json")) r.exportDirectory=dir;
    } catch (...) {r.exportDirectory.clear();}
    bool ok=r.pool.start(std::min(unsigned(n),cpuCount()));
    lua.pushboolean(L,ok);
    lua.pushboolean(L,r.precise);
    return 2;
}
int stop(State) {if (runtime) runtime->reset();return 0;}
int tick(State) {
    if (!runtime) return 0;
    auto& r=*runtime;
    auto now=Clock::now();
    double cpu=cpuTime();
    if (r.last!=Clock::time_point{}) {
        r.interval.add(millis(now-r.last));
        if (r.lastCpu>=0 && cpu>=r.lastCpu) r.active.add(cpu-r.lastCpu);
    }
    r.last=now;r.lastCpu=cpu;
    r.overhead.add(millis(Clock::now()-now)*1e3);
    return 0;
}
int stats(State L) {
    if (!runtime) return 0;
    auto& r=*runtime;
    auto pool=r.pool.stats();
    lua.createtable(L,0,23);
    auto set=[&](const char* key,double v){lua.field(L,key,v);};
#ifdef _WIN32
    set("pid",GetCurrentProcessId());
    auto& w=r.interval;
    lua.pushstring(L,"interval");
#else
    set("pid",getpid());
    auto& w=r.active.count?r.active:r.interval;
    lua.pushstring(L,r.active.count?"cpu":"interval");
#endif
    lua.setfield(L,-2,"timing");
    w.sort();
    set("samples",w.count);
    set("avg_ms",w.mean());set("interval_ms",r.interval.mean());
    set("tickrate",r.interval.total>0?1000.0/r.interval.mean():0);
    set("cpu_avg_ms",r.active.mean());
    set("p50_ms",w.percentile(.50));set("p95_ms",w.percentile(.95));
    set("p99_ms",w.percentile(.99));set("p999_ms",w.percentile(.999));
    set("max_ms",w.peak);set("overhead_us",r.overhead.mean());
    set("queue",pool.pending);set("worker_count",pool.workers);
    set("completed",double(pool.completed));set("dropped",double(pool.dropped));
    set("work_ms",pool.workMs);
    set("snapshots",double(pool.written));set("write_ms",pool.writeMs);
    set("write_errors",double(pool.writeErrors));set("skipped_exports",double(pool.skipped));
    if (lua.tonumber(L,1)==1) {r.interval.clear();r.active.clear();r.overhead.clear();}
    return 1;
}

int publish(State L) {
    if (!runtime || runtime->exportDirectory.empty() || lua.type(L,1)!=4) return 0;
    size_t len{};
    auto bytes=lua.tolstring(L,1,&len);
    if (!bytes || len<2 || len>65536 || bytes[0]!='{' || bytes[len-1]!='}') return 0;
    bool accepted=false;
    try {
        accepted=runtime->pool.publish([dir=runtime->exportDirectory,data=std::string(bytes,len)] {
            const auto temporary=dir/"stats.pending";
            if (std::filesystem::is_symlink(temporary)) return false;
            std::ofstream output(temporary,std::ios::binary|std::ios::trunc);
            output.write(data.data(),std::streamsize(data.size()));
            output.close();
            if (!output) return false;
            std::filesystem::rename(temporary,dir/"stats.json");
            return true;
        });
    } catch (...) {}
    lua.pushboolean(L,accepted);
    return 1;
}

bool number(State L,int arg,int i,double& out) {
    lua.rawgeti(L,arg,i);
    bool numeric=lua.type(L,-1)==3;
    out=lua.tonumber(L,-1);
    lua.settop(L,-2);
    return numeric && std::isfinite(out) && std::abs(out)<=1e9;
}
uint64_t spatial(State L) {
    if (lua.type(L,1)!=5 || lua.type(L,2)!=5 || !lua.checkstack(L,3)) return 0;
    size_t p=lua.objlen(L,1),s=lua.objlen(L,2);
    if (p%3 || !s || s%4 || p>4096*3 || s>2048*4) return 0;
    auto item=std::make_unique<Job>();
    item->points.resize(p/3);
    item->spheres.resize(s/4);
    for (int i=0;i<int(p);++i) {
        Point& point=item->points[i/3];
        point.index=unsigned(i/3+1);
        if (!number(L,1,i+1,point.pos[i%3])) return 0;
    }
    for (int i=0;i<int(s);++i) {
        Sphere& q=item->spheres[i/4];
        double& field=(i%4==3?q.radius:q.pos[i%4]);
        if (!number(L,2,i+1,field) || (i%4==3 && field<0)) return 0;
    }
    return runtime->pool.submit(std::move(item));
}
uint64_t crc(State L) {
    if (lua.type(L,1)!=4) return 0;
    size_t len=0;
    auto bytes=lua.tolstring(L,1,&len);
    if (!bytes || len>1024*1024) return 0;
    auto item=std::make_unique<Job>();
    item->kind=Job::crc;
    item->bytes.assign(bytes,len);
    return runtime->pool.submit(std::move(item));
}
template<uint64_t(*submit)(State)> int dispatch(State L) {
    if (!runtime) return 0;
    uint64_t id=0;
    try {id=submit(L);} catch (...) {return 0;}
    if (!id) return 0;
    lua.pushnumber(L,double(id));
    return 1;
}
int poll(State L) {
    if (!runtime) return 0;
    auto r=runtime->pool.poll();
    if (!r) return 0;
    lua.pushnumber(L,double(r->id));
    if (r->failed) lua.pushboolean(L,false);
    else if (r->kind==Job::crc) lua.pushnumber(L,r->digest);
    else {
        lua.createtable(L,int(r->matches.size()*2),0);
        int i=0;
        for (const auto& m:r->matches) {
            lua.pushnumber(L,m.count);lua.rawseti(L,-2,++i);
            lua.pushnumber(L,m.nearest);lua.rawseti(L,-2,++i);
        }
    }
    lua.pushnumber(L,r->elapsed);
    lua.pushnumber(L,r->compute);
    return 4;
}
}
MODULE_API int gmod13_open(State L) {
    if (!L || owner || !lua.resolve()) return 0;
    try {runtime=new Runtime();} catch (...) {return 0;}
    owner=L;
    lua.createtable(L,0,9);
    lua.func(L,"start",start);lua.func(L,"stop",stop);
    lua.func(L,"tick",tick);lua.func(L,"stats",stats);lua.func(L,"publish",publish);
    lua.func(L,"spatial",dispatch<spatial>);lua.func(L,"crc",dispatch<crc>);lua.func(L,"poll",poll);
    lua.field(L,"cpus",cpuCount());
    lua.pushstring(L,TURBO_VERSION);lua.setfield(L,-2,"version");
    lua.setfield(L,-10002,"SRCDSTurboNative");
    return 0;
}
MODULE_API int gmod13_close(State L) {
    if (owner==L) {delete runtime;runtime=nullptr;owner=nullptr;}
    return 0;
}
