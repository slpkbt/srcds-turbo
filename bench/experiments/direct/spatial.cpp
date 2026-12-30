// Standalone experimental server module. Public Source SDK interfaces only.
// Never keep a pointer to a live entity across a call or send one to a worker.
#include <cmath>
#include <cstdint>
#include <new>
#include <thread>
#include "lua_api.hpp"
#include "source_interface.hpp"
#include "geometry.hpp"
#include "toolframework/itoolentity.h"
#ifdef SST_BATCH_LAB
#include "batch_workers.hpp"
#endif

namespace {
struct Query { float center[3]; float radius; };

// In the compatible SDK GetCollisionAngles() already returns zero for
// world-aligned collision. A live query needs no copy of the complete OBB.
static inline bool testLive(ICollideable& c, const Query& q) {
    const auto& a=c.GetCollisionAngles();
    float v[3];
    if(a.x==0 && a.y==0 && a.z==0) {
        const auto& origin=c.GetCollisionOrigin();
        for(int i=0;i<3;++i) v[i]=q.center[i]-origin[i];
    } else {
        const auto& m=c.CollisionToWorldTransform();
        const float x=q.center[0]-m[0][3],y=q.center[1]-m[1][3],z=q.center[2]-m[2][3];
        for(int i=0;i<3;++i) v[i]=x*m[0][i]+y*m[1][i]+z*m[2][i];
    }
    const auto& lo=c.OBBMins();
    const auto& hi=c.OBBMaxs();
    float dist=0;
    for(int i=0;i<3;++i) {
        const auto lower=lo[i]-v[i], upper=v[i]-hi[i];
        const float d=lower>0 ? lower : (upper>0 ? upper : 0.0f);
        dist+=d*d;
    }
    return dist<q.radius*q.radius;
}
struct Result { int size; int ids[MAX_EDICTS]; };
struct Scene {
    int count;
    lab::Shape shapes[MAX_EDICTS];
    int indices[MAX_EDICTS];
};
constexpr int maxBatch=64;
struct Context {
    IVEngineServer* engine;
    IServerTools* tools;
    IServerGameEnts* entities;
    State owner;
    std::thread::id thread;
#ifdef SST_BATCH_LAB
    direct::BatchWorkers workers;
    direct::BatchStats last{};
#endif
    bool busy=false;
    Scene data;
    Query query[maxBatch];
    Result outputs[maxBatch];
    bool enabled(State L) const {
        return owner==L && thread==std::this_thread::get_id() && !busy;
    }
    template<bool collect> bool walk() {
        int visits=0;
        data.count=0;
        auto& result=outputs[0];
        result.size=0;
        const auto& q=query[0];
        for(auto* ent=tools->FirstEntity();ent;ent=tools->NextEntity(ent)) {
            if (++visits>MAX_EDICTS*2) return false;
            auto* e=entities->BaseEntityToEdict(ent);
            if (!e || e->IsFree() || !e->GetNetworkable()) continue;
            auto* c=e->GetCollideable();
            if(!c || data.count>=MAX_EDICTS) return false;
            if constexpr (collect) {
                lab::capture(*c,data.shapes[data.count]);
                data.indices[data.count++]=engine->IndexOfEdict(e);
            } else if (testLive(*c,q)) {
                if(result.size>=MAX_EDICTS) return false;
                result.ids[result.size++]=engine->IndexOfEdict(e);
            }
        }
        return true;
    }
};
Lua vm{};
Context* ctx{};

bool readNumber(State L,int pos,float& out) {
    if(vm.type(L,pos)!=3) return false;
    out=static_cast<float>(vm.tonumber(L,pos));
    return std::isfinite(out);
}

bool readQuery(State L,Query& q,int pos) {
    return readNumber(L,pos,q.center[0]) && readNumber(L,pos+1,q.center[1]) &&
           readNumber(L,pos+2,q.center[2]) && readNumber(L,pos+3,q.radius);
}

void evaluate(const Scene& scene,const Query& q,Result& result) {
    result.size=0;
    for(int i=0;i<scene.count;++i)
        if(lab::hits(scene.shapes[i],q.center,q.radius))
            result.ids[result.size++]=scene.indices[i];
}

// Resolve only after the native traversal. Calls to the Lua API can allocate.
bool emit(State L,const Result& result,int refs) {
    vm.createtable(L,result.size,0);
    for(int i=0;i<result.size;++i) {
        if(refs) {
            vm.rawgeti(L,refs,result.ids[i]);
            if(!vm.type(L,-1)) {
                vm.settop(L,-3); // discard the missing item and partial result
                return false;
            }
        } else vm.pushnumber(L,result.ids[i]);
        vm.rawseti(L,-2,i+1);
    }
    return true;
}
int single(State L) {
    if(!ctx || !ctx->enabled(L) || !readQuery(L,ctx->query[0],1)) return 0;
    if(!ctx->walk<false>()) return 0;
    ctx->busy=true;
    const bool withRefs=vm.type(L,5)==5;
    const bool complete=emit(L,ctx->outputs[0],withRefs?5:0);
    if(!complete) {
        emit(L,ctx->outputs[0],0);
        vm.pushboolean(L,1); // request translation of this first set of indices
    }
    ctx->busy=false;
    return complete ? 1 : 2;
}

int snapshotCost(State L) {
    if(!ctx || !ctx->enabled(L) || !ctx->walk<true>()) return 0;
    vm.pushnumber(L,ctx->data.count);
    return 1;
}
#ifdef SST_BATCH_LAB
struct Input {const Scene* scene; const Query* queries; Result* results;};
void range(const void* task,int first,int last) {
    auto& in=*static_cast<const Input*>(task);
    for(int i=first;i<last;++i) evaluate(*in.scene,in.queries[i],in.results[i]);
}
int configure(State L) {
    float count=0;
    if(!ctx || !ctx->enabled(L) || !readNumber(L,1,count) ||
       count<-1 || count>8 || count!=std::floor(count)) return 0;
    vm.pushnumber(L,ctx->workers.configure(int(count)));
    return 1;
}
int stats(State L) {
    if(!ctx || !ctx->enabled(L)) return 0;
    const auto s=ctx->last;
    vm.pushnumber(L,s.dispatched);
    vm.pushnumber(L,s.workerCpu);
    vm.pushnumber(L,s.lastStart);
    vm.pushnumber(L,s.wait);
    vm.pushnumber(L,s.elapsed);
    return 5;
}
#endif
int batch(State L) {
    if(!ctx || !ctx->enabled(L) || vm.type(L,1)!=5) return 0;
    const auto n=vm.objlen(L,1);
    if(!n || n%4 || n>4*maxBatch || !vm.checkstack(L,8)) return 0;
    const int count=static_cast<int>(n/4);
    const int refs=vm.type(L,2)==5 ? 2 : 0;
    for(int i=0;i<count;++i) {
        for(int k=1;k<=4;++k) vm.rawgeti(L,1,i*4+k);
        if(!readQuery(L,ctx->query[i],-4)) return 0;
        vm.settop(L,-5);
    }
    if(!ctx->walk<true>()) return 0;
#ifdef SST_BATCH_LAB
    const Input in{&ctx->data,ctx->query,ctx->outputs};
    ctx->last=ctx->workers.execute(count,&in,range);
#else
    for(int i=0;i<count;++i) evaluate(ctx->data,ctx->query[i],ctx->outputs[i]);
#endif
    ctx->busy=true;
    vm.createtable(L,count,0);
    for(int i=0;i<count;++i) {
        if(!emit(L,ctx->outputs[i],refs)) {ctx->busy=false;return 0;}
        vm.rawseti(L,-2,i+1);
    }
    ctx->busy=false;
    return 1;
}
}

