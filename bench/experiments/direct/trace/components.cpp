#include "tracebench.hpp"
#include <cassert>
#include <cstdio>
#include <limits>
using namespace pilot;

// Local test double for the generic comparison loop. No engine object is constructed.
struct Control {
    int normal=0,cached=0,setups=0;
    int count=0;
    int mutation=0;
    bool cachedFirst=false;
    Vector lo,hi;
    CTraceListData* active=nullptr;
    void SetupLeafAndEntityListBox(const Vector& mn,const Vector& mx,CTraceListData& list) {
        assert(list.IsEmpty());
        assert(setups>0 || cachedFirst==(normal==0));
        lo=mn;hi=mx;
        active=&list;
        list.AddLeaf(73);
        list.EnumElement(nullptr);
        ++setups;
    }
    static void fill(const Ray_t& ray,unsigned mask,ITraceFilter* f,CGameTrace* out) {
        assert(mask==MASK_PLAYERSOLID);
        assert(f->GetTraceType()==TRACE_EVERYTHING);
        out->startpos=ray.m_Start;
        out->endpos=ray.m_Start+ray.m_Delta;
        out->fraction=0.5f;
        out->surface.flags=8;
        out->surface.name="mock";
        out->plane.normal.Init(0,0,1);
    }
    void TraceRay(const Ray_t& ray,unsigned mask,ITraceFilter* f,CGameTrace* out) {
        fill(ray,mask,f,out);++normal;
    }
    void TraceRayAgainstLeafAndEntityList(const Ray_t& ray,CTraceListData& list,unsigned mask,ITraceFilter* f,CGameTrace* out) {
        assert(&list==active);
        assert(list.LeafCount()==1 && list.EntityCount()==1);
        assert(setups==cached/count+1);
        for(int k=0;k<3;++k) {
            float start=ray.m_Start[k],end=start+ray.m_Delta[k],extent=ray.m_Extents[k];
            assert(lo[k]<=std::min(start,end)-extent && hi[k]>=std::max(start,end)+extent);
        }
        fill(ray,mask,f,out);
        if(cached==3){
            if(mutation&SOLIDS)out->startsolid=true;
            if(mutation&FRACTION)out->fraction=.3f;
            if(mutation&ENTITY)out->m_pEnt=reinterpret_cast<CBaseEntity*>(this);
            if(mutation&POS)out->endpos.z=712;
            if(mutation&PLANE)out->plane.dist=19;
            if(mutation&CONTENT)out->contents=9;
            if(mutation&SURFACE)out->surface.surfaceProps=1;
            if(mutation&PART)out->hitbox=55;
        }
        ++cached;
    }
};

int main() {
    int passes=0;
    for(int n:{64,96,128})for(int count:{2,6})for(bool first:{true,false})for(int mode:{0,1,2,4,8,16,32,64,128,255}){
        auto batch=std::make_unique<Actor[]>(n);
        Control control{};
        control.count=count;
        control.cachedFirst=first;
        control.mutation=mode;
        for(int i=0;i<n;++i) {
            float vals[]={float(-3*i),float(5*i),float(i),float(80-i),float(40*i-1000),float(100*i-6400),
                           -16.f,-16.f,0.f,16.f,16.f,(i%2)?36.f:72.f};
            batch[i].id=i+1;
            assert(batch[i].configure(vals,0.015f));
        }
        Diagnostics d{};
        assert(measure(control,batch.get(),n,count,first,d));
        assert(d.actors==n && d.leaves==n && d.entities==n);
        assert(control.normal==n*count && control.cached==control.normal && control.setups==n);
        assert(d.rays==n*count && d.hits==n*count);
        assert(d.mismatches==int(mode!=0));
        if(mode){
            assert(d.first_bits==mode && d.first==3/count+1 && d.sweep==3%count+1);
            for (int b=0;b<8;++b)assert(d.counts[b]==((mode>>b)&1));
        }
        ++passes;
    }
    float vals[]={1,2,3,0,0,0,-16,-16,0,16,16,72};
    Actor a;
    vals[1]=std::numeric_limits<float>::infinity();
    assert(!a.configure(vals,.015f));
    vals[1]=1; vals[11]=0;
    assert(!a.configure(vals,.015f));
    vals[11]=72;vals[4]=20000;
    assert(!a.configure(vals,.015f));
    std::printf("PASS %d trace comparisons across 64/96/128 players, geometry, 8 mismatch groups, invalid data\n",passes);
}
