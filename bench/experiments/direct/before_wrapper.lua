-- Diagnostics only. The normal addon was loaded at startup.
local initial = ents.FindInSphere
local active = SRCDSTurbo
if active then active.shutdown() end
local saved = ents.FindInSphere
local queryCalls = 0
local api = SSTSpatial
local originalNative = api and api.query
if originalNative then
    api.query = function(...)
        queryCalls = queryCalls + 1
        return originalNative(...)
    end
end
