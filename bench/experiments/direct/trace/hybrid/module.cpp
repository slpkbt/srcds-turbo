#include "lua_api.hpp"
#include "source_interface.hpp"
#include "tracebench.hpp"
#include <pthread.h>
namespace {
Lua api{};
State owner=nullptr;
IEngineTrace* trace=nullptr;
IVEngineServer* engine=nullptr;
pthread_t mainThread{};
using namespace pilot;

int fail(State L,const char* why) {
    api.pushboolean(L,0);
    api.pushstring(L,why);
    return 2;
}
bool read(State L,int table,int index,double& value) {
    api.rawgeti(L,table,index);
    bool numeric=api.type(L,-1)==3;
    value=api.tonumber(L,-1);
    api.settop(L,-2);
    return numeric && std::isfinite(value);
}
int probe(State L) {
    if(L!=owner || !pthread_equal(mainThread,pthread_self()))return 0;
    if(!api.checkstack(L,6))return 0;
    if(!trace || !engine)return fail(L,"engine_interface");
    if(api.type(L,1)!=5 || api.type(L,2)!=5 || api.type(L,3)!=3 || api.type(L,4)!=3 || api.type(L,5)!=3)
        return fail(L,"expected rows,ids,interval,first,rays");
    const auto n=api.objlen(L,2);
    if(n==0 || n>limit || api.objlen(L,1)!=12*n)return fail(L,"invalid row count");
    const double dt=api.tonumber(L,3),first=api.tonumber(L,4),count=api.tonumber(L,5);
    if(!(dt>0 && dt<=0.1) || (first!=0 && first!=1) || (count!=2 && count!=6))return fail(L,"invalid parameters");
    const double mode=api.tonumber(L,6);
    if(!(mode>=0 && mode<=7) || std::floor(mode)!=mode)return fail(L,"invalid mode");
    Diagnostics d{};
    d.mode=int(mode);
    try {
        auto batch=std::make_unique<Actor[]>(n);
        bool seen[limit+1]={};
        for(int i=0;i<int(n);++i){
            auto& actor=batch[i];
            float data[12];
            for(int k=0;k<12;++k){
                double x;
                if(!read(L,1,i*12+k+1,x) || std::abs(x)>65536.0)return fail(L,"invalid number");
                data[k]=float(x);
            }
            if(!actor.configure(data,float(dt)))return fail(L,"invalid geometry");
            double id;
            if(!read(L,2,i+1,id) || id<1 || id>limit || id!=std::floor(id))return fail(L,"invalid id");
            actor.id=int(id);
            if(seen[actor.id])return fail(L,"duplicate id");
            seen[actor.id]=true;
            auto* player=engine->PEntityOfEntIndex(actor.id);
            if(!player || player->IsFree() || !player->GetNetworkable())return fail(L,"player disconnected");
            auto* collision=player->GetCollideable();
            if(!collision || !(actor.filter.player=collision->GetEntityHandle()))return fail(L,"missing player handle");
        }
        if(!measure(*trace,batch.get(),int(n),int(count),first==1,d))return fail(L,"clock or list bounds");
    } catch(...) {return fail(L,"C++ exception");}
    api.createtable(L,0,84);
#define PILOT_EMIT(key) api.field(L,#key,d.key)
    PILOT_EMIT(actors); PILOT_EMIT(rays); PILOT_EMIT(hits); PILOT_EMIT(startsolid); PILOT_EMIT(mismatches);
    PILOT_EMIT(first); PILOT_EMIT(sweep); PILOT_EMIT(first_bits); PILOT_EMIT(direct_frac); PILOT_EMIT(list_frac);
    PILOT_EMIT(max_delta); PILOT_EMIT(leaves); PILOT_EMIT(entities); PILOT_EMIT(max_leaves); PILOT_EMIT(max_entities);
    PILOT_EMIT(direct_us); PILOT_EMIT(list_us);
    PILOT_EMIT(mode);
    PILOT_EMIT(retries);
    PILOT_EMIT(raw);
    PILOT_EMIT(direct_miss);
    PILOT_EMIT(list_miss);
    PILOT_EMIT(both_miss);
    PILOT_EMIT(both_hit);
    PILOT_EMIT(starts);
    PILOT_EMIT(ends);
    PILOT_EMIT(entry);
    PILOT_EMIT(exit);
    PILOT_EMIT(identical_t);
    PILOT_EMIT(start_both);
    PILOT_EMIT(start_one);
    PILOT_EMIT(raw_fraction);
    PILOT_EMIT(raw_left);
    PILOT_EMIT(raw_ent);
    PILOT_EMIT(raw_masks);
    PILOT_EMIT(raw_surf);
    PILOT_EMIT(misses_with_other);
    PILOT_EMIT(misses_without_self);
    PILOT_EMIT(misses_many_leaves);
    PILOT_EMIT(known_empty);
    PILOT_EMIT(with_other);
    PILOT_EMIT(missing_self);
    PILOT_EMIT(many_leaves);
    PILOT_EMIT(miss_mask);
    PILOT_EMIT(max_start);
    PILOT_EMIT(max_end);
    PILOT_EMIT(miss_delta);
    PILOT_EMIT(max_raw_delta);
    PILOT_EMIT(max_left_delta);
    PILOT_EMIT(list_hits);
    PILOT_EMIT(repeat_disagrees);
    PILOT_EMIT(first_raw);
    PILOT_EMIT(first_raw_bits);
    PILOT_EMIT(first_raw_index);
    PILOT_EMIT(raw_direct);
    PILOT_EMIT(raw_cached);
    PILOT_EMIT(left_direct);
    PILOT_EMIT(left_cached);
#undef PILOT_EMIT
    const char* keys[]={"solids","fraction","entity","position","plane","contents","surface","part"};
    for(int i=0;i<8;++i)api.field(L,keys[i],d.counts[i]);
    char name[]="raw1",miss[]="miss1";
    for(int k=0;k<6;++k) {
        name[3]=miss[4]=char('1'+k);
        api.field(L,name,d.raw_by_sweep[k]);api.field(L,miss,d.misses_by_sweep[k]);
    }
    return 1;
}
}
MODULE_API int gmod13_open(State L) {
    if(!L || owner || !api.resolve())return 0;
    owner=L;
    mainThread=pthread_self();
    auto f=direct::factory(direct::engineName);
    engine=direct::acquire<IVEngineServer>(f,INTERFACEVERSION_VENGINESERVER);
    trace=direct::acquire<IEngineTrace>(f,INTERFACEVERSION_ENGINETRACE_SERVER);
    api.pushcclosure(L,probe,0);
    api.setfield(L,-10002,"SSTTracePilot");
    return 0;
}
MODULE_API int gmod13_close(State L) {
    if(owner==L){owner=nullptr;engine=nullptr;trace=nullptr;}
    return 0;
}
