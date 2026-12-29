-- All VPhysics reads and writes happen on the server Lua thread.
-- Observe by default. A protect lease owns only the two damping coefficients.
local M = {}
local id = "SRCDSTurbo.PhysicsGuard"
local clock = SysTime
local max, min = math.max, math.min
local sample, report, ru, budget, trigger, ticks, hold, limit
local exempt, leases, evidence, sweep, pair, held
local hot, critical, cool, alarm, actions, nextAlert, nextAction, nextRestore, nextScan

local function number(value, fallback, low, high)
    value = tonumber(value)
    if not value or value ~= value then return fallback end
    return min(high, max(low, math.floor(value)))
end

local function log(code, en, localized, ...)
    if report then pcall(report, code, string.format(ru and localized or en, ...)) end
end

local function reset()
    sample = {
        mode = "off", state = "off", ms = 0, avg_ms = 0, peak_ms = 0, trend_ms = 0,
        props = 0, active = 0, constrained = 0, links = 0, contacts = 0, probed = 0,
        warnings = 0, actions = 0, limited = 0, overruns = 0, samples = 0, cost_us = 0
    }
    leases, evidence, sweep, pair, held = {}, {}, nil, nil, {}
    hot, critical, cool, alarm, actions = 0, 0, 0, false, 0
    nextAlert, nextAction, nextRestore, nextScan = 0, 0, 0, 0
end
reset()

