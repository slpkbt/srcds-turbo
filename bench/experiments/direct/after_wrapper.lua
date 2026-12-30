include("autorun/server/srcds_turbo.lua")
SSTNativeSphere = ents.FindInSphere
print("[Direct]",util.TableToJSON({loaded=SRCDSTurbo~=nil,removed=initial~=saved,
    wrapped=SSTNativeSphere~=saved,factory=api~=nil,stock=debug.getinfo(saved,"S").what=="C"}))
local function same(a,b)
    if #a~=#b then return false end
    for i=1,#a do if a[i]~=b[i] then return false end end
    return true
end
function SSTVerifyLifecycle()
    local old = SSTNativeSphere
    local calls = queryCalls
    if SRCDSTurbo then SRCDSTurbo.shutdown() end
    local p = Vector(100,100,100)
    local reset = ents.FindInSphere==saved and same(old(p,600),saved(p,600)) and calls==queryCalls
    SSTSpatial = nil
    include("autorun/server/srcds_turbo.lua")
    local fallback = ents.FindInSphere==saved and same(ents.FindInSphere(p,600),saved(p,600))
    if SRCDSTurbo then SRCDSTurbo.shutdown() end
    SSTSpatial = api
    if api then api.query = originalNative end
    include("autorun/server/srcds_turbo.lua")
    local reload = ents.FindInSphere~=saved and same(ents.FindInSphere(p,600),saved(p,600))
    print("[Direct]",util.TableToJSON({restored=reset,fallback=fallback,reloaded=reload,calls=calls}))
end
