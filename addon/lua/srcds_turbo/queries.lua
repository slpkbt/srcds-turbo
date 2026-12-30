-- Immutable strings can be reused. Entity lists must always leave as a fresh
-- mutable array. A new simulation tick or a world edit ends the cache epoch.
local M = {}
local saved, handles, counters = {}, {}, {}
local function reset()
    counters = {hits=0, misses=0, bypasses=0, classes=false, players=false, compression=false}
end
reset()

function M.stop()
    for i = #handles, 1, -1 do
        local h = handles[i]
        h.enabled = false
        if h.api[h.name] == h.wrapper then h.api[h.name] = h.original end
    end
    handles, saved = {}, {}
    reset()
end

local function copy(list)
    local t = {}
    for i = 1, #list do t[i] = list[i] end
    return t
end

-- Once a source has produced 24 consecutive misses, wait for evidence
-- of reuse before allocating more arrays. A burst resumes admission on
-- its second lookup. Never keep a table belonging to a caller as a probe.
local function admit(cold, repeated)
    if cold < 24 or repeated then return true end
    counters.bypasses = counters.bypasses + 1
    return false
end

local function wrap(api, name, build)
    local old = api[name]
    if type(old) ~= "function" then return false end
    local h = {api=api, name=name, original=old, enabled=true}
    h.wrapper = build(old, h)
    handles[#handles+1] = h
    api[name] = h.wrapper
    return true
end

local function stock(f)
    return type(f) == "function" and debug and debug.getinfo and debug.getinfo(f, "S").what == "C"
end

function M.start(config)
    M.stop()
    local epoch, tick, count = 0, -1, 0
    local byClass, players = {}, nil
    local playerCold, classCold, playerEpoch = 0, 0, -1
    local recent = {}
    local function invalidate()
        epoch = epoch + 1
        players = nil
        if count > 0 then byClass, count = {}, 0 end
    end
    local function update()
        local n = engine.TickCount()
        if n ~= tick then invalidate() tick = n end
    end
    -- Facepunch invalidates its own iterator caches from the engine before
    -- creation hooks and after removal hooks. Preserve the original callback.
    if config.queries and not _HOLYLIB and type(InvalidateInternalEntityCache)=="function" then
        wrap(_G, "InvalidateInternalEntityCache", function(fn,h)
            return function(...)
                if h.enabled then invalidate() end
                return fn(...)
            end
        end)
        if stock(ents.FindByClass) then
            counters.classes = wrap(ents, "FindByClass", function(fn,h)
                return function(name,...)
                    if not h.enabled or type(name) ~= "string" or select("#",...) ~= 0 or
                       #name == 0 or #name > 96 then return fn(name,...) end
                    update()
                    local list = byClass[name]
                    if list then
                        counters.hits = counters.hits + 1
                        classCold = 0
                        return copy(list)
                    end
                    if count >= 64 or not string.match(name, "^[%w_]+$") then return fn(name) end
                    if classCold >= 24 then
                        -- Bounded probe set. Collisions only cause extra stock calls.
                        local slot = (#name + string.byte(name, 1) + string.byte(name, -1)) % 32
                        local key = recent[slot]
                        if not key or key.epoch ~= epoch or key.name ~= name then
                            key = key or {}
                            key.epoch, key.name = epoch, name
                            recent[slot] = key
                            counters.bypasses = counters.bypasses + 1
                            return fn(name)
                        end
                    end
                    local before, result = epoch, fn(name)
                    classCold = math.min(classCold + 1, 24)
                    counters.misses = counters.misses + 1
                    if epoch == before and #result <= 256 then
                        count = count + 1
                        byClass[name] = copy(result)
                    end
                    return result
                end
            end)
        end
        if stock(player.GetAll) then
            counters.players = wrap(player,"GetAll",function(fn,h)
                return function(...)
                    if not h.enabled or select("#",...) ~= 0 then return fn(...) end
                    update()
                    if players then
                        counters.hits = counters.hits + 1
                        playerCold = 0
                        return copy(players)
                    end
                    local store = admit(playerCold, playerEpoch == epoch)
                    playerEpoch = epoch
                    if not store then return fn() end
                    local before, result = epoch, fn()
                    playerCold = math.min(playerCold + 1, 24)
                    counters.misses = counters.misses + 1
                    if epoch == before then players = copy(result) end
                    return result
                end
            end)
        end
    end
    if config.compression and not _HOLYLIB and stock(util.Compress) then
        counters.compression = wrap(util,"Compress",function(fn,h)
            local keys, cursor, cold, previous = {}, 0, 0, nil
            return function(data,...)
                if not h.enabled or type(data)~="string" or #data<128 or #data>65536 or
                   select("#",...)~=0 then return fn(data,...) end
                local result = saved[data]
                if result then
                    counters.hits = counters.hits + 1
                    cold, previous = 0, nil
                    return result
                end
                local store = admit(cold, previous == data)
                previous = data
                if not store then return fn(data) end
                cold = math.min(cold + 1, 24)
                counters.misses = counters.misses + 1
                result = fn(data)
                if type(result)=="string" and #result<=65536 then
                    cursor = cursor % 16 + 1
                    if keys[cursor] then saved[keys[cursor]]=nil end
                    keys[cursor], saved[data] = data, result
                end
                return result
            end
        end)
    end
end

function M.stats()
    return counters
end
return M
