#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <string.h>
#include <dlfcn.h>
using cb = int(*)(void*);
static cb tmp,begin,mark,end,sample;
static double values[2];static int n=0;
extern "C" void lua_pushnumber(void*,double d){if(n<2)values[n++]=d;}
extern "C" void lua_pushcclosure(void*,cb f,int){tmp=f;}
extern "C" double lua_tonumber(void*,int){return 122;}
extern "C" void lua_setfield(void*,int,const char* key){
    if(!strcmp(key,"SSTProfileBegin"))begin=tmp;
    if(!strcmp(key,"SSTProfileMark"))mark=tmp;
    if(!strcmp(key,"SSTProfileEnd"))end=tmp;
    if(!strcmp(key,"SSTBenchmarkSample"))sample=tmp;
}
static bool ok(cb function) {
    if(!function)return false;
    n=0;
    return function(nullptr)==1 && n==1 && values[0]==1;
}
int main() {
    void* lib=dlopen("./deep.dll",RTLD_NOW|RTLD_LOCAL);
    if(!lib){fprintf(stderr,"%s\n",dlerror());return 1;}
    auto load=(cb)dlsym(lib,"gmod13_open"),unload=(cb)dlsym(lib,"gmod13_close");
    if(!load||!unload||load(nullptr)!=0||!mark||!sample)return 2;
    if(sample(nullptr)!=2||n!=2||values[0]<0||values[1]!=-1)return 3;
    if(!ok(begin))return 4;
    for (unsigned i=0;i<1000000;++i) mark(nullptr);
    double x=0;
    for(long i=0;i<65000000;++i)x=x*0.99000051+0.00001*i;
    if(!ok(end))return 5;
    if(unload(nullptr)!=0)return 6;
    dlclose(lib);
    printf("PASS dynamic probe callbacks %.5f\n",x);
}
