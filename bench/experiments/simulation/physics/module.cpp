#include "islands.hpp"
#include "bridge.hpp"
#include <memory>
#include <ctime>

namespace {
using namespace island;
static_assert(maxObjects==limit);
double micros(){
    timespec t{};
    return clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t) ? -1 : double(t.tv_sec)*1e6+double(t.tv_nsec)*.001;
}
struct Ref {void* entity=nullptr; int serial=0;};
struct Stats {
    int active=0,fixtures=0,points=0,external=0,immovable=0,unclassified=0;
    int pairs=0,overlaps=0,swept=0,checks=0,strictMissing=0,sweptMissing=0,delta=0;
    int parts=0,largest=0,singles=0,linked=0,conservative=0,joint=0;
    double capture=0,contacts=0,brute=0,sap=0,analysis=0;
    island::Error predict[2][3]{};
};
struct Frame {
    Body bodies[limit]{};
    Box raw[limit],projected[limit];
    Bits touching;
    Graph reference,current,candidate,contacts;
    Comparison selected;
    Stats stats;
};
Comparison previous;
float lastTime=0;
bool collected=false;
bool readInteger(State L,int pos,int& out){
    api.rawgeti(L,1,pos);
    const double val=api.tonumber(L,-1);
    const bool ok=api.type(L,-1)==3 && val>=0 && val<=2147483647 && std::floor(val)==val;
    api.settop(L,-2);
    if(ok)out=int(val);
    return ok;
}
const char* resolve(State L,Ref* fixtures,int n){
    for(int i=0;i<n;++i){
        int id;
        if(!readInteger(L,i*2+1,id)||id==0||id>=MAX_EDICTS||
           !readInteger(L,i*2+2,fixtures[i].serial))return "fixture_key";
        auto* ed=engine->PEntityOfEntIndex(id);
        if(!ed || ed->IsFree() || !ed->GetUnknown())return "fixture_gone";
        fixtures[i].entity=ed->GetUnknown()->GetBaseEntity();
        if(!fixtures[i].entity)return "fixture_entity";
    }
    return nullptr;
}
const char* capture(const World& w,const Ref* fixtures,int n,Frame& frame) {
    frame.stats.active=w.count;
    for(int i=0;i<w.count;++i){
        IPhysicsObject* obj=w.active[i];
        auto& b=frame.bodies[i];
        Vector pos,vel,lo,hi;
        QAngle angle;
        obj->GetPosition(&pos,&angle);
        obj->GetVelocity(&vel,nullptr);
        const auto* shape=obj->GetCollide();
        if(shape)collision->CollideGetAABB(&lo,&hi,shape,pos,angle);
        else {
            const float r=obj->GetSphereRadius();
            if(!(r>0 && r<1e5f))return "unknown_shape";
            for(int k=0;k<3;++k){lo[k]=pos[k]-r;hi[k]=pos[k]+r;}
        }
        const bool gravity=obj->IsGravityEnabled();
        for(int k=0;k<3;++k) {
            b.x[k]=pos[k];b.v[k]=vel[k];b.a[k]=gravity?w.gravity[k]:0.f;
            b.box.lo[k]=lo[k];b.box.hi[k]=hi[k];
            if(!(std::abs(b.x[k])<1e6f && std::abs(b.v[k])<1e6f && std::abs(b.a[k])<1e6f))return "bad_state";
        }
        frame.raw[i]=b.box;
        frame.projected[i]=envelope(b,w.dt,2.f);
        if(!island::valid(b.box)||!island::valid(frame.projected[i]))return "bad_box";
        void* owner=obj->GetGameData();
        for(int j=0;j<n;++j)if(fixtures[j].entity==owner){
            b.fixture=j;b.serial=fixtures[j].serial;++frame.stats.fixtures;break;
        }
    }
    return nullptr;
}
struct ContactCursor {
    IPhysicsObject* body;
    IPhysicsFrictionSnapshot* snapshot;
    explicit ContactCursor(IPhysicsObject* b):body(b),snapshot(b->CreateFrictionSnapshot()){}
    ~ContactCursor(){if(snapshot)body->DestroyFrictionSnapshot(snapshot);}
    ContactCursor(const ContactCursor&)=delete;
};
const char* readContacts(const World& w,Frame& frame) {
    auto& s=frame.stats;
    for(int i=0;i<w.count;++i) {
        auto* body=w.active[i];
        ContactCursor cursor(body);
        auto* f=cursor.snapshot;
        if(!f)return "snapshot_unavailable";
        for(int points=0;f->IsValid(); ++points,f->NextFrictionData()){
            if(points>=4096)return "point_limit";
            auto* other=f->GetObject(1);
            if(f->GetObject(0)!=body||!other||other==body)return "invalid_partner";
            ++s.points;frame.touching.set(i);
            int j=0;while(j<w.count && w.active[j]!=other)++j;
            if(j<w.count){frame.contacts.add(i,j);frame.touching.set(j);}
            else {++s.external;if(other->IsStatic())++s.immovable;else ++s.unclassified;}
        }
    }
    return nullptr;
}
const char* analyze(State L,Frame& frame,int number,int count){
    Ref fixtures[maxFixtures];
    World world;
    const double t0=micros();
    if(t0<0)return "clock";
    if(auto e=world.read())return e;
    if(auto e=resolve(L,fixtures,count))return e;
    if(auto e=capture(world,fixtures,count,frame))return e;
    const float now=world.environment->GetSimulationTime();
    const auto n=world.count;
    const double t1=micros();
    if(auto e=readContacts(world,frame))return e;
    const double t2=micros();
    auto& s=frame.stats;
    const auto baseline=[&]{exhaustive(frame.raw,n,frame.reference);};
    const auto alternative=[&]{s.checks=sweep(frame.raw,n,frame.current);};
    if(number%2)baseline();else alternative();
    const double t3=micros();
    if(number%2)alternative();else baseline();
    const double t4=micros();
    s.capture=t1-t0;s.contacts=t2-t1;
    s.sap=number%2?t4-t3:t3-t2;
    s.brute=number%2?t3-t2:t4-t3;
    s.delta=frame.current.missing(frame.reference,n)+frame.reference.missing(frame.current,n);
    s.pairs=frame.contacts.count(n);
    s.overlaps=frame.current.count(n);
    s.strictMissing=frame.contacts.missing(frame.current,n);
    sweep(frame.projected,n,frame.candidate);
    s.swept=frame.candidate.count(n);
    s.sweptMissing=frame.contacts.missing(frame.candidate,n);
    Forest islands;
    islands.derive(frame.contacts,n);
    s.parts=islands.parts;s.largest=islands.largest;s.singles=islands.singles;
    for(int i=0;i<n;++i)frame.candidate.row[i]|=frame.contacts.row[i];
    islands.derive(frame.candidate,n);
    s.conservative=islands.parts;s.joint=islands.largest;
    frame.selected.begin(world.dt);
    for(int i=0;i<n;++i)if(frame.bodies[i].fixture>=0 && !frame.selected.push(frame.bodies[i],frame.touching[i]))
        return "duplicate_fixture";
    if(number>1 && collected && std::abs((now-lastTime)-world.dt)<.0002f){
        previous.compare(frame.selected,s.predict);s.linked=1;
    }
    previous=frame.selected;lastTime=now;collected=true;
    s.analysis=micros()-t4;
    if(s.capture<0||s.contacts<0||s.brute<0||s.sap<0||s.analysis<0)return "clock";
    return nullptr;
}
int inspect(State L) {
    if(!valid(L))return 0;
    if(api.type(L,1)!=5||api.type(L,2)!=3)return fail(L,"inputs");
    const auto len=api.objlen(L,1);
    const double sample=api.tonumber(L,2);
    if(len%2||len>maxFixtures*2||!(sample>=1&&sample<=4096&&std::floor(sample)==sample))return fail(L,"inputs");
    Stats s;
    const char* error=nullptr;
    {
        auto frame=std::unique_ptr<Frame>(new(std::nothrow)Frame);
        if(!frame)error="allocation";
        else {
            error=analyze(L,*frame,int(sample),int(len/2));
            if(!error)s=frame->stats;
        }
    }
    if(error){collected=false;return fail(L,error);}
    api.createtable(L,0,55);
#define VALUE(k) api.field(L,#k,s.k)
    VALUE(active);VALUE(fixtures);VALUE(points);VALUE(external);VALUE(immovable);VALUE(unclassified);
    VALUE(pairs);VALUE(overlaps);VALUE(swept);VALUE(checks);VALUE(strictMissing);VALUE(sweptMissing);VALUE(delta);
    VALUE(parts);VALUE(largest);VALUE(singles);VALUE(linked);VALUE(conservative);VALUE(joint);
    VALUE(capture);VALUE(contacts);VALUE(brute);VALUE(sap);VALUE(analysis);
#undef VALUE
    for(int group=0;group<2;++group){
        for(int mode=0;mode<3;++mode) {
            auto& e=s.predict[group][mode];
            char key[4]={char(group?'f':'a'),char('0'+mode),'n',0};
            api.field(L,key,e.compared);key[2]='e';api.field(L,key,e.exact);
            key[2]='t';api.field(L,key,e.within);key[2]='M';api.field(L,key,e.maxDistance);
            key[2]='s';api.field(L,key,e.sumSquared);
        }
    }
    return 1;
}
}
MODULE_API int gmod13_open(State L){collected=false;startup(L,inspect);return 0;}
