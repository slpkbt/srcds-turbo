#pragma once
#include "partition.hpp"
namespace recorded {
inline Box expanded(const StateData& body,float dt,float pad,int direction,bool angular){
    auto& b=body.state;
    Box box=b.box;
    float rs=0,ws=0;
    for(int k=0;k<3;++k){
        const float com=b.x[k]+body.offset[k];
        const float r=std::max(std::abs(b.box.lo[k]-com),std::abs(b.box.hi[k]-com));
        rs+=r*r;ws+=body.omega[k]*body.omega[k];
    }
    if(angular)pad+=std::sqrt(rs)*std::min(2.f,std::sqrt(ws)*.01745329252f*dt);
    for(int k=0;k<3;++k){
        const float fw=direction&1?(b.v[k]+b.a[k]*dt)*dt:0.f;
        const float previous=direction&2?-body.implicit[k]*dt:0.f;
        box.lo[k]+=std::min({0.f,fw,previous})-pad;
        box.hi[k]+=std::max({0.f,fw,previous})+pad;
    }
    return box;
}
}
