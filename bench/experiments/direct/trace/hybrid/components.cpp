#include "tracebench.hpp"
#include <cassert>
#include <cstdio>
#include <limits>
#include <map>
using namespace pilot;
struct Token final : IHandleEntity {
    CBaseHandle h;
    void SetRefEHandle(const CBaseHandle& v) override{h=v;}
    const CBaseHandle& GetRefEHandle()const override{return h;}
};
enum Case { Clear,Hit,MissList,MissDirect,LeftSolid,MissPosition,ChangedRepeat };
struct Control {
    int direct=0,cached=0,setups=0,n=0,count=0,mode=0;
    bool first=false;
    int other=0;
    Vector lo,hi;
    Token player,candidate;
    Case pattern=Clear;
    Actor* batch=nullptr;
    void setup(const Vector& a,const Vector& b,CTraceListData& list) {
        assert(list.IsEmpty());
        assert(setups>0 || first==(direct==0));
        lo=a;hi=b;
        list.AddLeaf(64);
        list.EnumElement(&player);
        if(other==1)list.EnumElement(&candidate);
        if(other==2)list.AddLeaf(65);
        ++setups;
    }
    void SetupLeafAndEntityListBox(const Vector& a,const Vector& b,CTraceListData& list) {
        assert((mode&1)==0);setup(a,b,list);
    }
    void SetupLeafAndEntityListRay(const Ray_t& ray,CTraceListData& list) {
        assert(mode&1);
        Vector a,b;
        for(int k=0;k<3;++k){
            const float start=ray.m_Start[k],end=start+ray.m_Delta[k];
            a[k]=std::min(start,end)-ray.m_Extents[k];
            b[k]=std::max(start,end)+ray.m_Extents[k];
        }
        setup(a,b,list);
    }
    void fill(const Ray_t& ray,unsigned mask,ITraceFilter* filt,CGameTrace* out,bool fromlist) {
        assert(mask==MASK_PLAYERSOLID && !filt->ShouldHitEntity(&player,mask));
        assert(filt->ShouldHitEntity(&candidate,mask));
        const bool special=&ray==&batch[0].ray[0];
        out->fraction=1.0f;
        out->startpos=ray.m_Start;
        out->endpos=ray.m_Start+ray.m_Delta;
        if(!special)return;
        if(pattern==Hit || pattern==ChangedRepeat || (pattern==MissList && !fromlist) || (pattern==MissDirect && fromlist)) {
            out->fraction=(pattern==ChangedRepeat && out==&batch[0].outcomes[0].retry)?0.125f:0.25f;
            out->endpos=ray.m_Start+ray.m_Delta*out->fraction;
        }
        if(pattern==LeftSolid){
            out->startsolid=true;
            out->fractionleftsolid=fromlist?.25f:.75f;
            out->startpos=ray.m_Start+ray.m_Delta*out->fractionleftsolid;
        }
        if(pattern==MissPosition && fromlist)out->endpos.x+=0.02f;
    }
    void TraceRay(const Ray_t& ray,unsigned mask,ITraceFilter* f,CGameTrace* out) {
        fill(ray,mask,f,out,false);
        ++direct;
    }
    void TraceRayAgainstLeafAndEntityList(const Ray_t& ray,CTraceListData& list,unsigned mask,ITraceFilter* f,CGameTrace* out) {
        assert(list.LeafCount()==1+(other==2) && list.EntityCount()==1+(other==1));
        assert(setups==cached/count+1);
        for(int k=0;k<3;++k){
            const float a=ray.m_Start[k],b=a+ray.m_Delta[k];
            assert(lo[k]<=std::min(a,b)-ray.m_Extents[k]);
            assert(hi[k]>=std::max(a,b)+ray.m_Extents[k]);
        }
        fill(ray,mask,f,out,true); ++cached;
    }
};

int main(){
    int checks=0;
    for(int n:{64,96,128})for(int nr:{2,6})for(bool first:{true,false})for(int mode:{0,1,2,3,6})for(int other:{0,1,2})for(auto scenario:{Clear,Hit,MissList,MissDirect,LeftSolid,MissPosition,ChangedRepeat}){
        auto rows=std::make_unique<Actor[]>(n);
        Control control{};
        control.batch=rows.get();
        control.n=n;control.count=nr;control.first=first;control.mode=mode;
        control.pattern=scenario;control.other=other;
        for(int i=0;i<n;++i){
            float vals[]={float(-3*i),float(5*i),float(i),float(80-i),float(40*i-1000),float(100*i-6400),
                           -16.f,-16.f,0.f,16.f,16.f,(i%2)?36.f:72.f};
            rows[i].id=i+1;
            rows[i].filter.player=&control.player;
            assert(rows[i].configure(vals,.015f));
        }
        Diagnostics d{};d.mode=mode;
        assert(measure(control,rows.get(),n,nr,first,d));
        const bool guarded=((mode&2) && other==1) || ((mode&4) && other==2);
        assert(d.actors==n && d.rays==n*nr && control.cached==d.rays);
        assert(control.direct==d.rays+d.retries && control.setups==n);
        assert(d.retries==(guarded?d.rays:int(scenario==Hit || scenario==MissDirect || scenario==ChangedRepeat || scenario==LeftSolid)));
        assert(d.raw==int(scenario==MissDirect || scenario==MissList || scenario==MissPosition || scenario==LeftSolid));
        assert(d.direct_miss==int(scenario==MissDirect));
        assert(d.list_miss==int(scenario==MissList));
        assert(d.both_miss==int(scenario==MissPosition));
        assert(d.entry==int(scenario==MissDirect || scenario==MissList));
        assert(d.exit==int(scenario==LeftSolid));
        assert(d.identical_t==int(scenario==MissPosition));
        assert(d.mismatches==int((!guarded && (scenario==MissList || scenario==MissPosition)) || scenario==ChangedRepeat));
        assert(d.repeat_disagrees==int(scenario==ChangedRepeat));
        assert(d.miss_delta==(scenario==MissList?.75f:0.f));
        ++checks;
    }
    std::printf("PASS %d hybrid trials including missing candidates and changed repeat\n",checks);
}
