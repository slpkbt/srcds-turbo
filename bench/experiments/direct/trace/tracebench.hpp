#pragma once
#include <array>
#include <memory>
#include <cstring>
#include <cmath>
#include <cstdint>
#include <algorithm>
#include <time.h>

#include <eiface.h>
#include <gametrace.h>
#include <engine/IEngineTrace.h>
#include <bspfile.h>
static_assert(sizeof(void*)==8);
static_assert(MAX_MAP_LEAFS>=65536);
namespace pilot {
constexpr int sweeps=6, limit=128;
inline double stamp() {
    timespec t{};
    if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t)) return -1.0;
    return double(t.tv_sec)*1000000.0+double(t.tv_nsec)*0.001;
}

struct Exclude final : CTraceFilter {
    IHandleEntity* player=nullptr;
    bool ShouldHitEntity(IHandleEntity* target,int) override {return target!=player;}
};

struct Pair {
    CGameTrace normal,cached;
    static void clear(CGameTrace& tr) {
        tr.startpos.Init();tr.endpos.Init();tr.plane.normal.Init();
        tr.plane.dist=0;tr.plane.type=0;tr.plane.signbits=0;
        tr.fraction=1;tr.fractionleftsolid=0;tr.allsolid=false;tr.startsolid=false;
        tr.contents=0;tr.dispFlags=0;
        tr.surface.name=nullptr;tr.surface.flags=0;tr.surface.surfaceProps=0;
        tr.m_pEnt=nullptr;tr.hitgroup=0;tr.physicsbone=0;tr.hitbox=0;
    }
    Pair(){clear(normal);clear(cached);}
};

struct Actor {
    Vector low,high,pos,goal;
    Exclude filter;
    int id=0;
    Ray_t ray[sweeps];
    Pair outcomes[sweeps];

    bool configure(const float* values,float dt) {
        for(int k=0;k<12;++k) {
            if(!std::isfinite(values[k]) || std::abs(values[k])>(k<6?65536.0f:512.0f)) return false;
        }
        for(int axis=0;axis<3;++axis) {
            pos[axis]=values[axis];
            goal[axis]=pos[axis]+values[3+axis]*dt;
            low[axis]=values[6+axis];
            high[axis]=values[9+axis];
            if(low[axis]>=high[axis] || std::abs(goal[axis]-pos[axis])>256.0f) return false;
        }
        // The measured probes are fixed diagnostics. They never call movement simulation.
        const Vector rise(0,0,18),down(0,0,2);
        ray[0].Init(pos,goal,low,high);
        ray[1].Init(goal,goal-down,low,high);
        ray[2].Init(pos,pos+rise,low,high);
        ray[3].Init(pos+rise,goal+rise,low,high);
        ray[4].Init(goal+rise,goal-down,low,high);
        ray[5].Init(pos,pos-down,low,high);
        return true;
    }
    void bounds(Vector& mn,Vector& mx,int rays,float pad=2.0f) const {
        for(int i=0;i<3;++i) {
            mn[i]=std::min(pos[i],goal[i])+low[i]-pad;
            mx[i]=std::max(pos[i],goal[i])+high[i]+pad;
        }
        mn.z-=2.0f;
        if(rays>2)mx.z+=18.0f;
    }
};
enum Delta : unsigned {
    SOLIDS=1, FRACTION=2, ENTITY=4, POS=8, PLANE=16, CONTENT=32, SURFACE=64, PART=128
};
inline bool equal(const Vector& a,const Vector& b) {return a.x==b.x && a.y==b.y && a.z==b.z;}
inline unsigned compare(const CGameTrace& a,const CGameTrace& b) {
    unsigned diff=0;
    if(a.allsolid!=b.allsolid || a.startsolid!=b.startsolid || a.DidHit()!=b.DidHit())diff|=SOLIDS;
    if(a.fraction!=b.fraction || (a.startsolid && b.startsolid && a.fractionleftsolid!=b.fractionleftsolid))diff|=FRACTION;
    if(a.m_pEnt!=b.m_pEnt)diff|=ENTITY;
    if(!equal(a.startpos,b.startpos) || !equal(a.endpos,b.endpos))diff|=POS;
    if(a.contents!=b.contents || a.dispFlags!=b.dispFlags)diff|=CONTENT;
    if(a.DidHit() && b.DidHit()){
        if(!a.allsolid && !b.allsolid && (!equal(a.plane.normal,b.plane.normal) || a.plane.dist!=b.plane.dist ||
              a.plane.type!=b.plane.type || a.plane.signbits!=b.plane.signbits))diff|=PLANE;
        // Compare the returned name pointer by identity only. Never retain or print it.
        if(a.surface.flags!=b.surface.flags || a.surface.surfaceProps!=b.surface.surfaceProps ||
           a.surface.name!=b.surface.name)diff|=SURFACE;
        if(a.hitgroup!=b.hitgroup || a.hitbox!=b.hitbox || a.physicsbone!=b.physicsbone)diff|=PART;
    }
    return diff;
}
struct Diagnostics {
    int actors=0, rays=0, hits=0, startsolid=0, mismatches=0, first=0, sweep=0, first_bits=0;
    int leaves=0,entities=0,max_leaves=0,max_entities=0;
    int counts[8]={};
    int mode=0,start_a=0,start_b=0,start_both=0,clear_diff=0,start_diff=0,start_entity=0,start_fraction=0;
    double direct_us=0, list_us=0;
    float direct_frac=0,list_frac=0,max_delta=0;
};

