-- Diagnostics only. No global dispatcher replacement or VM debug hook.
local M = {}
local clock = SysTime
local timerName = "SRCDSTurbo.HookProfiler"
local events = {
    "Tick", "Think", "PlayerTick", "PlayerPostThink", "PlayerCanHearPlayersVoice",
    "StartCommand", "SetupMove", "Move", "FinishMove", "ShouldCollide",
    "OnEntityCreated", "EntityRemoved", "EntityTakeDamage", "PhysgunPickup"
}
local capacity = 512
local records, owned = {}, setmetatable({}, {__mode = "k"})
local enabled, started, report, ru = false, 0

local function plain(t)
    return type(t) == "table" and getmetatable(t) == nil
end

local function notice(en, localized)
    if report then pcall(report, "profiler", ru and localized or en) end
end

local function detach(record)
    if rawget(record.bucket, record.id) == record.wrapper then
        rawset(record.bucket, record.id, record.original)
    end
    record.active = false
    record.bucket = nil
end

function M.stop()
    if enabled then timer.Remove(timerName) end
    enabled = false
    for _, record in ipairs(records) do detach(record) end
    records, report = {}, nil
end

-- Passing the results through a vararg function preserves nil holes, trailing nils,
-- and zero returns. Errors propagate normally and are excluded from the totals.
local function finish(row, begin, ...)
    local elapsed = (clock() - begin) * 1000
    row.calls = row.calls + 1
    row.total_ms = row.total_ms + elapsed
    if elapsed > row.max_ms then row.max_ms = elapsed end
    return ...
end

local function instrument(bucket, event, id, original)
    local info = debug.getinfo(original, "S")
    if not info or info.what ~= "Lua" then return end
    local path = (info.source or ""):gsub("^@", ""):gsub("\\", "/")
    if path:find("srcds_turbo/", 1, true) or id:lower():match("srcds[_%.%- ]*turbo") then return end
    -- Keep virtual Lua paths only. Compiled strings can contain arbitrary code.
    local file = ("/" .. path):match("/(addons/[^/]+/lua/.+%.lua)$")
              or ("/" .. path):match("/(gamemodes/.+%.lua)$")
              or ("/" .. path):match("/(lua/.+%.lua)$")
              or "unknown"
    file = file:gsub("%c", ""):sub(1, 180)
    local row = {
        name = id:gsub("%c", ""):sub(1, 96), event = event,
        source = file .. ":" .. (info.linedefined or 0),
        addon = file:match("^addons/([^/]+)/") or file:match("^gamemodes/([^/]+)/")
            or file:match("^lua/([^/]+)/") or "unknown",
        calls = 0, total_ms = 0, max_ms = 0
    }
    local record = {bucket = bucket, id = id, original = original, row = row, active = true}
    local function wrapped(...)
        if not record.active then return original(...) end
        return finish(row, clock(), original(...))
    end
    record.wrapper = wrapped
    owned[wrapped] = true
    records[#records + 1] = record
    rawset(bucket, id, wrapped)
end

local function scan()
    local tree = hook.GetTable()
    if not plain(tree) or not rawequal(tree, hook.GetTable()) then return false end
    -- Do not retain removed callbacks or overwrite a newer registration on stop.
    for i = #records, 1, -1 do
        local r = records[i]
        if not rawequal(rawget(tree, r.row.event), r.bucket) or not plain(r.bucket)
            or rawget(r.bucket, r.id) ~= r.wrapper then
            detach(r)
            records[i] = records[#records]
            records[#records] = nil
        end
    end
    for _, event in ipairs(events) do
        local bucket = rawget(tree, event)
        if plain(bucket) then
            for id, fn in next, bucket do
                if #records >= capacity then return true end
                if type(id) == "string" and type(fn) == "function" and not owned[fn] then
                    instrument(bucket, event, id, fn)
                end
            end
        end
    end
    return true
end

local function refresh()
    local ok, compatible = pcall(scan)
    if ok and compatible then return true end
    notice("Hook profiler stopped. Unsupported hook table.",
        "Профилировщик остановлен. Несовместимая таблица хуков.")
    M.stop()
    return false
end

function M.start(config)
    M.stop()
    if config.profiler ~= true then return end
    report, ru = config.event, config.language == "ru"
    if not debug or not debug.getinfo or not hook.GetTable or timer.Exists(timerName) then
        notice("Hook profiler unavailable.", "Профилировщик хуков недоступен.")
        return
    end
    started = clock()
    if not refresh() then return end
    enabled = true
    timer.Create(timerName, 2, 0, refresh)
end

local function rank(rows)
    table.sort(rows, function(a, b)
        if a.total_ms == b.total_ms then return a.name < b.name end
        return a.total_ms > b.total_ms
    end)
    for i = #rows, 11, -1 do rows[i] = nil end
end

function M.stats()
    local out = {enabled = enabled, tracked = #records, top = {}, addons = {},
        elapsed_s = enabled and clock() - started or 0, at_capacity = #records >= capacity}
    if not enabled then return out end
    local byAddon = {}
    for _, r in ipairs(records) do
        local row = r.row
        if row.calls > 0 then
            local group = byAddon[row.addon]
            if not group then
                group = {name = row.addon, calls = 0, total_ms = 0, max_ms = 0}
                byAddon[row.addon] = group
                out.addons[#out.addons + 1] = group
            end
            group.calls = group.calls + row.calls
            group.total_ms = group.total_ms + row.total_ms
            group.max_ms = math.max(group.max_ms, row.max_ms)
            local copy = {}
            for k, v in pairs(row) do copy[k] = v end
            copy.avg_ms = row.total_ms / row.calls
            out.top[#out.top + 1] = copy
        end
    end
    rank(out.top)
    rank(out.addons)
    return out
end

return M
