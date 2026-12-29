-- Injected with a run-specific local "cfg" by run.py. No console/network API.
if CLIENT or not cfg or not game.IsDedicated() then return end
local path = cfg.id .. "/"
file.CreateDir(cfg.id)
local function marker(name, value)
    file.Write(path .. name .. ".txt", tostring(value or SysTime()))
end

local finished = false
local function abort(reason)
    if finished then return end
    finished = true
    marker("error", reason)
    print("[SST bench] " .. reason)
end
hook.Add("OnLuaError", "SSTBenchErrors", function() abort("server_lua_error") end)
hook.Add("ShutDown", "SSTBenchShutdown", function() marker("shutdown", game.GetMap()) end)

local bots, index, props, moved, positions, commands = {}, {}, {}, {}, {}, {}
local step, uses, activePeak = 0, 0, 0
local sample = function() return -1, -1 end
local function setupProbe()
    if not cfg.probe then return true end
    require("sstprobe")
    sample = SSTBenchmarkSample
    return type(sample) == "function" and sample() >= 0
end

local function checkModules()
    local holy = _HOLYLIB == true
    local turbo = type(SRCDSTurbo) == "table" and SRCDSTurbo.version
    if cfg.holy and not holy then return abort("missing_holylib") end
    if cfg.turbo and not turbo then return abort("missing_turbo") end
    if holy and not cfg.holy then return abort("unexpected_holylib") end
    if SRCDSTurbo and not cfg.turbo then return abort("unexpected_turbo") end
    return true
end

-- Match only within one engine tick. Think can be skipped during catch-up.
-- An observed span covers just the region between our callbacks.
local lastThink, thinkTime
hook.Add("Think", "SSTBenchPhase", function()
    lastThink, thinkTime = engine.TickCount(), SysTime()
end)

local spans = { {}, {}, {}, {} }
local function botSpan(tick)
    local span = spans[tick % 4 + 1]
    if span.tick == tick and span.stop then return (span.stop - span.start) * 1000 end
    return -1
end

hook.Add("FinishMove", "SSTBenchLastMove", function(ply)
    if not index[ply] then return end
    local tick = engine.TickCount()
    local span = spans[tick % 4 + 1]
    if span.tick == tick then span.stop = SysTime() end
end)

-- Deterministic input based on bot number and simulation tick, independent of
-- Lua's shared PRNG. Input never targets other players.
hook.Add("StartCommand", "SSTBenchMove", function(ply, cmd)
    local id = index[ply]
    if not id or finished or not ply:Alive() then return end
    local tick = engine.TickCount()
    local span = spans[tick % 4 + 1]
    if span.tick ~= tick then
        span.tick, span.start, span.stop = tick, SysTime(), nil
    end
    local phase = step + id * 17 + cfg.seed
    local yaw = (id * 137 + cfg.seed + math.floor(phase / 67) * 113) % 360
    local look = Angle(0, yaw, 0)
    cmd:ClearButtons()
    cmd:ClearMovement()
    cmd:SetViewAngles(look)
    ply:SetEyeAngles(look)
    cmd:SetForwardMove(185)
    cmd:SetSideMove(phase % 82 < 41 and 75 or -75)
    if phase % 103 == 0 then
        cmd:SetButtons(IN_USE)
        uses = uses + 1
    elseif phase % 89 == 0 then
        cmd:SetButtons(IN_JUMP)
    end
    commands[id] = (commands[id] or 0) + 1
end)

local function floorAt(spot, radius, height)
    local trace = util.TraceHull({
        start = spot + Vector(0, 0, 64), endpos = spot - Vector(0, 0, 192),
        mins = Vector(-radius, -radius, 0), maxs = Vector(radius, radius, height),
        mask = MASK_PLAYERSOLID
    })
    if trace.Hit and not trace.StartSolid and trace.HitWorld and trace.HitNormal.z > 0.8 then
        return trace.HitPos + Vector(0, 0, 3)
    end
end

local function origin()
    local points = ents.FindByClass("info_player_start")
    return IsValid(points[1]) and points[1]:GetPos() or Vector(0, 0, 0)
end

local function addBot(start)
    local i = #bots + 1
    local ply = player.CreateNextBot("SST Lab " .. i)
    if not IsValid(ply) then return abort("bot_creation_failed") end
    bots[i], index[ply] = ply, i
    if not ply:Alive() then ply:Spawn() end
    local spacing = cfg.scene == "cluster" and 45 or 128
    local offset = Vector((i - 1) % 12 - 5.5, math.floor((i - 1) / 12) - 5, 0)
    local spot = floorAt(start + offset * spacing, 17, 73)
    if spot then ply:SetPos(spot) end
end

