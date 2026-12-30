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
    CGameTrace normal,cached,retry;
    bool fallback=false;
    static void clear(CGameTrace& tr) {
        tr.startpos.Init();tr.endpos.Init();tr.plane.normal.Init();
        tr.plane.dist=0;tr.plane.type=0;tr.plane.signbits=0;
        tr.fraction=1;tr.fractionleftsolid=0;tr.allsolid=false;tr.startsolid=false;
        tr.contents=0;tr.dispFlags=0;
        tr.surface.name=nullptr;tr.surface.flags=0;tr.surface.surfaceProps=0;
        tr.m_pEnt=nullptr;tr.hitgroup=0;tr.physicsbone=0;tr.hitbox=0;
    }
    Pair(){clear(normal);clear(cached);clear(retry);}
};

struct Actor {
    Vector low,high,pos,goal;
    Exclude filter;
    int id=0;
    int others=0, leaves=0;
    bool sees_self=false;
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
    int mode=0, retries=0, raw=0, direct_miss=0, list_miss=0, both_miss=0, both_hit=0;
    int starts=0, ends=0, entry=0, exit=0, identical_t=0, start_both=0, start_one=0;
    int raw_fraction=0, raw_left=0, raw_ent=0, raw_masks=0, raw_surf=0;
    int misses_with_other=0, misses_without_self=0, misses_many_leaves=0;
    int known_empty=0,with_other=0,missing_self=0,many_leaves=0;
    int miss_mask=0, raw_by_sweep[6]={}, misses_by_sweep[6]={};
    float max_start=0,max_end=0,miss_delta=0,max_raw_delta=0,max_left_delta=0;
    int list_hits=0,repeat_disagrees=0,first_raw=0,first_raw_bits=0,first_raw_index=0;
    float raw_direct=0,raw_cached=0,left_direct=0,left_cached=0;
    double direct_us=0, list_us=0;
    float direct_frac=0,list_frac=0,max_delta=0;
};

inline bool projection(const Vector& a,const Vector& b,const Ray_t& ray,float delta,float& peak) {
    bool fits=true;
    for(int i=0;i<3;++i) {
        const float d=a[i]-b[i];
        peak=std::max(peak,std::abs(d));
        const float tolerance=0.00001f+0.0000005f*(1.0f+std::abs(a[i])+std::abs(b[i]));
        if(std::abs(d-ray.m_Delta[i]*delta)>tolerance)fits=false;
    }
    return fits;
}

