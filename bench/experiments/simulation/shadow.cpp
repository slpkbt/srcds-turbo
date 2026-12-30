// Compare an alternate solver without suppressing movement, dispatch or effects.
#include <cmath>
#include <algorithm>
#include <thread>
#include <time.h>
#include "lua_api.hpp"
#include "source_interface.hpp"
#include <eiface.h>
#include <gametrace.h>
#include <engine/IEngineTrace.h>
#include "slide.hpp"
#include "box.hpp"
#include <GarrysMod/Lua/Interface.h>

namespace {
using namespace simmove;
State owner{};
Lua api{};
std::thread::id mainThread;
IVEngineServer* engine{};
IServerGameEnts* ents{};
IEngineTrace* trace{};

struct Filter final : CTraceFilter {
    IHandleEntity* self{};
    bool ShouldHitEntity(IHandleEntity* e,int) override {return self!=e;}
};
struct Prediction {
    bool pending=false;
    double expected[22]{};
    int contacts{};
    bool other{},stepped{},solid{},diagnose{};
};
Prediction slots[129]{};
struct Last {
    Vec pos{};
    bool valid{},stuck{};
} last[129]{};
struct Counts {
    int inputs{},invalid{},compared{},matched{},tolerant{},sweeps{},lost{},contact{},dynamic{},step{},solid{};
    int noEffects{},badClear{},wrong[7]{};
    int normals{},changed{},rechecked{},reclassified{},solidRetry{},retrySweeps{};
    int comparisons{},nativeMiss{},gluaMiss{},different{},worldNative{},worldRef{},failed{};
    double maxPos{},maxVel{},cpu{};
} stats;
double micros(){
    timespec t{};
    if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t))return -1;
    return t.tv_sec*1e6+t.tv_nsec*.001;
}
Vector v(Vec p){return Vector(p.x,p.y,p.z);}
Vec from(const Vector& p){return {p.x,p.y,p.z};}
bool valid(State L){return L==owner && mainThread==std::this_thread::get_id();}
int idOf(State L){
    if(!valid(L)||api.type(L,1)!=3)return 0;
    const double x=api.tonumber(L,1);
    return x>=1 && x<=128 && std::floor(x)==x ? int(x) : 0;
}
// Optional GLua reference provider for the identical sweep. No long-lived references.
Hit gameHull(State L,Vec a,Vec b,Vec low,Vec high) {
    Hit result{};
    result.entity=-2;
    auto* vm=L->luabase;
    vm->SetState(L);
    vm->Push(46);
    for(const auto v:{a,b,low,high}){
        api.pushnumber(L,v.x); api.pushnumber(L,v.y); api.pushnumber(L,v.z);
    }
    if(vm->PCall(12,10,0)!=0) {
        api.settop(L,-2);
        return result;
    }
    double values[10]{};
    for(int k=0;k<10;++k) {
        if(api.type(L,k-10)!=3) {
            api.settop(L,-11);
            return result;
        }
        values[k]=api.tonumber(L,k-10);
    }
    api.settop(L,-11);
    result.end={float(values[0]),float(values[1]),float(values[2])};
    result.normal={float(values[3]),float(values[4]),float(values[5])};
    result.fraction=float(values[6]);
    if(values[7]>=-1 && values[7]<MAX_EDICTS) result.entity=int(values[7]);
    result.startSolid=values[8]!=0; result.allSolid=values[9]!=0;
    return result;
}
// Observe the preceding authoritative result during warm-up. Clear this
// history when a player slot changes owner or a new shadow run starts.
int seed(State L) {
    const int id=idOf(L);
    if(!id)return 0;
    auto& prior=last[id];
    prior={};
    for(int i=2;i<=4;++i){
        if(api.type(L,i)!=3 || !std::isfinite(api.tonumber(L,i)) || std::abs(api.tonumber(L,i))>65536)return 0;
    }
    prior={{float(api.tonumber(L,2)),float(api.tonumber(L,3)),float(api.tonumber(L,4))},true};
    return 0;
}
int begin(State L){
    const int id=idOf(L);
    if(!id)return 0;
    ++stats.inputs;
    auto& slot=slots[id];
    if(slot.pending)++stats.lost;
    slot={};
    auto reject=[](){++stats.invalid;return 0;};
    if(!engine||!trace||!ents)return reject();
    auto* e=engine->PEntityOfEntIndex(id);
    if(!e||e->IsFree()||!e->GetNetworkable())return reject();
    auto* c=e->GetCollideable();
    Filter filter;
    if(!c || !(filter.self=c->GetEntityHandle()))return reject();
    float x[45]{};
    for(int k=2;k<=44;++k){
        if(api.type(L,k)!=3)return reject();
        x[k]=float(api.tonumber(L,k));
        if(!std::isfinite(x[k]))return reject();
    }
    Input in{};
    in.pos={x[2],x[3],x[4]};in.vel={x[5],x[6],x[7]};in.base={x[8],x[9],x[10]};
    in.forward=x[11];in.side=x[12];in.up=x[13];in.pitch=x[14];in.yaw=x[15];in.roll=x[16];
    in.maxSpeed=x[17];in.clientMaxSpeed=x[18];in.dt=x[19];in.friction=x[20];in.stopSpeed=x[21];
    in.accelerate=x[22];in.airAccelerate=x[23];in.gravity=x[24];in.surface=x[25];in.gravityScale=x[26];
    in.jumpPower=x[27];in.grounded=x[28]!=0;in.ducked=x[29]!=0;in.jump=x[30]!=0;in.oldJump=x[31]!=0;
    in.unsupported=x[32]!=0;in.inferAirSurface=x[44]!=0;
    World world{};
    world.shortGround=x[44]>=2;
    if(x[35]<-1 || x[35]>=MAX_EDICTS)return reject();
    world.groundId=int(x[35]);world.mins={x[36],x[37],x[38]};world.maxs={x[39],x[40],x[41]};
    world.stepSize=x[42];world.bounce=x[43];
    const unsigned int maskHull=api.type(L,45)==3 && api.tonumber(L,45)>0 && api.tonumber(L,45)<2147483648.0 ? unsigned(api.tonumber(L,45)) : MASK_PLAYERSOLID;
    const bool reference=x[44]>=4 && api.type(L,46)==6 && api.checkstack(L,32);
    auto hull=[&](Vec start,Vec end,Vec low,Vec high) {
        if(reference && x[44]==5)return gameHull(L,start,end,low,high);
        Ray_t ray{};
        ray.m_Start.w=ray.m_Delta.w=ray.m_StartOffset.w=ray.m_Extents.w=0;
        ray.Init(v(start),v(end),v(low),v(high));
        trace_t tr;
        if(x[44]>=7) {
            ProbeBox box(*c,v(start),v(low),v(high));
            trace->SweepCollideable(&box,v(start),v(end),box.GetCollisionAngles(),maskHull,&filter,&tr);
        } else if(reference && x[44]==6) {
            // Only full matching upright hulls can be tested with this API.
            if(v(low)!=c->OBBMins() || v(high)!=c->OBBMaxs() ||
               c->GetCollisionAngles()!=QAngle(0,0,0))return gameHull(L,start,end,low,high);
            trace->SweepCollideable(c,v(start),v(end),c->GetCollisionAngles(),maskHull,&filter,&tr);
        } else trace->TraceRay(ray,maskHull,&filter,&tr);
        Hit h;
        h.fraction=tr.fraction;h.startSolid=tr.startsolid;h.allSolid=tr.allsolid;
        h.end=from(tr.endpos);
        if(tr.DidHit()) {
            if(!h.allSolid)h.normal=from(tr.plane.normal);
            auto* ed=tr.m_pEnt ? ents->BaseEntityToEdict(tr.m_pEnt) : nullptr;
            h.entity=ed && !ed->IsFree()?engine->IndexOfEdict(ed):-2;
        }
        if(reference && x[44]<8){
            const auto b=gameHull(L,start,end,low,high);
            ++stats.comparisons;
            stats.failed+=b.entity==-2;
            stats.worldNative+=h.entity==0;
            stats.worldRef+=b.entity==0;
            stats.nativeMiss+=h.entity==-1 && b.entity>=0;
            stats.gluaMiss+=b.entity==-1 && h.entity>=0;
            stats.different+=h.fraction!=b.fraction || h.entity!=b.entity || h.startSolid!=b.startSolid ||
                h.allSolid!=b.allSolid || h.end.x!=b.end.x || h.end.y!=b.end.y || h.end.z!=b.end.z;
            stats.normals+=h.entity>=0 && !h.allSolid && (h.normal.x!=b.normal.x ||
                h.normal.y!=b.normal.y || h.normal.z!=b.normal.z);
            return b;
        }
        return h;
    };
    const double t=micros();
    const auto originalSurface=in.surface;
    if(x[44]>=10) {
        const auto& old=last[id];
        const bool changed=old.valid && v(old.pos)!=v(in.pos);
        stats.changed+=changed;
        if((changed || (x[44]==11 && in.vel.z!=0)) && !in.unsupported && in.vel.z<=250) {
            auto high=world.maxs;
            high.z=(high.z+world.mins.z)*.5f;
            const Vec a{in.pos.x,in.pos.y,in.pos.z+2},b{in.pos.x,in.pos.y,in.pos.z-1};
            Hit floor=hull(a,b,world.mins,high);
            ++stats.rechecked;
            auto stands=[](const Hit& hit){return hit.entity>=0 && hit.normal.z>=.7f;};
            if(x[44]>=19 && !stands(floor)) {
                // A moving object can cover the middle of a walkable edge.
                for(auto top:{world.maxs,high}) for(int mask:{0,3,2,1}) {
                    if(stands(floor))break;
                    auto lo=world.mins,hi=top;
                    if(mask&1)lo.x=std::max(lo.x,0.f);else hi.x=std::min(hi.x,0.f);
                    if(mask&2)lo.y=std::max(lo.y,0.f);else hi.y=std::min(hi.y,0.f);
                    const auto part=hull(a,b,lo,hi);
                    ++stats.rechecked;
                    if(stands(part))floor=part;
                }
            }
            const bool grounded=stands(floor);
            stats.reclassified+=grounded!=in.grounded;
            in.grounded=grounded;
            world.groundId=grounded?floor.entity:-1;
            if(grounded)in.vel.z=0;
            else if(x[44]>=17) {
                // Reclassification sees the current velocity before half gravity.
                in.inferAirSurface=false;
                if(in.vel.z>0 && !floor.startSolid && !floor.allSolid)in.surface=.25f;
            }
        }
        if(x[44]<12 && in.grounded && in.jump && !in.oldJump)in.vel.z=0;
        if(!in.grounded && in.vel.z>250)in.surface=.25f;
        // Re-evaluate whether a rising body still uses air friction after
        // external displacement through a partially obstructed hull.
        if(x[44]==23 && !in.grounded && in.vel.z>0)in.surface=.25f;
        if((x[44]==20 || x[44]==21) && old.valid && old.stuck && !in.grounded){
            in.inferAirSurface=false;
            in.surface=originalSurface;
        }
    }
    world.confirmEnd=x[44]>=21;
    world.matchWalk=x[44]>=16;
    if(x[44]==13 || x[44]>=15)world.residual=World::Residual::multiply;
    if(x[44]==14)world.residual=World::Residual::wide;
    auto out=solve(in,world,hull);
    // The previous contact alone cannot tell us if the new path is clear.
    const bool blockedAgain=x[44]>=22 && last[id].valid && last[id].stuck && !out.contacts;
    if((x[44]==18 || blockedAgain) && out.startedSolid && !in.grounded &&
       (in.inferAirSurface || in.surface!=originalSurface)) {
        ++stats.solidRetry;
        stats.retrySweeps+=out.calls;
        in.inferAirSurface=false;
        in.surface=originalSurface;
        out=solve(in,world,hull);
    }
    stats.cpu+=micros()-t;
    stats.sweeps+=out.calls;
    if(!out.supported)return reject();
    const float cap=in.clientMaxSpeed>0?std::min(in.maxSpeed,in.clientMaxSpeed):in.maxSpeed;
    Vec a{in.forward,in.side,in.up};
    const float q=a.x*a.x+a.y*a.y+a.z*a.z;
    if(q>cap*cap){
        const float k=cap/std::sqrt(q);
        a.x*=k;a.y*=k;a.z*=k;
    }
    if(in.ducked&&in.grounded){a.x*=in.duckScale;a.y*=in.duckScale;a.z*=in.duckScale;}
    const double mask=api.tonumber(L,33);
    slot={true,{out.pos.x,out.pos.y,out.pos.z,out.vel.x,out.vel.y,out.vel.z,
        out.wish.x,out.wish.y,out.wish.z,0,0,out.jumpSpeed,out.stepHeight,
        out.grounded?1.:0.,double(out.groundId),mask,mask,a.x,a.y,a.z,cap,in.clientMaxSpeed},
        out.contacts,out.nonworld,out.stepped,out.startedSolid,x[44]>=9};
    return 0;
}
int finish(State L){
    const int id=idOf(L);
    if(!id||!slots[id].pending)return 0;
    auto& slot=slots[id];
    slot.pending=false;
    bool wrong[7]{},exact=true,near=true;
    for(int k=0;k<22;++k) {
        if(api.type(L,k+2)!=3){++stats.invalid;return 0;}
        double delta=std::abs(api.tonumber(L,k+2)-slot.expected[k]);
        if(k<3)stats.maxPos=std::max(delta,stats.maxPos);
        else if(k<6)stats.maxVel=std::max(delta,stats.maxVel);
        if(delta==0)continue;
        wrong[k<3?0:k<6?1:k<9?2:k<12?3:k==12?4:k<15?5:6]=true;
        exact=false;
        if(!(delta<=.001))near=false;
    }
    for(int k=0;k<7;++k)stats.wrong[k]+=wrong[k];
    last[id]={{float(api.tonumber(L,2)),float(api.tonumber(L,3)),float(api.tonumber(L,4))},true,
              slot.solid && slot.contacts==0};
    stats.contact+=slot.contacts>0;stats.dynamic+=slot.other;stats.step+=slot.stepped;stats.solid+=slot.solid;
    if(!slot.contacts&&!slot.other&&!slot.stepped&&!slot.solid){++stats.noEffects;stats.badClear+=!exact;}
    stats.matched+=exact;stats.tolerant+=near;++stats.compared;
    api.pushboolean(L,exact);
    if(!exact && slot.diagnose) {
        api.createtable(L,22,3);
        for(int i=0;i<22;++i){
            api.pushnumber(L,slot.expected[i]);
            api.rawseti(L,-2,i+1);
        }
        api.field(L,"contacts",slot.contacts);
        api.field(L,"solid",int(slot.solid));
        api.field(L,"dynamic",int(slot.other));
        return 2;
    }
    return 1;
}
int flush(State L){
    if(!valid(L))return 0;
    for(auto& slot:slots){stats.lost+=slot.pending;slot.pending=false;}
    api.createtable(L,0,23);
#define METRIC(k) api.field(L,#k,stats.k)
    METRIC(inputs);METRIC(invalid);METRIC(compared);METRIC(matched);METRIC(tolerant);METRIC(sweeps);
    METRIC(lost);METRIC(contact);METRIC(dynamic);METRIC(step);METRIC(solid);METRIC(noEffects);
    METRIC(comparisons);METRIC(nativeMiss);METRIC(gluaMiss);METRIC(different);
    METRIC(solidRetry);METRIC(retrySweeps);METRIC(changed);METRIC(rechecked);METRIC(reclassified);METRIC(normals);METRIC(worldNative);METRIC(worldRef);METRIC(failed);
    METRIC(badClear);METRIC(maxPos);METRIC(maxVel);METRIC(cpu);
#undef METRIC
    const char* names[]={"position","velocity","wish","jump","stepHeight","ground","commands"};
    for(int k=0;k<7;++k)api.field(L,names[k],stats.wrong[k]);
    stats={};
    for(auto& item:last)item={};
    return 1;
}
}
MODULE_API int gmod13_open(State L){
    if(owner||!L||!api.resolve())return 0;
    mainThread=std::this_thread::get_id();owner=L;
    auto f=direct::factory(direct::engineName);
    engine=direct::acquire<IVEngineServer>(f,INTERFACEVERSION_VENGINESERVER);
    trace=direct::acquire<IEngineTrace>(f,INTERFACEVERSION_ENGINETRACE_SERVER);
    ents=direct::acquire<IServerGameEnts>(direct::factory(direct::gameName),INTERFACEVERSION_SERVERGAMEENTS);
    api.pushcclosure(L,seed,0);api.setfield(L,-10002,"SSTPrime");
    api.pushcclosure(L,begin,0);api.setfield(L,-10002,"SSTPredict");
    api.pushcclosure(L,finish,0);api.setfield(L,-10002,"SSTCompare");
    api.pushcclosure(L,flush,0);api.setfield(L,-10002,"SSTTotals");
    return 0;
}
MODULE_API int gmod13_close(State L){
    if(owner==L){owner=nullptr;engine=nullptr;trace=nullptr;ents=nullptr;}
    return 0;
}