local function addProps(start)
    if cfg.scene ~= "physics" and cfg.scene ~= "mixed" then return end
    local owned = {}
    -- Only the harness fixtures are non-breakable. Keep collision response,
    -- gravity, motion, player damage and the map's own entities unchanged.
    hook.Add("EntityTakeDamage", "SSTBenchFixtures", function(ent)
        local serial = owned[ent]
        if serial and serial == ent:GetCreationID() then return true end
    end)
    for i = 0, 255 do
        if #props >= cfg.props then break end
        local point = floorAt(start + Vector((i % 16 - 8) * 66, (math.floor(i / 16) - 8) * 66, 0), 24, 96)
        if point then
            local prop = ents.Create("prop_physics")
            if not IsValid(prop) then return abort("prop_creation_failed") end
            prop:SetModel("models/props_c17/oildrum001.mdl")
            prop:SetPos(point + Vector(0, 0, 36))
            prop:Spawn()
            owned[prop] = prop:GetCreationID()
            local phys = prop:GetPhysicsObject()
            if not IsValid(phys) then return abort("physics_unavailable") end
            props[#props + 1] = {entity = prop, serial = owned[prop], body = phys}
        end
    end
    if #props ~= cfg.props then abort("insufficient_floor_space") end
end

local function exercisePhysics()
    local awake = 0
    for i, fixture in ipairs(props) do
        local body = fixture.body
        if not IsValid(body) then
            local ent = fixture.entity
            if not IsValid(ent) or ent:GetCreationID() ~= fixture.serial then return abort("prop_lost") end
            body = ent:GetPhysicsObject()
            if not IsValid(body) then return abort("physics_lost") end
            fixture.body = body
        end
        if (step + i) % 41 == 0 and body:IsMotionEnabled() then
            body:Wake()
            body:SetVelocity(Vector(0, 0, 135))
        end
        if not body:IsAsleep() then awake = awake + 1 end
    end
    activePeak = math.max(activePeak, awake)
    return awake
end

local accumulator = 0
local function exerciseLua(start)
    if cfg.scene ~= "lua" and cfg.scene ~= "mixed" then return 0 end
    local begin = SysTime()
    -- Fixed number of proximity and class lookups, e.g. independent addon
    -- subscriptions scanning for nearby players, props and vehicles.
    for i = 1, 16 do
        local centre = start + Vector(i * 16, (step % 11) * 16, 0)
        accumulator = accumulator + #ents.FindInSphere(centre, 512)
            + #ents.FindByClass("prop_physics") + #player.GetAll()
            + #ents.FindByClass("prop_vehicle_jeep")
    end
    return (SysTime() - begin) * 1000
end

local function checkPlayers()
    if #player.GetHumans() ~= 0 then return abort("human_connected") end
    for id, bot in ipairs(bots) do
        if not IsValid(bot) then return abort("bot_lost") end
        if not bot:Alive() then bot:Spawn() end
        local pos = bot:GetPos()
        if positions[id] and positions[id]:DistToSqr(pos) >= 4 then moved[id] = true end
        positions[id] = pos
    end
end

local header = "tick,interval_ms,thread_ms,cycles,lua_work_ms,awake,physics_ms,tick_then_think_ms,think_then_tick_ms,bot_span_ms\n"
local queue = { peak = 0, samples = 0 }
local function observeQueue()
    if not cfg.turbo then return end
    local data = SRCDSTurboNative.stats()
    queue.samples = queue.samples + 1
    queue.peak = math.max(queue.peak, data.queue)
    queue.last, queue.workers, queue.dropped = data.queue, data.worker_count, data.dropped
end
local workload
local function finish(rows, count, duration, startHeap, drain)
    if finished or not checkModules() then return end
    local active, mobile = 0, 0
    checkPlayers()
    if finished then return end
    for i = 1, #bots do
        if commands[i] and commands[i] > 0 then active = active + 1 end
        if moved[i] then mobile = mobile + 1 end
    end
    local info = {
        map = game.GetMap(), mode = engine.ActiveGamemode(), slots = game.MaxPlayers(),
        target_hz = 1 / engine.TickInterval(), seconds = duration,
        active_bots = active, moving_bots = mobile, live_bots = #player.GetBots(),
        use_requests = uses, props = #props, awake_peak = activePeak,
        entities = #ents.GetAll(), sample_count = count, lua_work_sum = accumulator,
        turbo_version = cfg.turbo and tostring(SRCDSTurbo.version) or "",
        holy_version = cfg.holy and tostring(_HOLYLIB_VERSION or "detected") or "",
        heap_start_kib = startHeap, heap_end_kib = collectgarbage("count"),
        game_version = tostring(VERSION), game_branch = tostring(BRANCH),
        lua_version = jit and jit.version or _VERSION
    }
    if cfg.turbo then
        observeQueue()
        info.queue_peak, info.queue_samples, info.queue_end = queue.peak, queue.samples, queue.last
        info.worker_count, info.dropped = queue.workers, queue.dropped
    end
    if workload then
        if not workload.save(info, path) then return end
        info.drain_ms = drain * 1000
    end
    file.Write(path .. "stats.json", util.TableToJSON(info))
    file.Append(path .. "ticks.txt", table.concat(rows))
    finished = true
    if cfg.change ~= "" then
        marker("changing")
        game.ConsoleCommand("changelevel " .. cfg.change .. "\n")
    else
        marker("done")
    end
end

local function begin()
    local start = origin()
    local ready, first, prev, prevCPU, prevCycles, initialHeap, drainStart, jobTicks
    local work, awake, rows, slow = 0, 0, {}, 0
    local prevTick, preThink, count = nil, -1, 0
    file.Write(path .. "ticks.txt", header)
    if cfg.scene == "spatial" or cfg.scene == "checksum" then
        workload = makeWorkload(cfg, abort)
        jobTicks = math.floor(cfg.seconds / engine.TickInterval() + 0.5)
    end
    hook.Add("Tick", "SSTBenchRun", function()
        if finished then return end
        local now = SysTime()
        if drainStart then
            if now - drainStart > 3 then return abort("job_drain_timeout") end
            if workload.outstanding() == 0 then
                return finish(rows, count, drainStart - first, initialHeap, now - drainStart)
            end
            return
        end
        if #bots < cfg.bots then
            addBot(start) -- at most one new client per tick
            return
        end
        if not ready then
            addProps(start)
            ready = now + cfg.warmup
        end
        if now >= ready then
            if not first then
                if workload and workload.outstanding() > 0 then return abort("undrained_warmup") end
                checkPlayers()
                moved, commands, uses, activePeak, accumulator = {}, {}, 0, 0, 0
                initialHeap = collectgarbage("count")
                marker("begin")
                now = SysTime()
                first = now
            end
            local cpu, cycles = sample()
            local tick = engine.TickCount()
            if prev then
                local dt = now - prev
                slow = dt > 0.1 and slow + 1 or 0
                if dt > 2 or slow >= 5 then return abort("sustained_stall") end
                if cpu < prevCPU or cycles < prevCycles then return abort("probe_counter_reset") end
                local postThink = lastThink == prevTick and thinkTime >= prev and (thinkTime - prev) * 1000 or -1
                local phys = physenv.GetLastSimulationTime and physenv.GetLastSimulationTime() * 1000 or -1
                count = count + 1
                rows[#rows + 1] = string.format("%d,%.6f,%.6f,%.0f,%.6f,%d,%.6f,%.6f,%.6f,%.6f\n",
                    prevTick, dt * 1000,
                    cpu >= 0 and (cpu - prevCPU) * 1000 or -1,
                    cycles >= 0 and cycles - prevCycles or -1, work, awake, phys, postThink, preThink,
                    botSpan(prevTick))
                if (workload and count >= jobTicks) or (not workload and now - first >= cfg.seconds) then
                    marker("end")
                    if workload and workload.outstanding() > 0 then
                        drainStart = now
                        return
                    end
                    return finish(rows, count, now - first, initialHeap, 0)
                end
                if #rows >= 8192 then
                    file.Append(path .. "ticks.txt", table.concat(rows))
                    rows = {}
                end
            end
            prevTick = tick
            preThink = lastThink == tick and thinkTime <= now and (now - thinkTime) * 1000 or -1
            prev, prevCPU, prevCycles = now, cpu, cycles
        end
        if first and count % 67 == 0 then observeQueue() end
        if workload then
            if first then workload.step(count, false)
            elseif ready - now > 0.25 then workload.step(step, true) end
        end
        step = step + 1
        if step % 17 == 0 then checkPlayers() end
        awake = exercisePhysics()
        work = exerciseLua(start)
    end)
end

hook.Add("InitPostEntity", "SSTBenchReady", function()
    if not GetConVar("sv_lan"):GetBool() or #player.GetHumans() > 0 then return abort("wrong_environment") end
    if not checkModules() then return end
    if file.Exists(path .. "changing.txt", "DATA") then
        if game.GetMap() ~= cfg.change then return abort("wrong_second_map") end
        marker("changed")
        timer.Simple(0.5, function() marker("done") end)
        return
    end
    if game.GetMap() ~= cfg.map or engine.ActiveGamemode() ~= cfg.mode then return abort("wrong_map_or_mode") end
    if game.MaxPlayers() < cfg.bots then return abort("insufficient_slots") end
    if not setupProbe() then return abort("missing_probe") end
    marker("ready")
    timer.Simple(0.75, begin)
end)