inline void diagnose(const Actor& actor,int j,Diagnostics& d) {
    const auto& a=actor.outcomes[j].normal;
    const auto& b=actor.outcomes[j].cached;
    const bool ha=a.DidHit(),hb=b.DidHit();
    d.list_hits+=int(hb);
    unsigned raw=compare(a,b);
    if(!raw)return;
    if(!d.raw) {
        d.first_raw=actor.id;d.first_raw_index=j+1;d.first_raw_bits=int(raw);
        d.raw_direct=a.fraction;d.raw_cached=b.fraction;
        if(a.startsolid)d.left_direct=a.fractionleftsolid;
        if(b.startsolid)d.left_cached=b.fractionleftsolid;
    }
    ++d.raw;++d.raw_by_sweep[j];
    const bool both_started=a.startsolid && b.startsolid;
    d.start_both+=int(both_started);
    d.start_one+=int(a.startsolid!=b.startsolid);
    d.raw_ent+=int(bool(raw&ENTITY));
    d.raw_masks+=int(bool(raw&CONTENT));
    d.raw_surf+=int(bool(raw&SURFACE));
    const float delta=a.fraction-b.fraction;
    const float out=both_started?a.fractionleftsolid-b.fractionleftsolid:0.0f;
    d.raw_fraction+=int(delta!=0);
    d.raw_left+=int(out!=0);
    d.max_raw_delta=std::max(d.max_raw_delta,std::abs(delta));
    d.max_left_delta=std::max(d.max_left_delta,std::abs(out));
    if(!equal(a.startpos,b.startpos)) {
        ++d.starts;
        const bool fits=projection(a.startpos,b.startpos,actor.ray[j],out,d.max_start);
        if(both_started && out!=0 && fits)++d.exit;
    }
    if(!equal(a.endpos,b.endpos)) {
        ++d.ends;
        const bool fits=projection(a.endpos,b.endpos,actor.ray[j],delta,d.max_end);
        if(delta!=0 && fits)++d.entry;
    }
    if((raw&POS) && delta==0 && out==0)++d.identical_t;
    if(!hb) {
        d.miss_delta=std::max(d.miss_delta,std::abs(delta));
        if(ha) {
            ++d.list_miss;
            ++d.misses_by_sweep[j];
            d.misses_with_other+=int(actor.others>0);
            d.misses_without_self+=int(!actor.sees_self);
            d.misses_many_leaves+=int(actor.leaves>1);
            d.miss_mask|=int(raw);
        }else ++d.both_miss;
    }else if(!ha) ++d.direct_miss;
    else ++d.both_hit;
}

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
        {
            // Public SDK containers only. One allocation per batch, per-actor reset and refill.
            // Reserve the map and partition limits to avoid any cross-module vector growth.
            CTraceListData list(MAX_MAP_LEAFS,int(PARTITION_INVALID_HANDLE)+1);
            for(int i=0;i<n;++i) {
                Actor& row=batch[i];
                Vector lo,hi;
                list.Reset();
                if(d.mode&1){
                    // A full swept envelope including step-up, step-down and two units of padding.
                    const Vector lower=row.low-Vector(2,2,4);
                    const Vector upper=row.high+Vector(2,2,count==6?20:2);
                    Ray_t hull;
                    hull.Init(row.pos,row.goal,lower,upper);
                    trace.SetupLeafAndEntityListRay(hull,list);
                }else{
                    row.bounds(lo,hi,count);
                    trace.SetupLeafAndEntityListBox(lo,hi,list);
                }
                const int leaves=list.LeafCount(),entities=list.EntityCount();
                if(leaves<0 || leaves>list.LeafCountMax() || entities<0 || entities>list.EntityCountMax())return false;
                d.leaves+=leaves; d.entities+=entities;
                d.max_leaves=std::max(d.max_leaves,leaves);
                d.max_entities=std::max(d.max_entities,entities);
                row.leaves=leaves;
                for(int k=0;k<entities;++k){
                    if(list.m_aEntityList[k]==row.filter.player)row.sees_self=true;
                    else ++row.others;
                }
                const bool uncertain=leaves==0 || ((d.mode&2) && row.others>0)
                    || ((d.mode&4) && (!row.sees_self || leaves>1));
                for(int j=0;j<count;++j){
                    Pair& p=row.outcomes[j];
                    trace.TraceRayAgainstLeafAndEntityList(row.ray[j],list,MASK_PLAYERSOLID,&row.filter,&p.cached);
                    // Decide solely from the candidate, before any reference comparison.
                    p.fallback=uncertain || p.cached.DidHit() || p.cached.fraction!=1.0f || p.cached.m_pEnt!=nullptr;
                    if(p.fallback) {
                        ++d.retries;
                        trace.TraceRay(row.ray[j],MASK_PLAYERSOLID,&row.filter,&p.retry);
                    }
                }
            }
        }
        d.list_us=stamp()-a;
        return a>=0 && d.list_us>0;
    };
    if(listsFirst ? (!lists() || !direct()) : (!direct() || !lists()))return false;
    d.actors=n;
    d.rays=n*count;
    for(int i=0;i<n;++i) {
        d.with_other+=int(batch[i].others>0);
        d.missing_self+=int(!batch[i].sees_self);
        d.many_leaves+=int(batch[i].leaves>1);
        d.known_empty+=int(batch[i].leaves==0);
    }
    for(int i=0;i<n;++i) for(int j=0;j<count;++j) {
        const auto& p=batch[i].outcomes[j];
        d.hits+=int(p.normal.DidHit());
        d.startsolid+=int(p.normal.startsolid);
        diagnose(batch[i],j,d);
        const auto& chosen=p.fallback?p.retry:p.cached;
        auto flags=compare(p.normal,chosen);
        if(flags) {
            if(!d.mismatches) {
                d.first=batch[i].id;
                d.sweep=j+1;
                d.first_bits=int(flags);
                d.direct_frac=p.normal.fraction;
                d.list_frac=chosen.fraction;
            }
            ++d.mismatches;
            d.repeat_disagrees+=int(p.fallback);
            for(int k=0;k<8;++k)d.counts[k]+=int((flags>>k)&1);
            d.max_delta=std::max(d.max_delta,std::abs(p.normal.fraction-chosen.fraction));
        }
    }
    return true;
}
}
