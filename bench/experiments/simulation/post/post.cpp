// Optional server animation experiment, using only the public Lua 5.1 API.
// No Lua or player objects are retained between calls.
#include "lua_api.hpp"
#include <pthread.h>
#include <cmath>

namespace {
constexpr int globals=-10002;
Lua api{};
State owner=nullptr;
pthread_t thread{};
struct Calls {
    void (*getfield)(State,int,const char*){};
    void (*pushvalue)(State,int){};
    void (*call)(State,int,int){};
    int (*toboolean)(State,int){};
    int (*error)(State){};
    bool load(){
        void* h=nullptr;
        dl_iterate_phdr([](dl_phdr_info* info,size_t,void* out){
            const char* path=info->dlpi_name;
            const char* sep=std::strrchr(path,'/');
            if(!std::strcmp(sep?sep+1:path,"lua_shared.so")){
                *static_cast<void**>(out)=dlopen(path,RTLD_NOW|RTLD_NOLOAD);
                return 1;
            }
            return 0;
        }, &h);
        auto sym=[&](const char* name){return dlsym(h?h:RTLD_DEFAULT,name);};
#define GET(k) k=reinterpret_cast<decltype(k)>(sym("lua_" #k))
        GET(getfield); GET(pushvalue); GET(call); GET(toboolean); GET(error);
#undef GET
        if(h)dlclose(h);
        return getfield&&pushvalue&&call&&toboolean&&error;
    }
} vm;
bool live(State L){return L==owner&&pthread_equal(thread,pthread_self())&&api.checkstack(L,16);}
int fail(State L,const char* why){api.pushstring(L,why);return vm.error(L);}
void method(State L,int index,const char* name){
    vm.getfield(L,index,name);
    vm.pushvalue(L,index);
}
void mathcall(State L,const char* name){
    vm.getfield(L,globals,"math");
    vm.getfield(L,-1,name);
}
bool boolean(State L,const char* name){
    method(L,1,name);
    vm.call(L,1,1);
    const bool result=vm.toboolean(L,-1);
    api.settop(L,-2);
    return result;
}
// No hidden state. Inputs from GLua are length, maximum, water, grounded.
int rate(State L){
    if(!live(L) || api.type(L,1)!=3 || api.type(L,2)!=3 || api.type(L,3)!=3)return 0;
    const double speed=api.tonumber(L,1),limit=api.tonumber(L,2),level=api.tonumber(L,3);
    if(!std::isfinite(speed)||!std::isfinite(limit)||!std::isfinite(level)||limit<=0)return 0;
    double f=speed>.2?speed/limit:1.0;
    f=f>2?2:f;
    if(level>=2)f=f<.5?.5:f;
    else if(!vm.toboolean(L,4)&&speed>=1000)f=.1;
    api.pushnumber(L,f);
    return 1;
}
// Inputs are player, velocity, maximum and the guarded seat-pose helper.
// Retain live method lookups including overrides made inside a callback.
int animate(State L){
    if(!live(L) || api.type(L,3)!=3 || api.type(L,4)!=6)return fail(L,"Invalid animation inputs");
    api.settop(L,4);
    method(L,2,"Length");vm.call(L,1,1);
    if(api.type(L,-1)!=3)return fail(L,"Length must be numeric");
    const double speed=api.tonumber(L,-1);
    const double factor=speed>.2?speed/api.tonumber(L,3):1.0;
    api.settop(L,4);
    mathcall(L,"min");api.pushnumber(L,factor);api.pushnumber(L,2);vm.call(L,2,1);
    // Index 6 is the original return, passed unmodified if no override applies.
    method(L,1,"WaterLevel");vm.call(L,1,1);
    if(api.type(L,-1)!=3)return fail(L,"WaterLevel must be numeric");
    const bool swimming=api.tonumber(L,-1)>=2;
    api.settop(L,6);
    int selected=6;
    if(swimming){
        mathcall(L,"max");vm.pushvalue(L,6);api.pushnumber(L,.5);vm.call(L,2,1);
        selected=8;
    }else if(!boolean(L,"IsOnGround") && speed>=1000){
        api.pushnumber(L,.1);selected=7;
    }
    method(L,1,"SetPlaybackRate");vm.pushvalue(L,selected);vm.call(L,2,0);
    api.settop(L,4);
    if(boolean(L,"InVehicle")){
        vm.pushvalue(L,4);vm.pushvalue(L,1);vm.call(L,1,0);
    }
    vm.getfield(L,globals,"GAMEMODE");
    method(L,5,"GrabEarAnimation");vm.pushvalue(L,1);vm.call(L,2,0);
    return 0;
}
int gesture(State L){
    if(!live(L))return fail(L,"Invalid gesture context");
    api.settop(L,2);
    int index=2;
    if(!vm.toboolean(L,2)){
        method(L,1,"GetTable");vm.call(L,1,1);index=3;
    }
    constexpr const char* field="ChatGestureWeight";
    vm.getfield(L,index,field);
    if(!vm.toboolean(L,-1)){api.settop(L,-2);api.pushnumber(L,0);}
    api.setfield(L,index,field);
    if(boolean(L,"IsPlayingTaunt"))return 0;
    const bool typing=boolean(L,"IsTyping");
    mathcall(L,"Approach");
    vm.getfield(L,index,field);api.pushnumber(L,typing?1:0);
    vm.getfield(L,globals,"FrameTime");vm.call(L,0,1);
    if(api.type(L,-1)!=3)return fail(L,"FrameTime must be numeric");
    const double delta=api.tonumber(L,-1)*5.0;
    api.settop(L,-2);api.pushnumber(L,delta);vm.call(L,3,1);
    api.setfield(L,index,field);
    api.settop(L,index);
    vm.getfield(L,index,field);
    if(api.type(L,-1)!=3)return fail(L,"Gesture weight must be numeric");
    if(api.tonumber(L,-1)>0){
        method(L,1,"AnimRestartGesture");
        vm.getfield(L,globals,"GESTURE_SLOT_VCD");vm.getfield(L,globals,"ACT_GMOD_IN_CHAT");
        api.pushboolean(L,1);vm.call(L,4,0);
        method(L,1,"AnimSetGestureWeight");
        vm.getfield(L,globals,"GESTURE_SLOT_VCD");vm.getfield(L,index,field);
        vm.call(L,3,0);
    }
    return 0;
}
}
MODULE_API int gmod13_open(State L){
    if(!L||owner||!api.resolve()||!vm.load())return 0;
    owner=L;thread=pthread_self();
    api.createtable(L,0,3);
    api.func(L,"animate",animate);
    api.func(L,"gesture",gesture);
    api.func(L,"rate",rate);
    api.setfield(L,globals,"SSTPost");
    return 0;
}
MODULE_API int gmod13_close(State L){
    if(L==owner)owner=nullptr;
    return 0;
}
