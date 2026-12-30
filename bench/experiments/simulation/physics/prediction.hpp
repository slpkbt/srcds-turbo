#pragma once
#include "snapshots.hpp"

namespace physics_step {
using namespace recorded;
enum class Variant { original, driven, centre, damped, air, normalized, point };
struct VelocityTarget { bool available=false; V3 value{}; };
inline V3 crossed(const V3& x,const V3& y) {
    return {x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0]};
}
inline float size(const V3& x){return std::sqrt(x[0]*x[0]+x[1]*x[1]+x[2]*x[2]);}
inline V3 rotate(const V3& x,V3 omega,float dt,bool normalized) {
    const float speed=size(omega);
    if(speed<1e-8f)return x;
    for(float& v:omega)v/=speed;
    const float theta=speed*.01745329252f*dt;
    const float angle=normalized?2.f*std::atan(.5f*theta):theta;
    const V3 v=crossed(omega,x);
    const V3 a=crossed(omega,v);
    V3 out;
    for(int k=0;k<3;++k)out[k]=x[k]+v[k]*std::sin(angle)+a[k]*(1.f-std::cos(angle));
    return out;
}
// Isolated geometric probe. No engine code or state. Commands and properties
// are explicit inputs, including requested velocity targets from the caller.
inline V3 predict(const StateData& b,float dt,float density,const VelocityTarget& input,Variant method) {
    V3 v=(method==Variant::point)?b.atOrigin:b.state.v;
    if(method!=Variant::original && input.available)v=input.value;
    for(int k=0;k<3;++k)v[k]+=b.state.a[k]*dt;
    V3 omega=b.worldOmega;
    if(method==Variant::damped || method==Variant::air || method==Variant::normalized){
        const float linear=std::exp(-dt*b.damping);
        const float angular=std::exp(-dt*b.spinDamping);
        for(int k=0;k<3;++k){v[k]*=linear;omega[k]*=angular;}
    }
    if((method==Variant::air || method==Variant::normalized) && b.hasDrag) {
        const float loss=std::clamp(.5f*.0254f*size(v)*dt*density*b.drag,0.f,1.f);
        for(auto& a:v)a-=loss*a;
    }
    V3 x=b.state.x;
    for(int k=0;k<3;++k)x[k]+=v[k]*dt;
    if(method==Variant::centre || method==Variant::damped || method==Variant::air || method==Variant::normalized){
        const V3 moved=rotate(b.offset,omega,dt,method==Variant::normalized);
        for(int k=0;k<3;++k)x[k]+=b.offset[k]-moved[k];
    }
    return x;
}
}
