#include "bridge.hpp"
namespace {
int inspect(State L) {
    if(!valid(L)) return 0;
    World w;
    if(auto err=w.read())return fail(L,err);
    int dynamic=0,hasgame=0;
    for(int i=0;i<w.count;++i) {
        auto* object=w.active[i];
        dynamic+=!object->IsStatic();
        hasgame+=object->GetGameData()!=nullptr;
    }
    api.createtable(L,0,6);
    api.field(L,"dt",w.dt);api.field(L,"gravity",w.gravity.z);
    api.field(L,"active",w.count);api.field(L,"dynamic",dynamic);
    api.field(L,"game_data",hasgame);api.field(L,"time",w.environment->GetSimulationTime());
    return 1;
}
}
MODULE_API int gmod13_open(State L){startup(L,inspect);return 0;}
