#pragma once
#include <array>
#include <algorithm>
#include <cmath>
#include <pthread.h>
#include "lua_api.hpp"
#include "source_interface.hpp"
#include "eiface.h"
#include "vphysics_interface.h"
#include "vphysics/friction.h"

namespace {
State mainState{};
pthread_t serverThread{};
Lua api{};
IPhysics* physics{};
IPhysicsCollision* collision{};
IVEngineServer* engine{};
int fail(State L,const char* problem){
    api.pushboolean(L,false);api.pushstring(L,problem);return 2;
}
bool startup(State L,Callback probe){
    if(!L||mainState||!api.resolve()) return false;
    mainState=L;serverThread=pthread_self();
    const auto factory=direct::factory(direct::physicsName);
    physics=direct::acquire<IPhysics>(factory,VPHYSICS_INTERFACE_VERSION);
    collision=direct::acquire<IPhysicsCollision>(factory,"VPhysicsCollision007");
    engine=direct::acquire<IVEngineServer>(direct::factory(direct::engineName),INTERFACEVERSION_VENGINESERVER);
    api.pushcclosure(L,probe,0);api.setfield(L,-10002,"SSTWorldProbe");
    return true;
}
bool valid(State L){return L==mainState && pthread_equal(serverThread,pthread_self()) && api.checkstack(L,10);}
constexpr int maxObjects=512;
struct World {
    IPhysicsEnvironment* environment{};
    int count=0;
    float dt=0;
    Vector gravity;
    std::array<IPhysicsObject*,maxObjects> active{};
    const char* read() {
        if(!physics||!collision||!engine) return "interfaces";
        environment=physics->GetActiveEnvironmentByIndex(0);
        if(!environment) return "environment";
        if(environment->IsInSimulation()) return "in_step";
        dt=environment->GetSimulationTimestep();
        if(!(dt>0&&dt<0.1f)) return "dt";
        gravity.Init();environment->GetGravity(&gravity);
        if(!std::isfinite(gravity.z)||gravity.z>=0||gravity.z< -5000) return "gravity";
        count=environment->GetActiveObjectCount();
        if(count<1 || count>maxObjects) return "active_count";
        environment->GetActiveObjects(active.data());
        if(environment->GetActiveObjectCount()!=count) return "count_changed";
        for(int i=0;i<count;++i) if(!active[i])return "missing_body";
        return nullptr;
    }
};
}
MODULE_API int gmod13_close(State L){
    if(L==mainState){mainState=nullptr;physics=nullptr;collision=nullptr;engine=nullptr;}
    return 0;
}
