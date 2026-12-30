#pragma once
// Transient, axis-aligned test shape for SweepCollideable. The engine constructs
// all internal rays. No changes to the player's shape, model, or collision state.
#include <engine/ICollideable.h>
namespace {
class ProbeBox final : public ICollideable {
    ICollideable& actor;
    Vector start, mins, maxs;
    QAngle angles{0,0,0};
    matrix3x4_t transform;
public:
    ProbeBox(ICollideable& parent,Vector p,Vector lo,Vector hi)
        :actor(parent),start(p),mins(lo),maxs(hi),
         transform(1,0,0,p.x,0,1,0,p.y,0,0,1,p.z){}
    IHandleEntity* GetEntityHandle() override {return actor.GetEntityHandle();}
    const Vector& OBBMinsPreScaled() const override {return mins;}
    const Vector& OBBMaxsPreScaled() const override {return maxs;}
    const Vector& OBBMins() const override {return mins;}
    const Vector& OBBMaxs() const override {return maxs;}
    void WorldSpaceTriggerBounds(Vector* low,Vector* high) const override {
        if(low)*low=start+mins;
        if(high)*high=start+maxs;
    }
    bool TestCollision(const Ray_t&,unsigned,trace_t&) override {return false;}
    bool TestHitboxes(const Ray_t&,unsigned,trace_t&) override {return false;}
    int GetCollisionModelIndex() override {return 0;}
    const model_t* GetCollisionModel() override {return nullptr;}
    const Vector& GetCollisionOrigin() const override {return start;}
    const QAngle& GetCollisionAngles() const override {return angles;}
    const matrix3x4_t& CollisionToWorldTransform() const override {return transform;}
    SolidType_t GetSolid() const override {return SOLID_BBOX;}
    int GetSolidFlags() const override {return 0;}
    IClientUnknown* GetIClientUnknown() override {return nullptr;}
    int GetCollisionGroup() const override {return actor.GetCollisionGroup();}
    void WorldSpaceSurroundingBounds(Vector* low,Vector* high) override {WorldSpaceTriggerBounds(low,high);}
    bool ShouldTouchTrigger(int) const override {return false;}
    const matrix3x4_t* GetRootParentToWorldTransform() const override {return nullptr;}
};
}
