#include "movement.hpp"
#include <cstdio>
#include <cstdlib>
#include <random>
#include <limits>
#include <chrono>

using namespace simmove;
namespace {
int checks=0;
void verify(bool ok, int line) {
    if (!ok) {std::fprintf(stderr,"check failed on line %d\n",line);std::abort();}
    ++checks;
}
#define VERIFY(expr) verify((expr), __LINE__)
Input plain() {
    Input i{};
    i.maxSpeed=320; i.clientMaxSpeed=200; i.dt=0.015f;
    i.friction=4; i.stopSpeed=100; i.accelerate=10;
    i.airAccelerate=10; i.gravity=600; i.grounded=true;
    return i;
}
bool near(float a,float b) { return std::fabs(a-b)<=1.0e-4f; }
bool near(Vec a, Vec b) { return near(a.x,b.x)&&near(a.y,b.y)&&near(a.z,b.z); }
void checkMotion(const Input& i, Vec expectedPos, Vec expectedVel, Vec expectedWish) {
    const auto o=predict(i);
    VERIFY(o.supported);
    VERIFY(near(o.pos,expectedPos));
    VERIFY(near(o.vel,expectedVel));
    VERIFY(near(o.wish,expectedWish));
}
} // namespace
int main() {
    Input i=plain();
    checkMotion(i,{}, {}, {});
    i.forward=100;
    checkMotion(i,{.225f,0,0},{15,0,0},{100,0,0});
    i.yaw=90;
    checkMotion(i,{0,.225f,0},{0,15,0},{0,100,0});
    i.yaw=0; i.pitch=60;
    checkMotion(i,{.225f,0,0},{15,0,0},{100,0,0});
    i.pitch=0; i.forward=0; i.side=100;
    checkMotion(i,{0,-.225f,0},{0,-15,0},{0,-100,0});
    i.forward=300; i.side=-400;
    checkMotion(i,{.27f,.36f,0},{18,24,0},{120,160,0});
    i=plain(); i.forward=300; i.up=400;
    checkMotion(i,{.27f,0,0},{18,0,0},{120,0,0});
    i=plain(); i.forward=640; i.clientMaxSpeed=0;
    checkMotion(i,{.72f,0,0},{48,0,0},{320,0,0});
    i=plain(); i.vel={50,0,0};
    checkMotion(i,{.66f,0,0},{44,0,0},{-5.28f,0,0});
    i.vel={200,0,0};
    checkMotion(i,{2.82f,0,0},{188,0,0},{-11.28f,0,0});
    i.vel={5,0,0};
    checkMotion(i,{},{},{});
    i.vel={.01f,0,0};
    checkMotion(i,{},{},{});
    i=plain(); i.vel={195,0,0}; i.forward=200;
    checkMotion(i,{3,0,0},{200,0,0},{189.002f,0,0});
    i=plain(); i.base={20,0,0};
    checkMotion(i,{.3f,0,0},{},{});
    i=plain(); i.forward=200; i.ducked=true;
    checkMotion(i,{.15f,0,0},{10,0,0},{200.0f/3,0,0});
    i.duckScale=.5f;
    checkMotion(i,{.225f,0,0},{15,0,0},{100,0,0});
    i=plain(); i.forward=200; i.surface=.5f;
    checkMotion(i,{.225f,0,0},{15,0,0},{200,0,0});
    i=plain(); i.grounded=false;
    checkMotion(i,{0,0,-.0675f},{0,0,-9},{});
    i.gravityScale=.5f;
    checkMotion(i,{0,0,-.03375f},{0,0,-4.5f},{});
    i.gravityScale=0; i.base.z=100;
    checkMotion(i,{0,0,-.045f},{0,0,-7.5f},{});
    i.base.z=0; i.airAccelerate=1000; i.forward=200;
    checkMotion(i,{.45f,0,-.0675f},{30,0,-9},{30,0,0});
    i.vel.x=50;
    checkMotion(i,{.75f,0,-.0675f},{50,0,-9},{});
    i.vel.x=0; i.airAccelerate=5; i.airCap=20;
    checkMotion(i,{.225f,0,-.0675f},{15,0,-9},{15,0,0});
    i=plain(); i.jump=true;
    checkMotion(i,{0,0,2.865f},{0,0,186.5f},{});
    VERIFY(predict(i).jumped && near(predict(i).jumpSpeed,195.5f));
    VERIFY(near(predict(i).stepHeight,.15f));
    i.ducked=true;
    checkMotion(i,{0,0,2.9325f},{0,0,191},{});
    i.oldJump=true;
    checkMotion(i,{},{},{});
    VERIFY(!predict(i).jumped);
    i=plain(); i.unsupported=true;
    VERIFY(!predict(i).supported);
    i=plain(); i.dt=0;
    VERIFY(!predict(i).supported);
    i=plain(); i.yaw=std::numeric_limits<float>::quiet_NaN();
    VERIFY(!predict(i).supported);
    i=plain(); i.forward=std::numeric_limits<float>::infinity();
    VERIFY(!predict(i).supported);
    i=plain(); i.vel.z=251;
    VERIFY(!predict(i).supported);
    i=plain(); i.pos.x=65536; i.forward=200;
    VERIFY(!predict(i).supported);
    i=plain(); i.maxSpeed=0;
    VERIFY(!predict(i).supported);
    i=plain(); i.maxVelocity=300; i.vel.x=-301;
    VERIFY(!predict(i).supported);
    const int fixedChecks=checks;
    std::mt19937 gen(7153);
    std::uniform_real_distribution<float> f(-1,1);
    for (int k=0;k<100000;++k) {
        i=plain();
        i.grounded=(k%2==0);
        i.ducked=(k%19==1);
        i.pitch=f(gen)*70;
        i.yaw=f(gen)*360;
        i.forward=f(gen)*450;
        i.side=f(gen)*450;
        i.vel={f(gen)*320,f(gen)*320,0};
        i.pos={f(gen)*4096,f(gen)*4096,f(gen)*64};
        const auto a=predict(i);
        VERIFY(a.supported);
        VERIFY(near(a.pos.x,i.pos.x+i.dt*a.vel.x) && near(a.pos.y,i.pos.y+i.dt*a.vel.y));
        VERIFY(near(a.vel.z,i.grounded ? 0.f:-9.f));
        i.forward=-i.forward; i.side=-i.side;
        i.vel.x=-i.vel.x; i.vel.y=-i.vel.y;
        i.pos.x=-i.pos.x; i.pos.y=-i.pos.y;
        const auto b=predict(i);
        VERIFY(b.supported);
        VERIFY(near(a.vel.x,-b.vel.x) && near(a.vel.y,-b.vel.y));
        VERIFY(near(a.pos.x,-b.pos.x) && near(a.pos.y,-b.pos.y));
        VERIFY(near(a.wish.x,-b.wish.x) && near(a.wish.y,-b.wish.y));
    }
    std::printf("PASS movement %d fixed controls, %d property checks\n",fixedChecks,checks-fixedChecks);
}
