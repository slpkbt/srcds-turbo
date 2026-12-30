#pragma once
// Called only in the diagnostic variant. Never own or override an engine trace.
#include <gametrace.h>
#ifdef CHECK_GROUND
#include "ground_list.hpp"
#endif
SH_DECL_HOOK4_void(IEngineTrace,TraceRay,SH_NOATTRIB,0,const Ray_t&,unsigned int,ITraceFilter*,trace_t*);
namespace {
struct RayReading {
    Vector center,offset,delta,extents;
    unsigned mask;
    float fraction;
    float nz;
    bool hit,solid,all;
    bool matches(const RayReading& x)const {
        return mask==x.mask && center==x.center && offset==x.offset &&
            delta==x.delta && extents==x.extents;
    }
} recent[96]{}, sample[32]{};
struct RayStats {
    int count{},duplicates{},different{},hits{},inside{},full{},overflow{},total{},onMoves{},onFinish{};
    int sampleSize{},limit{},groups[3]{};
} rays;
void beforeCommand(){
    rays.count=0;
#ifdef CHECK_GROUND
    ground.clear();
#endif
}
void afterRay(const Ray_t& r,unsigned int mask,ITraceFilter*,trace_t* t){
    if(here() && move.opened==1 && t) {
        ++rays.total;
#ifdef CHECK_GROUND
        ground.compare(r,mask,*t);
#endif
        auto& n=rays.count;
        if(n<96) {
            RayReading x{r.m_Start,r.m_StartOffset,r.m_Delta,r.m_Extents,mask,t->fraction,
                t->DidHit() && !t->allsolid ? t->plane.normal.z : 0.0f,t->DidHit(),t->startsolid,t->allsolid};
            ++rays.groups[mask==MASK_PLAYERSOLID?0:mask==MASK_SOLID?1:2];
            rays.hits+=x.hit;rays.inside+=x.solid;
            for(int i=0;i<n;++i) if(x.matches(recent[i])){
                ++rays.duplicates;
                const auto& b=recent[i];
                if(x.fraction!=b.fraction || x.nz!=b.nz || x.solid!=b.solid || x.all!=b.all)++rays.different;
                break;
            }
            recent[n++]=x;
        }else ++rays.overflow;
    }
    RETURN_META(MRES_IGNORED);
}
void afterCommand() {
    if(!rays.count)return;
    ++rays.full;
    if(rays.sampleSize==0 || rays.full==rays.limit) {
        rays.sampleSize=std::min(rays.count,32);
        for(int i=0;i<rays.sampleSize;++i)sample[i]=recent[i];
    }
}
int mark(State L){
    if(L==owner&&here()&&move.opened){
        if(api.tonumber(L,1)==1){
            ++rays.onMoves;
#ifdef CHECK_GROUND
            if(api.type(L,2)==3)ground.mark(int(api.tonumber(L,2)));
#endif
        }
        else ++rays.onFinish;
    }
    return 0;
}
void rayReport(State L){
#ifdef CHECK_GROUND
    ground.report(L);
#endif
    api.createtable(L,0,12);
#define N(k) api.field(L,#k,rays.k)
    N(total);N(duplicates);N(different);N(hits);N(inside);N(overflow);N(full);N(onMoves);N(onFinish);
#undef N
    api.field(L,"playersolid",rays.groups[0]);
    api.field(L,"solid",rays.groups[1]);
    api.field(L,"other",rays.groups[2]);
    api.setfield(L,-2,"rays");
    api.createtable(L,rays.sampleSize,0);
    for(int i=0;i<rays.sampleSize;++i){
        const auto& r=sample[i];
        api.createtable(L,17,0);
        int k=0;
        for(const auto* v:{&r.center,&r.offset,&r.delta,&r.extents})for(int axis=0;axis<3;++axis){
            api.pushnumber(L,(*v)[axis]);api.rawseti(L,-2,++k);
        }
        for(double n:{double(r.mask),double(r.fraction),double(r.nz),double(r.solid),double(r.all)}){
            api.pushnumber(L,n);api.rawseti(L,-2,++k);
        }
        api.rawseti(L,-2,i+1);
    }
    api.setfield(L,-2,"sample");
}
}