#ifdef SST_COMBINED
#define gmod13_open open_spatial
#define gmod13_close close_spatial
#endif
MODULE_API int gmod13_open(State L) {
    if(!L || ctx || !vm.resolve()) return 0;
    auto ef=direct::factory(direct::engineName), sf=direct::factory(direct::gameName);
    auto* engine=direct::acquire<IVEngineServer>(ef,INTERFACEVERSION_VENGINESERVER);
    auto* tools=direct::acquire<IServerTools>(sf,VSERVERTOOLS_INTERFACE_VERSION_2);
    auto* entities=direct::acquire<IServerGameEnts>(sf,INTERFACEVERSION_SERVERGAMEENTS);
    if(!engine || !tools || !entities) return 0;
    ctx=new(std::nothrow) Context;
    if(!ctx) return 0;
    ctx->engine=engine; ctx->tools=tools; ctx->entities=entities;
    ctx->owner=L; ctx->thread=std::this_thread::get_id();
    vm.createtable(L,0,3);
    vm.func(L,"query",single);
    vm.func(L,"captureCount",snapshotCost);
    vm.func(L,"batch",batch);
#ifdef SST_BATCH_LAB
    vm.func(L,"configure",configure);
    vm.func(L,"stats",stats);
#endif
    vm.setfield(L,-10002,"SSTSpatial");
    return 0;
}
MODULE_API int gmod13_close(State L) {
    if(ctx && ctx->owner==L) {delete ctx;ctx=nullptr;}
    return 0;
}
