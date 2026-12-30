#include <cstdint>
#include <cmath>
#include "source_interface.hpp"
#include "lua_api.hpp"
#include "eiface.h"

#include "engine/IEngineTrace.h"
#include "toolframework/itoolentity.h"

namespace {
Lua vm{};
IVEngineServer* engine{};

IEngineTrace* traces{};
IServerTools* tools{};
IServerGameEnts* gameEnts{};
State owner{};
int observe(State L) {
    if (L!=owner || !engine) return 0;
    vm.createtable(L,0,7);
    vm.field(L,"limit",MAX_EDICTS);
    vm.field(L,"slotCount",engine->GetEntityCount());

    int count=0, read=0;
    for(int i=0;i<MAX_EDICTS;++i) {
        auto* e=engine->PEntityOfEntIndex(i);
        if(!e || e->IsFree() || !e->GetNetworkable()) continue;
        if(engine->IndexOfEdict(e)!=i) return 1;
        ++count;
        if(e->GetCollideable()) ++read;
    }
    vm.field(L,"networked",count);
    vm.field(L,"collision",read);
    if (tools && gameEnts) {
        vm.createtable(L,count,0);
        int i=0,visited=0;
        for(auto* ent=tools->FirstEntity();ent && visited<MAX_EDICTS*2;ent=tools->NextEntity(ent)) {
            ++visited;
            auto* ed=gameEnts->BaseEntityToEdict(ent);
            if (!ed || ed->IsFree() || !ed->GetNetworkable()) continue;
            vm.pushnumber(L,engine->IndexOfEdict(ed));
            vm.rawseti(L,-2,++i);
        }
        vm.setfield(L,-2,"order");
        vm.field(L,"walked",visited);
    }
    return 1;
}
int bounds(State L) {
    if (L!=owner || !engine || vm.type(L,1)!=3) return 0;

    const double id = vm.tonumber(L,1);
    if (!(id>=0 && id<MAX_EDICTS) || id!=std::floor(id)) return 0;
    auto* e=engine->PEntityOfEntIndex(int(id));
    if (!e || e->IsFree() || !e->GetNetworkable() || engine->IndexOfEdict(e)!=id) return 0;
    auto* c=e->GetCollideable();
    if (!c) return 0;
    const auto& lo=c->OBBMins();
    const auto& hi=c->OBBMaxs();
    const auto& p=c->GetCollisionOrigin();
    const auto& matrix=c->CollisionToWorldTransform();
    double numbers[23]{};
    for(int i=0;i<3;++i) {
        numbers[i]=lo[i];numbers[3+i]=hi[i];numbers[6+i]=p[i];
        for(int k=0;k<4;++k) numbers[9+4*i+k]=matrix[i][k];
    }
    numbers[21]=c->GetSolid(); numbers[22]=c->GetSolidFlags();
    vm.createtable(L,23,0);
    int index=0;
    for(auto n:numbers) {vm.pushnumber(L,n);vm.rawseti(L,-2,++index);}
    return 1;
}
int counts(State L) {
    if(L!=owner || !traces) return 0;
    for(int i=0;i<3;++i) vm.pushnumber(L,traces->GetStatByIndex(i,false));
    return 3;
}
}
MODULE_API int gmod13_open(State L) {
    if (!L || owner || !vm.resolve()) return 0;
    const auto ef = direct::factory(direct::engineName);
    engine=direct::acquire<IVEngineServer>(ef,INTERFACEVERSION_VENGINESERVER);

    traces=direct::acquire<IEngineTrace>(ef,INTERFACEVERSION_ENGINETRACE_SERVER);
    auto sf=direct::factory(direct::gameName);
    tools=direct::acquire<IServerTools>(sf,VSERVERTOOLS_INTERFACE_VERSION_2);
    gameEnts=direct::acquire<IServerGameEnts>(sf,INTERFACEVERSION_SERVERGAMEENTS);
    owner=L;
    vm.pushcclosure(L,observe,0);vm.setfield(L,-10002,"SSTDirect");
    vm.pushcclosure(L,bounds,0);vm.setfield(L,-10002,"SSTBounds");
    vm.pushcclosure(L,counts,0);vm.setfield(L,-10002,"SSTTraceCounts");
    return 0;
}
MODULE_API int gmod13_close(State L) {
    if(owner==L) { owner=nullptr;engine=nullptr;traces=nullptr;tools=nullptr;gameEnts=nullptr; }
    return 0;
}
