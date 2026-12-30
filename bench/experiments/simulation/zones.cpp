// Profiling-only module for the Linux test server. SourceHook observes
// public SDK function boundaries and always leaves the call untouched.
#include <cstdint>
#include <cmath>
#include <algorithm>
#include <thread>
#include <time.h>
#include "lua_api.hpp"
#include "source_interface.hpp"
#include <eiface.h>
#include <shareddefs.h>
class CBasePlayer;
#include <igamemovement.h>
#include <vphysics_interface.h>
#include <engine/IEngineTrace.h>
#include "sourcehook_impl.h"

static SourceHook::Impl::CSourceHookImpl hooks;
SourceHook::ISourceHook* g_SHPtr=&hooks;
static constexpr SourceHook::Plugin g_PLID=1;
SH_DECL_HOOK2_void(IGameMovement,ProcessMovement,SH_NOATTRIB,0,CBasePlayer*,CMoveData*);
SH_DECL_HOOK1_void(IPhysicsEnvironment,Simulate,SH_NOATTRIB,0,float);
namespace {
Lua api{};
State owner{};
IGameMovement* motion{};
IPhysics* phys{};
IPhysicsEnvironment* environment{};
IEngineTrace* trace{};
std::thread::id mainThread;
int registration[5]{};
long long now() {
    timespec t{};
    return clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t) ? -1 : (long long)t.tv_sec*1000000000+t.tv_nsec;
}
struct Interval {
    int n{},opened{},hits{},before{},invalid{};
    long long t{},elapsed{};
    void begin() {
        if(opened++) {++invalid;return;}
        before=trace?trace->GetStatByIndex(0,false):0;
        t=now();
    }
    void end() {
        const auto stamp=now();
        if(--opened!=0)return;
        ++n;
        const int count=trace?trace->GetStatByIndex(0,false):0;
        if(t<0||stamp<t||count<before) {++invalid;return;}
        elapsed+=stamp-t;
        hits+=count-before;
    }
    void report(State L,const char* name) const {
        api.createtable(L,0,5);
        api.field(L,"calls",n);
        api.field(L,"pending",opened);
        api.field(L,"errors",invalid);
        api.field(L,"traceCount",hits);
        api.field(L,"cpu_us",double(elapsed)/1000);
        api.setfield(L,-2,name);
    }
};
Interval move,physics;
bool here() {return std::this_thread::get_id()==mainThread;}
}
#ifdef MEASURE_RAYS
#include "rays.hpp"
#endif
namespace {
#ifdef CHECK_COMMAND
// Lifetime is strictly contained in the engine callback on the game thread.
const CMoveData* activeCommand{};
int readCommand(State L){
    if(L!=owner || !here() || move.opened!=1 || !activeCommand)return 0;
    const auto* m=activeCommand;
    const auto& p=m->GetAbsOrigin();
    const auto& v=m->m_vecVelocity;
    const auto& a=m->m_vecViewAngles;
    const auto& b=m->m_vecAbsViewAngles;
    const auto& w=m->m_outWishVel;
    const auto& j=m->m_outJumpVel;
    const double values[]={p.x,p.y,p.z,v.x,v.y,v.z,a.x,a.y,a.z,b.x,b.y,b.z,
        m->m_flForwardMove,m->m_flSideMove,m->m_flUpMove,m->m_flMaxSpeed,m->m_flClientMaxSpeed,
        double(m->m_nButtons),double(m->m_nOldButtons),m->m_flConstraintRadius,
        m->m_outStepHeight,w.x,w.y,w.z,j.x,j.y,j.z};
    api.createtable(L,27,0);
    int k=0;
    for(double n:values){
        if(std::isfinite(n)&&std::abs(n)<=1e9)api.pushnumber(L,n);
        else api.pushboolean(L,0);
        api.rawseti(L,-2,++k);
    }
    return 1;
}
#endif
void enterMove(CBasePlayer*,CMoveData* command) {
    if(here()) {
        move.begin();
#ifdef CHECK_COMMAND
        activeCommand=move.opened==1?command:nullptr;
#endif
#ifdef MEASURE_RAYS
        beforeCommand();
#endif
    }
    RETURN_META(MRES_IGNORED);
}
void leaveMove(CBasePlayer*,CMoveData*) {
    if(here()) {
#ifdef MEASURE_RAYS
        afterCommand();
#endif
#ifdef CHECK_COMMAND
        activeCommand=nullptr;
#endif
        move.end();
    }
    RETURN_META(MRES_IGNORED);
}
void enterPhysics(float) {if(here())physics.begin();RETURN_META(MRES_IGNORED);}
void leavePhysics(float) {if(here())physics.end();RETURN_META(MRES_IGNORED);}
bool removeAll(){
    bool ok=true;
    for(auto& id:registration) if(id) {
        if(!SH_REMOVE_HOOK_ID(id)) ok=false;
        else id=0;
    }
    return ok;
}
long long start{};
int install(State L){
    auto fail=[&](const char* why){api.pushboolean(L,0);api.pushstring(L,why);return 2;};
    if(L!=owner||!here()||start)return fail("state");
    if(!motion)return fail("movement");
    if(!phys)return fail("physics_factory");
    environment=phys->GetActiveEnvironmentByIndex(0);
    if(!environment)return fail("physics_environment");
    move={};physics={};
    registration[0]=SH_ADD_HOOK(IGameMovement,ProcessMovement,motion,SH_STATIC(enterMove),false);
    registration[1]=SH_ADD_HOOK(IGameMovement,ProcessMovement,motion,SH_STATIC(leaveMove),true);
    registration[2]=SH_ADD_HOOK(IPhysicsEnvironment,Simulate,environment,SH_STATIC(enterPhysics),false);
    registration[3]=SH_ADD_HOOK(IPhysicsEnvironment,Simulate,environment,SH_STATIC(leavePhysics),true);
    const char* tag[]={"enterMove","leaveMove","enterPhysics","leavePhysics"};
    for(int i=0;i<4;++i)if(registration[i]<=0){removeAll();return fail(tag[i]);}
#ifdef MEASURE_RAYS
    rays={};rays.limit=317;
#ifdef CHECK_GROUND
    ground={};
    ground.begin();
#endif
    if(trace)registration[4]=SH_ADD_HOOK(IEngineTrace,TraceRay,trace,SH_STATIC(afterRay),true);
    if(registration[4]<=0){removeAll();return fail("rays");}
#endif
    start=now();
    api.pushboolean(L,1);
    return 1;
}
int finish(State L){
    if(L!=owner||!here()||!start)return 0;
    const auto end=now();
    const bool removed=removeAll();
    api.createtable(L,0,5);
    api.field(L,"thread_us",double(end-start)/1000);
    api.field(L,"removed",int(removed));
    api.field(L,"traceInterface",int(trace!=nullptr));
#ifdef MEASURE_RAYS
    rayReport(L);
#endif
    move.report(L,"movement");
    physics.report(L,"physics");
    start=0;
    return 1;
}
}
MODULE_API int gmod13_open(State L) {
    if(owner||!L||!api.resolve())return 0;
    mainThread=std::this_thread::get_id();
    owner=L;
    auto server=direct::factory(direct::gameName);
    motion=direct::acquire<IGameMovement>(server,INTERFACENAME_GAMEMOVEMENT);
    phys=direct::acquire<IPhysics>(direct::factory(direct::physicsName),"VPhysics031");
    trace=direct::acquire<IEngineTrace>(direct::factory(direct::engineName),INTERFACEVERSION_ENGINETRACE_SERVER);
#ifdef MEASURE_RAYS
    api.pushcclosure(L,mark,0);api.setfield(L,-10002,"SSTZonesMark");
#endif
#ifdef CHECK_COMMAND
    api.pushcclosure(L,readCommand,0);api.setfield(L,-10002,"SSTCommandFields");
#endif
    api.pushcclosure(L,install,0);api.setfield(L,-10002,"SSTZonesBegin");
    api.pushcclosure(L,finish,0);api.setfield(L,-10002,"SSTZonesEnd");
    return 0;
}
MODULE_API int gmod13_close(State L) {
    if(owner==L) {
        removeAll();
        hooks.CompleteShutdown();
        owner=nullptr;motion=nullptr;trace=nullptr;environment=nullptr;phys=nullptr;start=0;
    }
    return 0;
}
