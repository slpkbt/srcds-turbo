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
-- Gate the paired-work counters at the same two Tick boundaries as the
-- intervals. Bot setup, warmup and asynchronous job drain are outside them.
local measuring, warmSteps = false, 0
local jumps, spawnRequests, respawns = 0, 0, 0
local impulses, awakeSum, queries = 0, 0, 0
if cfg.equal_steps then
    hook.Add("PlayerSpawn", "SSTBenchRespawn", function(ply)
        if measuring and index[ply] then respawns = respawns + 1 end
    end)
end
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
        if not cfg.equal_steps or measuring then uses = uses + 1 end
    elseif phase % 89 == 0 then
        cmd:SetButtons(IN_JUMP)
        if measuring then jumps = jumps + 1 end
    end
    if not cfg.equal_steps or measuring then commands[id] = (commands[id] or 0) + 1 end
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

-- Plan a clear spawn for each bot against a player-free map. Otherwise a
-- failed trace silently leaves several players at the same default spawn.
-- Preserve the normal grid. Reserve other grid cells only if a cell is blocked.
local spawns, alternateSpawns = {}, 0
local function planSpawns(start)
    local count = cfg.bots
    if count == 0 then return true end
    local spacing = cfg.scene == "cluster" and 45 or 128
    local function find(x,y)
        return floorAt(start + Vector(x - 5.5, y - 5, 0) * spacing, 17, 73)
    end
    local vacant = {}
    for i=1,count do
        spawns[i] = find((i-1)%12, math.floor((i-1)/12))
        if not spawns[i] then vacant[#vacant+1] = i end
    end
    alternateSpawns = #vacant
    local nextIndex = 1
    for radius=0,8 do
        for y=-radius,10+radius do
            for x=-radius,11+radius do
                if nextIndex > #vacant then return true end
                if (radius==0 and y*12+x>=count) or (radius>0 and
                    (x == -radius or x == 11+radius or y == -radius or y == 10+radius)) then
                    local spot = find(x,y)
                    if spot then
                        spawns[vacant[nextIndex]], nextIndex = spot, nextIndex + 1
                    end
                end
            end
        end
    end
    return nextIndex > #vacant
end

local function addBot(start)
    local i = #bots + 1
    local ply = player.CreateNextBot("SST Lab " .. i)
    if not IsValid(ply) then return abort("bot_creation_failed") end
    bots[i], index[ply] = ply, i
    if not ply:Alive() then ply:Spawn() end
    local spacing = cfg.scene == "cluster" and 45 or 128
    local offset = Vector((i - 1) % 12 - 5.5, math.floor((i - 1) / 12) - 5, 0)
    local spot = spawns[i] or floorAt(start + offset * spacing, 17, 73)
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
            if measuring then impulses = impulses + 1 end
        end
        if not body:IsAsleep() then awake = awake + 1 end
    end
    activePeak = math.max(activePeak, awake)
    if measuring then awakeSum = awakeSum + awake end
    return awake
end

local accumulator = 0
local function exerciseLua(start)
    if cfg.scene ~= "lua" and cfg.scene ~= "mixed" then return 0 end
    local begin = SysTime()
    -- Fixed number of proximity and class lookups, e.g. independent addon
    -- subscriptions scanning for nearby players, props and vehicles.
    local subscriptions = 16
    for i = 1, subscriptions do
        local centre = start + Vector(i * 16, (step % 11) * 16, 0)
        accumulator = accumulator + #ents.FindInSphere(centre, 512)
            + #ents.FindByClass("prop_physics") + #player.GetAll()
            + #ents.FindByClass("prop_vehicle_jeep")
    end
    if measuring then queries = queries + subscriptions * 4 end
    return (SysTime() - begin) * 1000
end

local function checkPlayers(snapshotOnly)
    if #player.GetHumans() ~= 0 then return abort("human_connected") end
    for id, bot in ipairs(bots) do
        if not IsValid(bot) then return abort("bot_lost") end
        if not snapshotOnly and not bot:Alive() then
            if measuring then spawnRequests = spawnRequests + 1 end
            bot:Spawn()
        end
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
local function saveSteps(info)
    local total, smallest, largest = 0, commands[1] or 0, 0
    for id = 1, #bots do
        local n = commands[id] or 0
        commands[id] = n
        total, smallest, largest = total + n, math.min(smallest, n), math.max(largest, n)
    end
    info.alternate_spawns = alternateSpawns
    info.warmup_steps, info.steps = warmSteps, step - warmSteps
    info.first_step, info.last_step = warmSteps + 1, step
    info.commands_per_bot, info.commands_total = commands, total
    info.commands_min, info.commands_max = smallest, largest
    info.jump_requests, info.respawn_requests, info.respawns = jumps, spawnRequests, respawns
    if not cfg.extended then
        info.physics_impulses, info.awake_sum, info.lua_queries = impulses, awakeSum, queries
    end
end

local workload, extended
local function finish(rows, count, duration, startHeap, drain)
    if finished or not checkModules() then return end
    local active, mobile = 0, 0
    if not cfg.equal_steps then checkPlayers() end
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
    if cfg.equal_steps then saveSteps(info) end
    if extended then extended.save(info) end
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

-- Source stores the tick interval as a float. Avoid an extra step for
-- e.g. 3 / float32(0.015) = 200.00000447. Allow half a float ULP.
local function stepsFor(seconds)
    local n = seconds / engine.TickInterval()
    return math.ceil(n - n * 2^-24)
end

local function begin()
    local start = origin()
    if cfg.equal_steps and not planSpawns(start) then return abort("insufficient_player_space") end
    local warmTicks = cfg.equal_steps and stepsFor(cfg.warmup)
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
            -- Re-establish the planned layout simultaneously after the last
            -- player joins, before either the warmup or observation window.
            if cfg.equal_steps then
                for i, bot in ipairs(bots) do bot:SetPos(spawns[i]) end
            end
            if cfg.extended then
                extended = makeExtended(cfg, abort, start, bots, props)
                if finished then return end
                jobTicks = math.floor(cfg.seconds / engine.TickInterval() + 0.5)
                now = SysTime()
            else
                addProps(start)
            end
            ready = now + cfg.warmup
            if cfg.equal_steps then jobTicks = stepsFor(cfg.seconds) end
        end
        local warmLeft = warmTicks and (warmTicks - step) * engine.TickInterval() or ready - now
        if warmLeft <= 0 then
            if not first then
                if workload and workload.outstanding() > 0 then return abort("undrained_warmup") end
                checkPlayers()
                moved, commands, uses, activePeak, accumulator = {}, {}, 0, 0, 0
                if extended then
                    extended.start()
                    if finished then return end
                end
                initialHeap = collectgarbage("count")
                marker("begin")
                now = SysTime()
                first = now
                if cfg.equal_steps then warmSteps, measuring = step, true end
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
                if (jobTicks and count >= jobTicks) or (not jobTicks and now - first >= cfg.seconds) then
                    if cfg.equal_steps then measuring = false end
                    marker("end")
                    if cfg.equal_steps then
                        checkPlayers(true)
                        if finished then return end
                    end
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
            elseif warmLeft > 0.25 then workload.step(step, true) end
        end
        step = step + 1
        if step % 17 == 0 then checkPlayers() end
        if extended then
            local left = first and (jobTicks - count) * engine.TickInterval() or warmLeft
            awake, work = extended.step(left)
        else
            awake = exercisePhysics()
            work = exerciseLua(start)
        end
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
