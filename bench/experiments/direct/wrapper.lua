-- This code runs inside queries.start. Only entity identity is memoized.
-- Geometry, solid flags and the ordered entity list are read on every call.
local api = SSTSpatial
if api and type(api.query) == "function" and stock(ents.FindInSphere) and stock(Entity) then
    local entity, query = Entity, api.query
    local originalInvalidate = InvalidateInternalEntityCache
    local function resolve(fn, center, radius)
        local refs = spatialRefs
        if not refs then refs = {} spatialRefs = refs end
        local hits, indices = query(center.x, center.y, center.z, radius, refs)
        if not hits or spatialRefs ~= refs then return fn(center, radius) end
        if indices then
            for i = 1, #hits do
                local id = hits[i]
                local e = entity(id)
                if id ~= 0 and not IsValid(e) then return fn(center, radius) end
                refs[id], hits[i] = e, e
            end
        end
        return hits
    end
    counters.sphere = wrap(ents, "FindInSphere", function(fn, h)
        return function(center, radius, ...)
            if not h.enabled or _HOLYLIB or entity ~= Entity or
                InvalidateInternalEntityCache ~= originalInvalidate or
                not isvector(center) or type(radius) ~= "number" or select("#", ...) ~= 0 then
                return fn(center, radius, ...)
            end
            return resolve(fn, center, radius)
        end
    end)
end
