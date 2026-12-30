#include "slide.hpp"
#include <cstdio>
#include <cassert>
using namespace simmove;

struct Flat {
    float wall=1000;
    float floor=0;
    Hit operator()(Vec a,Vec b,Vec,Vec) const {
        Hit h{b};
        if(a.z<floor-.001f) return Hit{a,{0,0,1},0,0,true,true};
        if(b.z<floor && b.z<a.z) {
            float t=(a.z-floor)/(a.z-b.z);
            h={detail::addScaled(a,detail::addScaled(b,a,-1),t),{0,0,1},t,0};
            h.end.z=floor;
        }
        if(b.x>wall && a.x<=wall && b.x>a.x) {
            float t=(wall-a.x)/(b.x-a.x);
            if(t<h.fraction) {
                h={detail::addScaled(a,detail::addScaled(b,a,-1),t),{-1,0,0},t,0};
                h.end.x=wall;
            }
        }
        return h;
    }
};
int main(){
    World w{};
    Input i{};
    i.grounded=true; i.dt=.015f; i.friction=4; i.stopSpeed=100;
    i.maxSpeed=320; i.clientMaxSpeed=200; i.accelerate=10; i.airAccelerate=10;
    i.gravity=600;
    auto idle=solve(i,w,Flat{});
    assert(idle.supported && idle.calls==1 && idle.grounded && idle.groundId==0);
    i.forward=100;
    auto flat=solve(i,w,Flat{});
    assert(flat.supported && flat.calls==4 && flat.grounded && flat.groundId==0);
    assert(flat.pos.x==predict(i).pos.x && flat.vel.x==predict(i).vel.x);
    auto stop=solve(i,w,Flat{.1f});
    assert(stop.supported && stop.pos.x==.1f && stop.vel.x==0 && stop.blocked);
    i.side=-100;
    auto slide=solve(i,w,Flat{.1f});
    assert(slide.supported && slide.pos.x==.1f && slide.vel.x==0 && slide.blocked);
    assert(slide.vel.y>0 && slide.pos.y>.2f && slide.contacts>=1);
    i.side=0;
    auto off=solve(i,w,Flat{1000,-1000});
    assert(off.supported && !off.grounded && off.vel.z==-4.5f && off.pos.z==0 && off.calls==8);
    i.grounded=false; i.pos.z=10;
    auto air=solve(i,w,Flat{});
    assert(air.supported && !air.grounded && air.calls==6 && air.vel.z==-9.0f);
    World checked=w;
    checked.confirmEnd=true;
    checked.residual=World::Residual::multiply;
    const auto blockedEnd=solve(i,checked,[](Vec a,Vec b,Vec,Vec) {
        if(a.x==b.x && a.y==b.y && a.z==b.z) return Hit{a,{},0,0,true,true};
        return Hit{b};
    });
    assert(blockedEnd.supported && blockedEnd.startedSolid && blockedEnd.pos.z==i.pos.z);
    assert(blockedEnd.pos.x==i.pos.x && blockedEnd.vel.x==0);
    const auto freeEnd=solve(i,checked,Flat{});
    assert(freeEnd.supported && freeEnd.calls==air.calls+1 && freeEnd.pos.x==air.pos.x);
    i.vel.z=-800;
    auto landed=solve(i,w,Flat{});
    assert(landed.supported && landed.grounded && landed.pos.z==0 && landed.vel.z==0 && landed.blocked);
    i.grounded=true; i.vel.z=0; i.jump=true; i.pos.z=0;
    auto launch=solve(i,w,Flat{});
    assert(launch.supported && launch.jumped && !launch.grounded && launch.vel.z==186.5f);
    auto missing=solve(i,w,[](Vec,Vec b,Vec,Vec){Hit h{b};h.entity=-2;return h;});
    assert(!missing.supported && missing.calls==1);
    i.unsupported=true;
    auto rejected=solve(i,w,Flat{});
    assert(!rejected.supported && rejected.calls==0);
    std::puts("PASS flat, wall, slide, ledge, landing, jump, missing trace and fallback");
}