template<class Trace>
bool measure(Trace& trace,Actor* batch,int n,int count,bool listsFirst,Diagnostics& d) {
    if(!batch || n<1 || n>limit || (count!=2 && count!=sweeps))return false;
    const auto direct=[&]{
        const double a=stamp();
        for(int i=0;i<n;++i){
            Actor& row=batch[i];
            for(int j=0;j<count;++j)
                trace.TraceRay(row.ray[j],MASK_PLAYERSOLID,&row.filter,&row.outcomes[j].normal);
        }
        d.direct_us=stamp()-a;
        return a>=0 && d.direct_us>0;
    };
    const auto lists=[&]{
        const double a=stamp();
        if(d.mode==1){
            for(int i=0;i<n;++i){auto& row=batch[i];for(int j=0;j<count;++j)trace.TraceRay(row.ray[j],MASK_PLAYERSOLID,&row.filter,&row.outcomes[j].cached);}
        }else
        {
            // Public SDK containers only. One allocation per batch, per-actor reset and refill.
            // Reserve the map and partition limits to avoid any cross-module vector growth.
            CTraceListData list(MAX_MAP_LEAFS,int(PARTITION_INVALID_HANDLE)+1);
            for(int i=0;i<n;++i) {
                Actor& row=batch[i];
                Vector lo,hi;
                row.bounds(lo,hi,count,d.mode==2?32.f:2.f);
                list.Reset();
                trace.SetupLeafAndEntityListBox(lo,hi,list);
                const int leaves=list.LeafCount(),entities=list.EntityCount();
                if(leaves<0 || leaves>list.LeafCountMax() || entities<0 || entities>list.EntityCountMax())return false;
                d.leaves+=leaves; d.entities+=entities;
                d.max_leaves=std::max(d.max_leaves,leaves);
                d.max_entities=std::max(d.max_entities,entities);
                for(int j=0;j<count;++j)
                    trace.TraceRayAgainstLeafAndEntityList(row.ray[j],list,MASK_PLAYERSOLID,&row.filter,&row.outcomes[j].cached);
            }
        }
        d.list_us=stamp()-a;
        return a>=0 && d.list_us>0;
    };
    if(listsFirst ? (!lists() || !direct()) : (!direct() || !lists()))return false;
    d.actors=n;
    d.rays=n*count;
    for(int i=0;i<n;++i) for(int j=0;j<count;++j) {
        const auto& p=batch[i].outcomes[j];
        d.hits+=int(p.normal.DidHit());
        d.startsolid+=int(p.normal.startsolid);
        auto flags=compare(p.normal,p.cached);
        if(flags) {
            if(!d.mismatches) {
                d.first=batch[i].id;
                d.sweep=j+1;
                d.first_bits=int(flags);
                d.direct_frac=p.normal.fraction;
                d.list_frac=p.cached.fraction;
            }
            ++d.mismatches;
            const bool sa=p.normal.startsolid,sb=p.cached.startsolid;
            if(sa || sb){
                ++d.start_diff;
                d.start_both+=int(sa && sb);
                d.start_a+=int(sa && !sb); d.start_b+=int(!sa && sb);
                d.start_entity+=int(bool(flags&ENTITY)); d.start_fraction+=int(bool(flags&FRACTION));
            }else ++d.clear_diff;
            for(int k=0;k<8;++k)d.counts[k]+=int((flags>>k)&1);
            d.max_delta=std::max(d.max_delta,std::abs(p.normal.fraction-p.cached.fraction));
        }
    }
    return true;
}
}
