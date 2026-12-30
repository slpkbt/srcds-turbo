// Diagnostic only. Request exact public SDK names without calling into the
// returned interfaces. Presence alone does not establish ABI compatibility.
#include "lua_api.hpp"
#include "source_interface.hpp"
#include <initializer_list>

MODULE_API int gmod13_open(State L) {
    Lua lua{};
    if (!L || !lua.resolve()) return 0;
    lua.createtable(L,0,14);
    const auto query = [&](const char* name, std::initializer_list<const char*> versions) {
        auto f = direct::factory(name);
        lua.field(L,name,f != nullptr);
        for (auto version : versions)
            lua.field(L,version,direct::acquire<void>(f,version) != nullptr);
    };
    query(direct::engineName,{"VEngineServer021","EngineTraceServer003","ISERVERPLUGINHELPERS001"});
    query(direct::gameName,{"PlayerInfoManager002","ServerGameEnts001","VSERVERTOOLS002",
                             "VSERVERTOOLS003","GameMovement001","ServerGameDLL009"});
    query(direct::physicsName,{"VPhysics031","VPhysicsCollision007"});
    lua.setfield(L,-10002,"SSTInterfaces");
    return 0;
}
MODULE_API int gmod13_close(State) { return 0; }
