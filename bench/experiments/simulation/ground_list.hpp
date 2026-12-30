#pragma once
// Use the engine's actual Ray_t reference. The shadow filter rejects dynamic
// entities. Only compare groups containing no dynamic entity except the actor.
#include <bspfile.h>
#include <memory>
#include <cstring>
namespace {
struct StaticOnly final : CTraceFilter {
    bool ShouldHitEntity(IHandleEntity*,int) override{return false;}
};
struct ListTest {
    IHandleEntity* actor{};
    IVEngineServer* server{};
    std::unique_ptr<CTraceListData> list;
    StaticOnly filter;
    bool eligible=false,active=false;
    Vector low{},high{};
    int groups{},multiple{},used{},misses{},hits{},wrong{},badMiss{},badHit{},retried{},foreign{},empty{},rayFlags{};
    unsigned flags{};
#ifdef TIME_GROUND
    long long referenceTime{},listTime{},prepareTime{},retryTime{};
    int checked{},wrongAfter{},wrongReference{};
#endif
    void begin(){
        server=direct::acquire<IVEngineServer>(direct::factory(direct::engineName),INTERFACEVERSION_VENGINESERVER);
        list=std::make_unique<CTraceListData>(MAX_MAP_LEAFS,int(PARTITION_INVALID_HANDLE)+1);
    }
    void clear(){
        actor=nullptr;
        eligible=active=false;
        list->Reset();
    }
    void mark(int id){
        if(!server||id<1||id>128)return;
        auto* e=server->PEntityOfEntIndex(id);
        if(!e||e->IsFree())return;
        auto* c=e->GetCollideable();
        if(c)actor=c->GetEntityHandle();
    }
    bool prepare(const Ray_t& ray,unsigned mask) {
        if(!actor || !list || !trace)return false;
        const auto& v=ray.m_Delta;
        const auto& e=ray.m_Extents;
        if(v.x!=0||v.y!=0||v.z!=-3 || e.x<=0 || e.y<=0 || e.z<=0 || e.x>128 || e.y>128 || e.z>128){
            active=eligible=false;
            return false;
        }
        const auto& p=ray.m_Start;
        if(!active) {
            active=true;flags=mask;
            ++groups;
            list->Reset();
            low=Vector(p.x-e.x-2,p.y-e.y-2,p.z-e.z-5);
            high=Vector(p.x+e.x+2,p.y+e.y+2,p.z+3*e.z+2);
            trace->SetupLeafAndEntityListBox(low,high,*list);
            if(list->LeafCount()<=0||list->LeafCount()>=list->LeafCountMax()||
               list->EntityCount()<=0||list->EntityCount()>=list->EntityCountMax()){
                ++empty;eligible=false;return false;
            }
            if(list->EntityCount()!=1 || list->m_aEntityList[0]!=actor){
                ++foreign;eligible=false;return false;
            }
            eligible=true;
        }else if(eligible)++multiple;
        if(!eligible || mask!=flags)return false;
        for(int a=0;a<3;++a)if(p[a]+v[a]-e[a]<low[a]||p[a]+e[a]>high[a])return false;
        return true;
    }
    static bool differs(const trace_t& trial,const trace_t& stock) {
        return trial.fraction!=stock.fraction||trial.startsolid!=stock.startsolid||
            trial.allsolid!=stock.allsolid||trial.startpos!=stock.startpos||trial.endpos!=stock.endpos||
            trial.contents!=stock.contents||trial.m_pEnt!=stock.m_pEnt||trial.dispFlags!=stock.dispFlags||
            (stock.startsolid && trial.fractionleftsolid!=stock.fractionleftsolid)||
            (stock.DidHit() && (trial.plane.normal!=stock.plane.normal||trial.plane.dist!=stock.plane.dist||
                trial.surface.surfaceProps!=stock.surface.surfaceProps||trial.surface.flags!=stock.surface.flags||
                trial.hitbox!=stock.hitbox||trial.hitgroup!=stock.hitgroup||trial.physicsbone!=stock.physicsbone));
    }
    void compare(const Ray_t& ray,unsigned mask,const trace_t& stock) {
#ifdef TIME_GROUND
        auto t=now();
        const bool ok=prepare(ray,mask);
        prepareTime+=now()-t;
        if(!ok)return;
        // A swept box must be a non-ray with a nonzero delta in these SDK headers.
        unsigned char isRay{},swept{};
        std::memcpy(&isRay,&ray.m_IsRay,1);
        std::memcpy(&swept,&ray.m_IsSwept,1);
        rayFlags+=isRay!=0 || swept!=1;
        auto baseline=SH_CALL(trace,&IEngineTrace::TraceRay);
        trace_t control;
        auto measure=[&](){
            const auto begin=now();
            baseline(ray,mask,&filter,&control);
            referenceTime+=now()-begin;
            ++checked;
            wrongReference+=differs(control,stock);
        };
        if(used%2==0)measure();
        t=now();
#else
        if(!prepare(ray,mask))return;
#endif
        trace_t trial;
        trace->TraceRayAgainstLeafAndEntityList(ray,*list,mask,&filter,&trial);
#ifdef TIME_GROUND
        listTime+=now()-t;
        if(used%2!=0)measure();
        if(trial.DidHit()) {
            ++retried;
            trace_t result;
            t=now();
            baseline(ray,mask,&filter,&result);
            retryTime+=now()-t;
            wrongAfter+=differs(result,stock);
        } else wrongAfter+=differs(trial,stock);
#endif
        ++used;
        if(stock.DidHit())++hits;
        else ++misses;
        const bool different=differs(trial,stock);
        wrong+=different;
        badMiss+=different&&!trial.DidHit();
        badHit+=different&&trial.DidHit();
    }
    void report(State L){
        api.createtable(L,0,12);
#define STAT(x) api.field(L,#x,x)
        STAT(groups);STAT(multiple);STAT(used);STAT(misses);STAT(hits);STAT(wrong);STAT(badMiss);STAT(badHit);
        STAT(foreign);STAT(empty);STAT(rayFlags);STAT(retried);
#ifdef TIME_GROUND
        STAT(checked);STAT(wrongAfter);STAT(wrongReference);
        STAT(listTime);STAT(referenceTime);STAT(retryTime);STAT(prepareTime);
#endif
#undef STAT
        api.setfield(L,-2,"ground");
        list.reset();
    }
} ground;
}
