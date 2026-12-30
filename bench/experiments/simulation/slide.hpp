#pragma once
// Shadow path for an ordinary dry movement command. The caller owns the world
// and supplies synchronous hull sweeps. No engine objects are stored or mutated.
#include "movement.hpp"

namespace simmove {
struct Hit {
    Vec end{}, normal{};
    float fraction=1;
    int entity=-1;
    bool startSolid{}, allSolid{};
};
struct World {
    Vec mins{-16,-16,0}, maxs{16,16,72};
    float stepSize=18, bounce=0;
    int groundId=0;
    bool autoStep=true;
    bool shortGround=false;
    enum class Residual { subtract, multiply, wide } residual=Residual::subtract;
    bool matchWalk=false;
    bool confirmEnd=false;
};
struct Motion : Result {
    bool grounded{};
    int groundId=-1, calls{}, contacts{};
    bool blocked{}, startedSolid{}, stepped{}, nonworld{};
};
namespace detail {
inline Vec addScaled(Vec a,Vec b,float k) {
    return {a.x+b.x*k,a.y+b.y*k,a.z+b.z*k};
}
inline float dot(Vec a,Vec b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
inline Vec project(Vec v,Vec n,float scale) {
    Vec t=addScaled(v,n,-(dot(v,n)*scale));
    const float residual=dot(t,n);
    return residual<0.0f ? addScaled(t,n,-residual) : t;
}
inline Vec alongEdge(Vec v,Vec a,Vec b) {
    Vec edge{a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};
    const float l=length(edge);
    if (l==0.0f) return {};
    edge=addScaled({},edge,1.0f/l);
    return addScaled({},edge,dot(v,edge));
}
inline float advance2(Vec p,Vec q) {
    const float x=p.x-q.x,y=p.y-q.y;
    return x*x+y*y;
}
struct Path { Vec p,v; };

template<class Sweep>
inline Path slide(Path path,float dt,bool air,float bounce,Sweep& cast,Motion& out,const Hit* first=nullptr,
                  World::Residual residual=World::Residual::subtract,bool confirmEnd=false) {
    Vec planes[4]{};
    int count=0;
    Vec initial=path.v, incoming=path.v;
    bool advanced=false;
    for(int turn=0;turn<4 && out.supported;++turn) {
        if(length(path.v)==0.0f) break;
        const Hit hit=turn==0 && first ? *first : cast(path.p,addScaled(path.p,path.v,dt));
        if(!out.supported || hit.allSolid) return {path.p,{}};
        if(hit.fraction>0.0f) {
            if((turn || confirmEnd) && hit.fraction==1.0f) {
                const Hit free=cast(hit.end,hit.end);
                if(free.startSolid || free.fraction!=1.0f) return {path.p,{}};
            }
            path.p=hit.end;
            advanced=true;
            count=0;
            incoming=path.v;
        }
        if(hit.fraction==1.0f) break;
        out.blocked=true;
        ++out.contacts;
        if(residual==World::Residual::multiply)dt*=1.0f-hit.fraction;
        else if(residual==World::Residual::wide)dt=float(double(dt)*(1.0-hit.fraction));
        else dt-=dt*hit.fraction;
        planes[count++]=hit.normal;
        if(air && count==1) {
            const float scale=hit.normal.z>0.7f?1.0f:bounce;
            path.v=project(incoming,hit.normal,scale);
            incoming=path.v;
            continue;
        }
        bool solved=false;
        for(int k=0;k<count && !solved;++k) {
            path.v=project(incoming,planes[k],1.0f);
            solved=true;
            for(int j=0;j<count;++j) {
                if(k!=j && dot(path.v,planes[j])<0.0f) {
                    solved=false;
                    break;
                }
            }
        }
        if(!solved) {
            if(count!=2) return {path.p,{}};
            path.v=alongEdge(path.v,planes[0],planes[1]);
        }
        if(dot(path.v,initial)<=0.0f) return {path.p,{}};
    }
    if(!advanced) path.v={};
    return path;
}

template<class Sweep>
inline Path walk(Path path,float dt,float rise,Sweep& cast,Motion& out,World::Residual residual) {
    if(length(path.v)==0.0f) return path;
    const Vec up{0,0,1};
    const Hit front=cast(path.p,addScaled(path.p,path.v,dt));
    if(front.fraction==1.0f) {
        path.p=front.end;
    } else {
        const Path floor=slide(path,dt,false,1.0f,cast,out,&front,residual);
        Path step=path;
        const Hit overhead=cast(path.p,addScaled(path.p,up,rise));
        if(!overhead.startSolid && !overhead.allSolid) step.p=overhead.end;
        step=slide(step,dt,false,1.0f,cast,out,nullptr,residual);
        const Hit down=cast(step.p,addScaled(step.p,up,-rise));
        if(!down.startSolid && !down.allSolid) step.p=down.end;
        const Vec start=path.p;
        path=floor;
        if(down.normal.z>=0.7f && advance2(step.p,start)>=advance2(floor.p,start)) {
            path.p=step.p;
            path.v={step.v.x,step.v.y,floor.v.z};
        }
        if(path.p.z>start.z) {
            out.stepHeight+=path.p.z-start.z;
            out.stepped=true;
        }
    }
    return path;
}
} // namespace detail

template<class Trace>
inline Motion solve(const Input& in,const World& world,Trace&& trace) {
    Motion out{};
    Vec sweep{};
    static_cast<Result&>(out)=freeStep(in,&sweep);
    if(!out.supported || !detail::bounded(world.mins,512.0f) ||
       !detail::bounded(world.maxs,512.0f) ||
       !(world.mins.x<world.maxs.x && world.mins.y<world.maxs.y && world.mins.z<world.maxs.z) ||
       !detail::positive(world.stepSize,256.0f) || !detail::positive(world.bounce,100.0f)) return {};
    out.nonworld=in.grounded && world.groundId>0;
    const auto sweepBox=[&](Vec start,Vec end,Vec lo,Vec hi) {
        if(!out.supported) return Hit{start};
        const Hit hit=trace(start,end,lo,hi);
        ++out.calls;
        if(hit.entity < -1 || !detail::positive(hit.fraction,1.0f) ||
           !detail::bounded(hit.end,66000.0f) || !detail::bounded(hit.normal,2.0f) ||
           (hit.fraction<1.0f && !hit.allSolid && !hit.startSolid && hit.entity<0)) {
            out.supported=false;
            return Hit{start};
        }
        out.nonworld|=hit.entity>0;
        out.startedSolid|=hit.startSolid || hit.allSolid;
        return hit;
    };
    const auto cast=[&](Vec start,Vec end) {
        return sweepBox(start,end,world.mins,world.maxs);
    };
    constexpr Vec up{0,0,1};
    const bool air=!in.grounded || out.jumped;
    const float g=(in.gravityScale==0?1.0f:in.gravityScale)*in.gravity;
    const float half=g*in.dt*0.5f;
    detail::Path path{in.pos,sweep};
    if(air) {
        const bool rising=in.vel.z+half>0.0f && in.vel.z+half<=250.0f;
        const float surface=in.inferAirSurface && !in.grounded && rising ? .25f : in.surface;
        path=detail::slide(path,in.dt,true,1.0f+world.bounce*(1.0f-surface),cast,out,nullptr,world.residual,world.confirmEnd);
    } else if(detail::length(sweep)>0.0f) {
        const float rise=world.autoStep?world.stepSize+1.0f/32.0f:0.0f;
        path=detail::walk(path,in.dt,rise,cast,out,world.matchWalk?world.residual:World::Residual::subtract);
        const float lift=world.shortGround?world.stepSize:2.0f;
        const float drop=world.shortGround?2.0f*world.stepSize:world.stepSize;
        const auto high=cast(path.p,detail::addScaled(path.p,up,lift));
        const auto low=cast(high.end,detail::addScaled(path.p,up,-drop));
        if(low.fraction>0 && low.fraction<1 && !low.startSolid && low.normal.z>=0.7f &&
           std::abs(path.p.z-low.end.z)>1.0f/64.0f) path.p=low.end;
    }
    out.pos=path.p;
    out.vel={path.v.x-in.base.x,path.v.y-in.base.y,path.v.z};
    if(out.vel.z<=250.0f && out.supported) {
        const Vec from=world.shortGround?detail::addScaled(path.p,up,2):path.p;
        const Vec end=detail::addScaled(path.p,up,world.shortGround?-1.0f:-2.0f);
        auto halfHull=world.maxs;
        if(world.shortGround)halfHull.z=(world.maxs.z+world.mins.z)*0.5f;
        auto ground=sweepBox(from,end,world.mins,halfHull);
        const auto stands=[](const Hit& h) { return h.entity>=0 && h.normal.z>=0.7f; };
        // Probe each quadrant in order to keep contact on overhangs.
        constexpr int masks[4]={0,3,2,1};
        for(int test=0;test<(world.shortGround?2:1)&&!stands(ground);++test) for(int mask:masks) {
            if(stands(ground) || !out.supported) break;
            auto lo=world.mins,hi=test?halfHull:world.maxs;
            if(mask&1) { if(lo.x<0) lo.x=0; } else if(hi.x>0) hi.x=0;
            if(mask&2) { if(lo.y<0) lo.y=0; } else if(hi.y>0) hi.y=0;
            ground=sweepBox(from,end,lo,hi);
        }
        if(stands(ground)) {
            out.grounded=true;
            out.groundId=ground.entity;
            if(ground.entity>0) ++out.contacts;
        }
    }
    out.vel.z=out.grounded?0.0f:out.vel.z-half;
    out.supported=out.supported && detail::bounded(out.vel,in.maxVelocity) &&
                  detail::bounded(out.pos,65536.0f);
    return out;
}
} // namespace simmove
