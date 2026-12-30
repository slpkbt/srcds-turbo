#pragma once
// Shadow calculation only. No world queries, touches, or authoritative writes.
// Assumes ordinary unrestricted motion, a flat clear path, and stable stance.
// Build with contraction disabled and without fast-math.
#include <cmath>


namespace simmove {
struct Vec { float x{}, y{}, z{}; };
struct Input {
    Vec pos{}, vel{}, base{};
    float forward{}, side{}, up{}, pitch{}, yaw{}, roll{};
    float maxSpeed{}, clientMaxSpeed{}, dt{}, friction{}, stopSpeed{};
    float accelerate{}, airAccelerate{}, gravity{};
    float surface=1.0f, gravityScale=1.0f, jumpPower=200.0f;
    bool grounded{}, ducked{}, jump{}, oldJump{}, unsupported{};
    float airCap=30.0f, duckScale=1.0f/3.0f, maxVelocity=3500.0f;
    // The public entity friction may omit the last airborne surface state.
    // Optional estimate for an uninterrupted dry arc. Never an eligibility test.
    bool inferAirSurface=false;
};
struct Result {
    Vec pos{}, vel{}, wish{};
    bool supported{}, jumped{};
    float jumpSpeed{}, stepHeight{};
};
namespace detail {
inline bool bounded(float x, float top) { return std::abs(x)<=top; }
inline bool bounded(Vec v,float t) {
    return bounded(v.x,t) && bounded(v.y,t) && bounded(v.z,t);
}
inline bool positive(float x, float t) { return x>=0.0f && x<=t; }
inline bool valid(const Input& i) {
    return !i.unsupported && i.dt>0.0f && i.dt<=0.1f &&
        i.maxSpeed>0.0f && i.maxSpeed<=65536.0f &&
        positive(i.clientMaxSpeed,65536.0f) &&
        bounded(i.pos,65536.0f) && bounded(i.base,65536.0f) &&
        i.maxVelocity>0.0f && i.maxVelocity<=65536.0f &&
        bounded(i.vel,i.maxVelocity) &&
        bounded(i.forward,65536.0f) && bounded(i.side,65536.0f) &&
        bounded(i.up,65536.0f) && bounded(i.pitch,90.0f) &&
        bounded(i.yaw,3600.0f) && bounded(i.roll,360.0f) &&
        positive(i.friction,10000.0f) && positive(i.surface,1.0f) &&
        positive(i.stopSpeed,65536.0f) && positive(i.accelerate,65536.0f) &&
        positive(i.airAccelerate,65536.0f) && positive(i.gravity,65536.0f) &&
        positive(i.gravityScale,100.0f) && positive(i.jumpPower,65536.0f) &&
        positive(i.airCap,65536.0f) && positive(i.duckScale,1.0f) &&
        !(i.grounded && i.vel.z>250.0f);
}
inline float length(Vec v) { return std::sqrt(v.x*v.x + v.y*v.y + v.z*v.z); }
inline float unit2(Vec& v) {
    const float speed=length(v);
    if (speed==0.0f) return 0.0f;
    const float inv=1.0f/speed;
    v.x*=inv;
    v.y*=inv;
    return speed;
}
struct Axes { Vec f, r; };
inline Axes basis(const Input& in, bool air) {
    constexpr float rad=3.14159265358979323846f/180.0f;
    const float sy=float(std::sin(double(rad*in.yaw)));
    const float cy=float(std::cos(double(rad*in.yaw)));
    Vec f{cy,sy}, r{sy,-cy};
    if (in.pitch!=0.0f || in.roll!=0.0f) {
        const float cp=float(std::cos(double(rad*in.pitch))), sp=float(std::sin(double(rad*in.pitch)));
        const float cr=float(std::cos(double(rad*in.roll))), sr=float(std::sin(double(rad*in.roll)));
        f.x*=cp; f.y*=cp;
        r.x=cr*sy-sr*sp*cy;
        r.y=-cr*cy-sr*sp*sy;
        if (sp!=0.0f || air) unit2(f);
        if (sr*cp!=0.0f || air) unit2(r);
    } else if (air) {
        unit2(f);
        unit2(r);
    }
    return {f,r};
}
inline void drag(const Input& in, Result& out) {
    const float speed=length(out.vel);
    if (speed<0.1f) return;
    const float control=speed<in.stopSpeed?in.stopSpeed:speed;
    const float loss=control*(in.friction*in.surface)*in.dt;
    float remaining=speed-loss;
    if (remaining<0) remaining=0;
    if (remaining!=speed) {
        remaining/=speed;
        out.vel.x*=remaining;
        out.vel.y*=remaining;
    }
    // Match the SDK output even in its no-speed-change branch.
    out.wish.x-=(1.0f-remaining)*out.vel.x;
    out.wish.y-=(1.0f-remaining)*out.vel.y;
}
} // namespace detail

inline Result freeStep(const Input& in, Vec* sweep) {
    if (!detail::valid(in)) return {};
    Result out{in.pos,in.vel};
    const float maxSpeed=in.clientMaxSpeed!=0 && in.clientMaxSpeed<in.maxSpeed
        ? in.clientMaxSpeed : in.maxSpeed;
    float f=in.forward, s=in.side;
    const float commandSq=f*f+s*s+in.up*in.up;
    if (commandSq>maxSpeed*maxSpeed) {
        const float k=maxSpeed/std::sqrt(commandSq);
        f*=k; s*=k;
    }
    if (in.ducked && in.grounded) {
        f*=in.duckScale;
        s*=in.duckScale;
    }
    out.jumped=in.grounded && in.jump && !in.oldJump;
    const bool air=!in.grounded || out.jumped;
    const float gravity=(in.gravityScale==0.0f?1.0f:in.gravityScale)*in.gravity;
    const float half=gravity*in.dt*0.5f;
    if (air) {
        out.vel.z=static_cast<float>(out.vel.z - double(gravity)*0.5*in.dt);
        out.vel.z+=in.base.z*in.dt;
        if (out.jumped) {
            const float before=out.vel.z;
            out.vel.z=(in.ducked?0.0f:before)+in.jumpPower;
            out.vel.z-=half;
            out.jumpSpeed=out.vel.z-before;
            out.stepHeight=0.15f;
        }
    } else {
        out.vel.z=0.0f;
        detail::drag(in,out);
    }
    const auto a=detail::basis(in,air);
    Vec dir{a.f.x*f+a.r.x*s,a.f.y*f+a.r.y*s};
    float speed=detail::unit2(dir);
    if (speed>maxSpeed) speed=maxSpeed;
    const float limit=air && speed>in.airCap ? in.airCap : speed;
    const float gap=limit-(out.vel.x*dir.x + out.vel.y*dir.y);
    if (gap>0.0f) {
        const bool rising=in.vel.z+half>0.0f && in.vel.z+half<=250.0f;
        const float friction=(in.inferAirSurface && !in.grounded && rising) ? .25f : in.surface;
        const float push=(air ? in.airAccelerate : in.accelerate)*in.dt*speed*friction;
        const float amount=push<gap ? push : gap;
        const float ax=amount*dir.x, ay=amount*dir.y;
        out.vel.x+=ax;
        out.vel.y+=ay;
        if (air) out.wish={ax,ay,0.0f};
    }
    out.vel.x+=in.base.x;
    out.vel.y+=in.base.y;
    if (!air && detail::length(out.vel)<1.0f) {
        out.vel={};
    } else {
        if (!air) {
            out.wish.x+=dir.x*speed;
            out.wish.y+=dir.y*speed;
        }
        out.pos.x+=in.dt*out.vel.x;
        out.pos.y+=in.dt*out.vel.y;
        out.pos.z+=in.dt*out.vel.z;
    }
    if (sweep) *sweep=out.vel;
    out.vel.x-=in.base.x;
    out.vel.y-=in.base.y;
    if (air) out.vel.z-=half;
    out.supported=detail::bounded(out.vel,in.maxVelocity) && detail::bounded(out.pos,65536.0f);
    return out;
}
inline Result predict(const Input& in) { return freeStep(in,nullptr); }
} // namespace simmove