-- IsPlayerHolding() can turn false when one of several holders lets go (#2046).
-- Keep numeric IDs only. A player dropping a prop cannot clear someone else's grip.
local grips = {
    OnPhysgunPickup = 1, PhysgunDrop = -1,
    GravGunOnPickedUp = 2, GravGunOnDropped = -2,
    OnPlayerPhysicsPickup = 3, OnPlayerPhysicsDrop = -3
}

local function gripEvent(kind)
    return function(ply, ent)
        if not IsValid(ply) or not IsValid(ent) then return end
        local slot, serial = ply:EntIndex(), ent:GetCreationID()
        local row = held[slot]
        if kind > 0 then
            row = row or {}
            row[kind] = serial
            held[slot] = row
        elseif row and row[-kind] == serial then
            row[-kind] = nil
            if not next(row) then held[slot] = nil end
        end
    end
end

local function inUse(ent, p)
    if ent:IsPlayerHolding() or (FVPHYSICS_PLAYER_HELD and p:HasGameFlag(FVPHYSICS_PLAYER_HELD)) then
        return true
    end
    local serial = ent:GetCreationID()
    for _, row in pairs(held) do
        if row[1] == serial or row[2] == serial or row[3] == serial then return true end
    end
    return false
end

local function sameObject(record)
    local ent = record.ent
    return IsValid(ent) and IsValid(record.phys) and ent:GetCreationID() == record.serial
        and ent:GetPhysicsObject() == record.phys
end

local function restore(record)
    if not sameObject(record) then return false end
    local p = record.phys
    local linear, angular = p:GetDamping()
    -- An addon changed the setting. Give its new values precedence.
    if linear ~= record.appliedLinear and angular ~= record.appliedAngular then return false end
    p:SetDamping(linear == record.appliedLinear and record.linear or linear,
        angular == record.appliedAngular and record.angular or angular)
    return true
end

local function release(i)
    local record = table.remove(leases, i)
    local ok, restored = pcall(restore, record)
    if ok and restored then
        log("guard_restore", "Restored damping on prop #%d.", "Сопротивление пропа №%d восстановлено.", record.index)
        return 1
    end
    log("guard_skip", "Skipped restore on prop #%d. Object or setting changed.",
        "Восстановление пропущено для пропа №%d. Объект или настройка изменились.", record.index)
    return 0
end

function M.undo()
    local count = 0
    for i = #leases, 1, -1 do count = count + release(i) end
    evidence = {}
    if limit then actions = limit end -- Suppress further changes for the current incident.
    nextAction = clock() + 10
    if sample.state == "limited" or sample.state == "recovering" then
        sample.state = alarm and "warning" or "normal"
    end
    return count
end

local function clearMap()
    M.undo()
    local mode = sample.mode
    reset()
    sample.mode, sample.state = mode, "normal"
end

function M.stop()
    if sample.mode == "protect" then
        for event in pairs(grips) do hook.Remove(event, id) end
        hook.Remove("PlayerDisconnected", id)
    end
    if sample.mode ~= "off" then
        hook.Remove("Tick", id)
        hook.Remove("PreCleanupMap", id)
        hook.Remove("ShutDown", id)
    end
    if #leases > 0 then M.undo() end
    reset()
    report = nil
end

local function owner(ent)
    -- Only the local connection number is logged. Creator and owner can differ.
    for _, method in ipairs({"CPPIGetOwner", "GetCreator"}) do
        local fn = ent[method]
        if fn then
            local ok, ply = pcall(fn, ent)
            if ok and IsValid(ply) and ply:IsPlayer() then
                return method .. " #" .. ply:UserID()
            end
        end
    end
    return "?"
end

local function excluded(ent, p)
    return ent.SRCDSTurboExempt == true or exempt[string.lower(ent:GetModel() or "")]
        or ent:CreatedByMap() or ent:GetPhysicsObjectCount() ~= 1 or IsValid(ent:GetParent())
        or inUse(ent, p)
end

local function restrict(ent, p, now, contactCount, peerID)
    if sample.mode ~= "protect" or now < nextAction or actions >= limit or #leases >= limit then return end
    local serial = ent:GetCreationID()
    if pair and not pair[serial] and not pair[peerID] then return end
    if not p.GetDamping or not p.SetDamping or not constraint or not constraint.HasConstraints
        or constraint.HasConstraints(ent) then return end
    for _, record in ipairs(leases) do
        if record.ent == ent then return end
    end
    local linear, angular = p:GetDamping()
    if linear >= 2.5 and angular >= 2.5 then return end
    local info = owner(ent)
    local record = {
        ent = ent, phys = p, index = ent:EntIndex(), serial = serial,
        linear = linear, angular = angular, deadline = now + hold
    }
    record.appliedLinear, record.appliedAngular = max(2.5, linear), max(2.5, angular)
    leases[#leases + 1] = record
    p:SetDamping(record.appliedLinear, record.appliedAngular)
    record.appliedLinear, record.appliedAngular = p:GetDamping()
    if linear == record.appliedLinear and angular == record.appliedAngular then
        leases[#leases] = nil
        return
    end
    pair = pair or {[serial] = true, [peerID] = true}
    sample.actions, actions = sample.actions + 1, actions + 1
    nextAction = now + 0.25
    log("guard_limit", "Raised damping on prop #%d (%s), %d contacts, %.2f ms.",
        "Увеличено сопротивление пропа №%d (%s), контактов %d, %.2f мс.",
        record.index, info, contactCount, sample.ms)
end

local function inspect(ent, now)
    if not IsValid(ent) or ent:GetClass() ~= "prop_physics" then return end
    local p = ent:GetPhysicsObject()
    if not IsValid(p) then return end
    sweep.props = sweep.props + 1
    -- HasConstraints prunes invalid entries in-place. Keep observation read-only.
    local constrained = ent.Constraints
    if type(constrained) == "table" and not next(constrained) then constrained = nil end
    if constrained then
        sweep.constrained = sweep.constrained + 1
        if type(constrained) == "table" then
            local n = 0
            for _, link in next, constrained do
                if IsValid(link) and not sweep.seen[link] then
                    sweep.seen[link] = true
                    sweep.links = sweep.links + 1
                end
                n = n + 1
                if n >= 32 then break end
            end
        end
    end
    if not p:IsMotionEnabled() or p:IsAsleep() then return end
    sweep.active = sweep.active + 1
    if not alarm or constrained or not p.IsPenetrating or not p.GetFrictionSnapshot
        or not p:IsPenetrating() or excluded(ent, p) then return end
    local contacts = p:GetFrictionSnapshot()
    sweep.probed = sweep.probed + 1
    sweep.contacts = sweep.contacts + #contacts
    -- Require contact with another prop, not merely the world or a player.
    for i = 1, min(32, #contacts) do
        local other = contacts[i].Other
        local peer = IsValid(other) and other:GetEntity()
        if IsValid(peer) and peer ~= ent and peer:GetClass() == "prop_physics" then
            local key = ent:GetCreationID()
            local previous = evidence[key]
            local serial = peer:GetCreationID()
            sweep.current[key] = {phys = p, peer = serial}
            if not sample.candidate then
                sample.candidate = ent:EntIndex()
                log("guard_candidate", "Prop #%d (%s) overlaps #%d. Check this contact first.",
                    "Проп №%d (%s) пересекается с №%d. Сначала проверьте этот контакт.",
                    sample.candidate, owner(ent), peer:EntIndex())
            end
            if critical >= ticks and previous and previous.peer == serial and previous.phys == p then
                restrict(ent, p, now, #contacts, serial)
            end
            return
        end
    end
end

local function census(now)
    if not sweep then
        if now < nextScan then return end
        sweep = {
            list = ents.FindByClass("prop_physics"), cursor = 1, current = {}, seen = {},
            props = 0, active = 0, constrained = 0, links = 0, contacts = 0, probed = 0
        }
        nextScan = now + (alarm and 0.15 or 1)
    end
    local last = min(#sweep.list, sweep.cursor + (alarm and 5 or 15))
    for i = sweep.cursor, last do inspect(sweep.list[i], now) end
    sweep.cursor = last + 1
    if last == #sweep.list then
        sample.active, sample.props, sample.constrained = sweep.active, sweep.props, sweep.constrained
        sample.links, sample.contacts, sample.probed = sweep.links, sweep.contacts, sweep.probed
        evidence, sweep = sweep.current, nil
    end
end

local function tick(now)
    local ms = physenv.GetLastSimulationTime() * 1000
    if not (ms >= 0 and ms < math.huge) then error("invalid physics timing") end
    sample.ms, sample.samples = ms, sample.samples + 1
    sample.peak_ms = max(sample.peak_ms, ms)
    sample.trend_ms = (ms - sample.avg_ms) * 0.1
    sample.avg_ms = sample.avg_ms + sample.trend_ms
    if ms > budget then sample.overruns = sample.overruns + 1 end
    hot = ms >= trigger and hot + 1 or 0
    critical = ms >= max(trigger, budget) and critical + 1 or 0
    cool = ms <= min(trigger * 0.65, budget * 0.8) and cool + 1 or 0
    if not alarm and hot >= ticks then
        alarm, actions, nextScan, sweep, evidence, pair = true, 0, 0, nil, {}, nil
        if now >= nextAlert then
            sample.warnings, nextAlert = sample.warnings + 1, now + 30
            log("guard_warning", "Physics %.2f ms, budget %.2f ms, %d consecutive high samples.",
                "Физика %.2f мс, бюджет %.2f мс, превышений подряд %d.", ms, budget, hot)
        end
    elseif alarm and cool >= ticks * 2 then
        alarm, sweep, evidence, sample.candidate = false, nil, {}, nil
        log("guard_clear", "Physics load recovered.", "Нагрузка на физику нормализовалась.")
    end
    for i = #leases, 1, -1 do
        local record = leases[i]
        local links = record.ent and IsValid(record.ent) and record.ent.Constraints
        if not sameObject(record) or excluded(record.ent, record.phys)
            or (type(links) == "table" and next(links) ~= nil)
            or not constraint or not constraint.HasConstraints or constraint.HasConstraints(record.ent)
            or now >= record.deadline or (not alarm and now >= nextRestore) then
            release(i)
            nextRestore = now + 0.25
            nextAction = max(nextAction, now + 2)
        end
    end
    census(now)
    if #leases > 0 then
        sample.state = alarm and "limited" or "recovering"
    else
        sample.state = alarm and "warning" or (hot > 0 and "watch" or "normal")
    end
end

local function onTick()
    local now = clock()
    local ok, reason = pcall(tick, now)
    if not ok then
        local line = type(reason) == "string" and reason:match("guard%.lua:(%d+)") or "?"
        log("guard_error", "PhysicsGuard stopped at line %s. Check VPhysics and addon compatibility.",
            "PhysicsGuard остановлен на строке %s. Проверьте совместимость VPhysics и аддонов.", line)
        M.stop()
        sample.state = "unsupported"
        return
    end
    sample.cost_us = sample.cost_us * 0.95 + (clock() - now) * 50000
end

function M.start(config)
    M.stop()
    if config.guard == "off" then return end
    report, ru = config.event, config.language == "ru"
    if not physenv or not physenv.GetLastSimulationTime or not ents or not ents.FindByClass then
        sample.state = "unsupported"
        log("guard_error", "Physics sampling unavailable.", "Измерение нагрузки на физику недоступно.")
        return
    end
    budget = engine.TickInterval() * 1000
    trigger = budget * number(config.guard_trigger_pct, 75, 25, 200) / 100
    ticks = number(config.guard_ticks, 8, 3, 240)
    hold = number(config.guard_hold_s, 6, 1, 30)
    limit = number(config.guard_limit, 2, 1, 4)
    exempt = {}
    if type(config.guard_exempt) == "table" then
        for _, path in ipairs(config.guard_exempt) do
            if type(path) == "string" then exempt[string.lower(path)] = true end
        end
    end
    sample.mode = config.guard == "protect" and "protect" or "observe"
    sample.state = "normal"
    if sample.mode == "protect" then
        for event, kind in pairs(grips) do hook.Add(event, id, gripEvent(kind)) end
        hook.Add("PlayerDisconnected", id, function(ply)
            if IsValid(ply) then held[ply:EntIndex()] = nil end
        end)
    end
    hook.Add("Tick", id, onTick)
    hook.Add("PreCleanupMap", id, clearMap)
    hook.Add("ShutDown", id, M.stop)
end

function M.stats()
    local copy = {}
    for k, v in pairs(sample) do copy[k] = v end
    copy.limited = #leases
    return copy
end

return M
