// Derived diagnostic. No advance of the simulation or persistent engine references.
#define gmod13_open registerBase
#include "module.cpp"
#undef gmod13_open
#include "snapshots.hpp"
#include <cstdio>
#include <unistd.h>

#ifndef SST_DIAG_DIR
#error "Set SST_DIAG_DIR to an existing writable isolated lab folder"
#endif

namespace {
using namespace recorded;
Recording tape;
struct HoldingCheck {int fixtures=0,held=0,profile=0,both=0;};
HoldingCheck seen;
const char* take(State L,int count,int step){
    World w;
    Ref fixtures[maxFixtures]{};
    if(auto e=w.read())return e;
    if(auto e=resolve(L,fixtures,count))return e;
    if(w.count>capacity)return "capacity";
    Frame frame;
    if(auto e=capture(w,fixtures,count,frame))return e;
    if(auto e=readContacts(w,frame))return e;
    Slice& s=tape.history[tape.frames];
    s.step=step;s.n=w.count;s.fixtureCount=frame.stats.fixtures;s.dt=w.dt;
    s.time=w.environment->GetSimulationTime();s.density=w.environment->GetAirDensity();
    s.points=frame.stats.points;
    Bits found;
    for(int i=0;i<w.count;++i){
        auto& d=s.data[i];
        d.state=frame.bodies[i];d.points=int(frame.touching[i]);
        const int id=d.state.fixture;
        if(id>=0){
            if(found[id])return "duplicate_slot";
            found.set(id);
        }
        for(int j=i+1;j<w.count;++j)if(frame.contacts.has(i,j))
            s.neighbors[i].set(j);
        auto* b=w.active[i];
        d.constraints=b->IsAttachedToConstraint(false);
        d.hasDrag=b->IsDragEnabled();
        d.mass=b->GetMass();
        b->GetDamping(&d.damping,&d.spinDamping);
        if(id>=0) {
            // FVPHYSICS_PLAYER_HELD in game/shared/physics_shared.h at this SDK revision.
            const bool held=(b->GetGameFlags() & 0x0004)!=0;
            const bool profile=d.mass==1 && d.spinDamping==10 && !d.hasDrag;
            ++seen.fixtures;seen.held+=held;seen.profile+=profile;seen.both+=held&&profile;
        }
        Vector pos,vel,imp,point,shift,spin;
        AngularImpulse omega;
        QAngle angles;
        b->GetPosition(&pos,&angles);
        b->GetVelocity(&vel,&omega);
        b->GetImplicitVelocity(&imp,nullptr);
        b->GetVelocityAtPoint(pos,&point);
        const auto local=b->GetMassCenterLocalSpace();
        b->LocalToWorldVector(&shift,local);
        b->LocalToWorldVector(&spin,omega);
        if(d.hasDrag&&id>=0){
            const float speed=std::sqrt(vel.x*vel.x+vel.y*vel.y+vel.z*vel.z);
            if(speed>.001f){
                Vector dir(vel.x/speed,vel.y/speed,vel.z/speed);
                d.drag=b->CalculateLinearDrag(dir);
            }
        }
        for(int k=0;k<3;++k) {
            d.rot[k]=angles[k];d.implicit[k]=imp[k];d.local[k]=local[k];
            d.offset[k]=shift[k];d.omega[k]=omega[k];d.atOrigin[k]=point[k];d.worldOmega[k]=spin[k];
        }
    }
    ++tape.frames;
    return nullptr;
}
int recordData(State L){
    if(!valid(L))return 0;
    if(api.type(L,1)!=5||api.type(L,2)!=3)return fail(L,"input");
    const auto len=api.objlen(L,1);
    const double step=api.tonumber(L,2);
    if(len%2 || len>maxFixtures*2 || !(step>=1 && step<=1e8) || tape.frames>=samples)
        return fail(L,"input");
    if(auto err=take(L,int(len/2),int(step)))return fail(L,err);
    const auto& s=tape.history[tape.frames-1];
    char name[60]{},path[512]{};
    if(tape.frames==samples) {
        std::snprintf(name,sizeof name,"sample-%d.bin",int(getpid()));
        if(std::snprintf(path,sizeof path,"%s/%s",SST_DIAG_DIR,name)>=int(sizeof path))return fail(L,"target");
        auto* f=std::fopen(path,"wbx");
        if(!f)return fail(L,"open");
        bool ok=std::fwrite(&tape,sizeof tape,1,f)==1;
        if(std::fclose(f)!=0 || !ok)return fail(L,"save");
    }
    api.createtable(L,0,6);
    api.field(L,"n",tape.frames);api.field(L,"active",s.n);
    api.field(L,"fixtures",s.fixtureCount);api.field(L,"points",s.points);
    if(name[0]){
        api.pushstring(L,name);api.setfield(L,-2,"file");
        api.field(L,"tested",seen.fixtures);api.field(L,"held",seen.held);
        api.field(L,"profile",seen.profile);api.field(L,"both",seen.both);
    }
    return 1;
}
}
MODULE_API int gmod13_open(State L){startup(L,recordData);return 0;}
