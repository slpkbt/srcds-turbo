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
    int (*gettop)(State){};
    int (*getmetatable)(State,int){};
    void (*remove)(State,int){};
    void (*insert)(State,int){};
    int (*rawequal)(State,int,int){};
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
        GET(gettop); GET(getmetatable); GET(remove); GET(insert); GET(rawequal);
#undef GET
        if(h)dlclose(h);
        return getfield&&pushvalue&&call&&toboolean&&error&&gettop&&getmetatable&&remove&&insert&&rawequal;
    }
} vm;
bool live(State L){return L==owner&&pthread_equal(thread,pthread_self())&&api.checkstack(L,16);}
int fail(State L,const char* why){api.pushstring(L,why);return vm.error(L);}
void method(State L,int index,const char* name){
    // Resolve player methods directly only for the exact, live Player
    // lookup function. Read each method at its call site, including after
    // SetPlaybackRate or other potentially reentrant callbacks.
    if(index==1){
        vm.getfield(L,globals-3,"__index");
        const bool plain=vm.rawequal(L,-1,globals-8);
        api.settop(L,-2);
        if(plain){
            vm.getfield(L,globals-3,name);
            if(api.type(L,-1)==0){api.settop(L,-2);vm.getfield(L,globals-7,name);}
            if(api.type(L,-1)!=0){vm.pushvalue(L,index);return;}
            api.settop(L,-2);
        }
    }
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
    mathcall(L,"min");
    if(vm.rawequal(L,-1,globals-9)&&std::isfinite(factor)){
        api.settop(L,-2);api.pushnumber(L,factor>2?2:factor);
    }else{
        api.pushnumber(L,factor);api.pushnumber(L,2);vm.call(L,2,1);
    }
    // Index 6 is the original return, passed unmodified if no override applies.
    method(L,1,"WaterLevel");vm.call(L,1,1);
    if(api.type(L,-1)!=3)return fail(L,"WaterLevel must be numeric");
    const bool swimming=api.tonumber(L,-1)>=2;
    api.settop(L,6);
    int selected=6;
    if(swimming){
        mathcall(L,"max");
        if(vm.rawequal(L,-1,globals-10)&&api.type(L,6)==3&&std::isfinite(api.tonumber(L,6))){
            const double value=api.tonumber(L,6);
            api.settop(L,-2);api.pushnumber(L,value<.5?.5:value);
        }else{vm.pushvalue(L,6);api.pushnumber(L,.5);vm.call(L,2,1);}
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
    api.settop(L,-2);
    if(vm.rawequal(L,-3,globals-11)&&api.type(L,-2)==3&&api.tonumber(L,-2)==(typing?1:0)){
        // The unmodified zero-delta branch only returns the target.
        api.settop(L,-4);api.pushnumber(L,typing?1:0);
    }else{
        api.pushnumber(L,delta);vm.call(L,3,1);
    }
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
// Lua 5.1 publicly defined closure pseudo-indices.
constexpr int enabled=globals-1, gamemode=globals-2, playerMeta=globals-3;
constexpr int binding=globals-4, original=globals-5, poses=globals-6;
bool match(State L){
    if(!vm.rawequal(L,1,gamemode))return false;
    const int top=vm.gettop(L);
    api.rawgeti(L,enabled,1);
    bool ok=vm.toboolean(L,-1);
    if(ok){
        vm.getfield(L,globals,"GAMEMODE");
        ok=vm.rawequal(L,-1,gamemode);
    }
    if(ok){
        vm.getfield(L,globals,"SSTPost");
        ok=vm.rawequal(L,-1,binding);
    }
    if(ok){
        vm.getfield(L,globals,"_HOLYLIB");
        ok=!vm.toboolean(L,-1);
    }
    if(ok){
        vm.getfield(L,globals,"CLIENT");
        ok=!vm.toboolean(L,-1);
    }
    if(ok)ok=vm.getmetatable(L,2)&&vm.rawequal(L,-1,playerMeta);
    api.settop(L,top);
    return ok;
}
int delegate(State L){
    const int n=vm.gettop(L);
    vm.pushvalue(L,original);vm.insert(L,1);
    vm.call(L,n,-1);
    return vm.gettop(L);
}
int boundAnimation(State L){
    if(!live(L))return fail(L,"Inactive post module");
    if(vm.gettop(L)<4 || api.type(L,4)!=3 || !match(L))return delegate(L);
    api.settop(L,4);
    vm.remove(L,1);
    vm.pushvalue(L,poses);
    return animate(L);
}
int boundGesture(State L){
    if(!live(L))return fail(L,"Inactive post module");
    if(vm.gettop(L)<2 || !match(L))return delegate(L);
    vm.remove(L,1);
    return gesture(L);
}
int bind(State L){
    if(!live(L)||vm.gettop(L)!=12)return 0;
    for(int i=1;i<=7;i++)if(api.type(L,i)!=(i<5?5:6))return 0;
    for(int i=0;i<2;++i){
        for(int arg=1;arg<=4;++arg)vm.pushvalue(L,arg);
        vm.pushvalue(L,5+i);
        vm.pushvalue(L,7);
        for(int arg=8;arg<=12;++arg)vm.pushvalue(L,arg);
        api.pushcclosure(L,i?boundGesture:boundAnimation,11);
    }
    return 2;
}

}
MODULE_API int gmod13_open(State L){
    if(!L||owner||!api.resolve()||!vm.load())return 0;
    owner=L;thread=pthread_self();
    api.createtable(L,0,4);
    api.func(L,"bind",bind);
    api.func(L,"rate",rate);
    api.setfield(L,globals,"SSTPost");
    return 0;
}
MODULE_API int gmod13_close(State L){
    if(L==owner)owner=nullptr;
    return 0;
}
