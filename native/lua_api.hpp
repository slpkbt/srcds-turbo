#pragma once
// Public Lua 5.1 ABI. Resolve the functions of the running VM, never link
// another Lua runtime or read private fields from lua_State.
#include <cstddef>
#ifdef _WIN32
# define WIN32_LEAN_AND_MEAN
# define NOMINMAX
# include <windows.h>
# include <mmsystem.h>
# define MODULE_API extern "C" __declspec(dllexport)
#else
# include <dlfcn.h>
# include <link.h>
# include <unistd.h>
# include <cstring>
# define MODULE_API extern "C" __attribute__((visibility("default")))
#endif

struct lua_State;
using State=lua_State*;
using Callback=int(*)(State);
struct Lua {
    int (*type)(State,int);
    double (*tonumber)(State,int);
    const char* (*tolstring)(State,int,size_t*);
    void (*settop)(State,int);
    void (*pushboolean)(State,int);
    void (*pushnumber)(State,double);
    void (*pushstring)(State,const char*);
    void (*pushcclosure)(State,Callback,int);
    void (*createtable)(State,int,int);
    void (*setfield)(State,int,const char*);
    void (*rawgeti)(State,int,int);
    void (*rawseti)(State,int,int);
    size_t (*objlen)(State,int);
    int (*checkstack)(State,int);
    bool resolve() {
#ifdef _WIN32
        auto handle=GetModuleHandleW(L"lua_shared.dll");
        if (!handle) return false;
        auto find=[&](const char* key){return GetProcAddress(handle,key);};
#else
        void* handle=nullptr;
        dl_iterate_phdr([](dl_phdr_info* info,size_t,void* ptr){
            auto name=info->dlpi_name;
            const auto slash=std::strrchr(name,'/');
            if (!std::strcmp(slash?slash+1:name,"lua_shared.so")) {
                *static_cast<void**>(ptr)=dlopen(name,RTLD_NOW|RTLD_NOLOAD);
                return 1;
            }
            return 0;
        },&handle);
        auto find=[&](const char* key){return dlsym(handle?handle:RTLD_DEFAULT,key);};
#endif
        bool ok=true;
#define LOAD(key) key=reinterpret_cast<decltype(key)>(find("lua_" #key));ok=ok&&key
        LOAD(type);LOAD(tonumber);LOAD(tolstring);LOAD(settop);LOAD(pushboolean);
        LOAD(pushnumber);LOAD(pushstring);LOAD(pushcclosure);LOAD(createtable);
        LOAD(setfield);LOAD(rawgeti);LOAD(rawseti);LOAD(objlen);LOAD(checkstack);
#undef LOAD
#ifndef _WIN32
        if (handle) dlclose(handle);
#endif
        return ok;
    }
    void field(State L,const char* key,double v) const {pushnumber(L,v);setfield(L,-2,key);}
    void func(State L,const char* key, Callback f) const {pushcclosure(L,f,0);setfield(L,-2,key);}
};
