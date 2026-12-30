// Diagnostic only. Use the published GMod user type and SDK fields. No mutation.
#include <cmath>
#include <thread>
#include <eiface.h>
#include <shareddefs.h>
class CBasePlayer;
#include <igamemovement.h>
#include <GarrysMod/Lua/Interface.h>
namespace {
std::thread::id thread;
using namespace GarrysMod::Lua;
LUA_FUNCTION_STATIC(probe) {
    if(std::this_thread::get_id()!=thread || !LUA->IsType(1,Type::MoveData)) return 0;
    const auto* m=LUA->GetUserType<CMoveData>(1,Type::MoveData);
    if(!m)return 0;
    const auto& pos=m->GetAbsOrigin();
    const auto& v=m->m_vecVelocity;
    const auto& a=m->m_vecViewAngles;
    const auto& b=m->m_vecAbsViewAngles;
    const auto& w=m->m_outWishVel;
    const auto& j=m->m_outJumpVel;
    const double values[]={pos.x,pos.y,pos.z,v.x,v.y,v.z,a.x,a.y,a.z,b.x,b.y,b.z,
        m->m_flForwardMove,m->m_flSideMove,m->m_flUpMove,m->m_flMaxSpeed,m->m_flClientMaxSpeed,
        double(m->m_nButtons),double(m->m_nOldButtons),m->m_flConstraintRadius,
        m->m_outStepHeight,w.x,w.y,w.z,j.x,j.y,j.z};
    LUA->CreateTable();
    for(int i=0;i<27;++i) {
        LUA->PushNumber(i+1);
        if(std::isfinite(values[i])&&std::abs(values[i])<=1e9)LUA->PushNumber(values[i]);
        else LUA->PushBool(false);
        LUA->SetTable(-3);
    }
    return 1;
}
}
GMOD_MODULE_OPEN(){
    thread=std::this_thread::get_id();
    LUA->PushSpecial(GarrysMod::Lua::SPECIAL_GLOB);
    LUA->PushCFunction(probe);
    LUA->SetField(-2,"SSTMoveProbe");
    LUA->Pop();
    return 0;
}
GMOD_MODULE_CLOSE(){return 0;}
