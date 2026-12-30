#include <cstring>
#include "source_interface.hpp"
#include "geometry.hpp"
#include "tier1/interface.h"
#include <cassert>
#include <cstdio>

struct Sample final : ICollideable {
    Vector lo{-4,-1,-2}, hi{4,1,2}, origin{100,200,-80};
    QAngle angles{0,90,0};
    matrix3x4_t matrix{0,-1,0,100, 1,0,0,200, 0,0,1,-80};
    SolidType_t kind{SOLID_VPHYSICS};
    int flags=0;
    mutable int transforms=0;
    IHandleEntity* GetEntityHandle() override {return nullptr;}
    const Vector& OBBMinsPreScaled() const override {assert(false);return lo;}
    const Vector& OBBMaxsPreScaled() const override {assert(false);return hi;}
    const Vector& OBBMins() const override {return lo;}
    const Vector& OBBMaxs() const override {return hi;}
    void WorldSpaceTriggerBounds(Vector*,Vector*) const override {}
    bool TestCollision(const Ray_t&,unsigned,trace_t&) override {return false;}
    bool TestHitboxes(const Ray_t&,unsigned,trace_t&) override {return false;}
    int GetCollisionModelIndex() override {return -1;}
    const model_t* GetCollisionModel() override {return nullptr;}
    const Vector& GetCollisionOrigin() const override {return origin;}
    const QAngle& GetCollisionAngles() const override {return angles;}
    const matrix3x4_t& CollisionToWorldTransform() const override {++transforms;return matrix;}
    SolidType_t GetSolid() const override {return kind;}
    int GetSolidFlags() const override {return flags;}
    IClientUnknown* GetIClientUnknown() override {return nullptr;}
    int GetCollisionGroup() const override {return 0;}
    void WorldSpaceSurroundingBounds(Vector*,Vector*) override {}
    bool ShouldTouchTrigger(int) const override {return false;}
    const matrix3x4_t* GetRootParentToWorldTransform() const override{return nullptr;}
};
static void* reject(const char* name,int* status) {
    assert(std::strcmp(name,"VEngineServer021")==0);
    *status=IFACE_FAILED;
    return nullptr;
}
int main(){
    assert(!direct::acquire<IVEngineServer>(nullptr,INTERFACEVERSION_VENGINESERVER));
    assert(!direct::acquire<IVEngineServer>(&reject,INTERFACEVERSION_VENGINESERVER));
    int tests=0;
    for(auto solid : {SOLID_NONE,SOLID_VPHYSICS,SOLID_BBOX,SOLID_OBB,SOLID_BSP}){
        for(int force=0;force<=1;++force){
            for(int turn=0;turn<=1;++turn){
                Sample c;
                c.kind=solid;
                c.flags=force?FSOLID_FORCE_WORLD_ALIGNED:0;
                if(!turn)c.angles.y=0;
                lab::Shape shape{};
                lab::capture(c,shape);
                const bool rotated=solid!=SOLID_BBOX && solid!=SOLID_NONE && !force && turn;
                assert(c.transforms==int(rotated) && shape.turned==rotated);
                const float xEdge[]={105,200,-80},yEdge[]={100,205,-80},middle[]={100,200,-80};
                assert(lab::hits(shape,xEdge,1.01f)==!rotated);
                assert(lab::hits(shape,yEdge,1.01f)==rotated);
                assert(!lab::hits(shape,xEdge,1.0f));
                assert(!lab::hits(shape,yEdge,1.0f));
                assert(!lab::hits(shape,middle,0));
                c.lo.x=10;c.origin.x=-100;
                assert(lab::hits(shape,middle,0.01f));
                tests+=6;
            }
        }
    }
    std::printf("PASS %i geometry checks, interface %s, MAX_EDICTS %d\n",tests,INTERFACEVERSION_VENGINESERVER,MAX_EDICTS);
}
