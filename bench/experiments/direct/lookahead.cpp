// Experimental CPU-cache hint. Prefetch only the addresses returned by the
// supported server interfaces. Never follow private fields or retain pointers.
#include <cmath>
#include <thread>
#include "source_interface.hpp"
#include "lua_api.hpp"
#include "eiface.h"
namespace {
Lua vm{};
IVEngineServer* game{};
State owner{};
std::thread::id mainThread;
int hint(State L) {
    if(L!=owner || std::this_thread::get_id()!=mainThread || !game ||
       vm.type(L,1)!=3 || vm.type(L,2)!=3) return 0;
    const double begin=vm.tonumber(L,1),end=vm.tonumber(L,2);
    if(!(begin>=1 && end>=begin && end<=128 && std::floor(begin)==begin && std::floor(end)==end))
        return 0;
    for(int i=int(begin);i<=int(end);++i) {
        auto* e=game->PEntityOfEntIndex(i);
        if(!e || e->IsFree()) continue;
        auto* p=e->GetUnknown();
        if(!p) continue;
        if(auto* collision=p->GetCollideable()) __builtin_prefetch(collision,0,3);
        if(auto* entity=p->GetBaseEntity()) __builtin_prefetch(entity,0,3);
        if(auto* network=e->GetNetworkable()) __builtin_prefetch(network,0,3);
    }
    return 0;
}
}
MODULE_API int gmod13_open(State L) {
    if(!L || owner || !vm.resolve()) return 0;
    game=direct::acquire<IVEngineServer>(direct::factory(direct::engineName),INTERFACEVERSION_VENGINESERVER);
    if(!game) return 0;
    owner=L;
    mainThread=std::this_thread::get_id();
    vm.pushcclosure(L,hint,0);
    vm.setfield(L,-10002,"SSTPlayerHint");
    return 0;
}
MODULE_API int gmod13_close(State L) {
    if(L==owner) {owner=nullptr;game=nullptr;}
    return 0;
}
