-- Lab-only script. Do not bundle in the addon.
if not SERVER or not game.IsDedicated() then return end
local key = "SRCDSLabGuardTest"
local logName = "srcds_guardtest.txt"
local props, output = {}, {}
local profiler, guard, synthetic
local done = false

local function log(message)
    output[#output + 1] = "[guardtest] " .. message
    print(output[#output])
    file.Write(logName, table.concat(output, "\n") .. "\n")
end

local function isolated()
    return GetConVar("sv_lan"):GetBool() and GetConVar("sv_hibernate_think"):GetBool()
        and #player.GetHumans() == 0 and #player.GetBots() == 0
end

local function finish(ok, reason)
    if done then return end
    done = true
    if synthetic then pcall(synthetic.stop) end
    if profiler then pcall(profiler.stop) end
    if guard then pcall(guard.stop) end
    hook.Remove("Tick", key)
    for _, e in ipairs(props) do
        if IsValid(e) then e:Remove() end
    end
    log(ok and "PASS" or ("FAIL " .. tostring(reason)))
end

local function checked(fn)
    if done then return end
    if not isolated() then finish(false, "ABORT: requires empty dedicated sv_lan 1 sv_hibernate_think 1") return end
    local ok, err = xpcall(fn, debug.traceback)
    if not ok then finish(false, err) end
end

-- Keep the real PhysObj coefficients and API calls. Synthetic signals live in a
-- second, function-local Lua environment. There is no high-load physics scene.
local function exerciseProtection()
    local callbacks, testObjects, originals = {}, {}, {}
    local t = 0
    local function delegate(real)
        return setmetatable({}, {__index = function(_, k)
            local v = real[k]
            if type(v) == "function" then return function(_, ...) return v(real, ...) end end
            return v
        end})
    end
    for i = 1, 2 do
        local real = props[i]:GetPhysicsObject()
        local body = delegate(real)
        local ent = delegate(props[i])
        function ent:GetPhysicsObject() return body end
        function body:GetEntity() return ent end
        function body:IsPenetrating() return true end
        function body:IsAsleep() return false end
        function body:GetFrictionSnapshot()
            return {{Other = testObjects[3-i]:GetPhysicsObject()}}
        end
        originals[i] = {real:GetDamping()}
        testObjects[i] = ent
    end
    local env = setmetatable({
        SysTime = function() return t end,
        physenv = {GetLastSimulationTime = function() return 0.030 end},
        ents = {FindByClass = function() return testObjects end},
        hook = {
            Add = function(event, _, fn) callbacks[event] = fn end,
            Remove = function(event) callbacks[event] = nil end
        }
    }, {__index = _G})
    local chunk = assert(CompileFile("srcds_turbo/guard.lua"))
    setfenv(chunk, env)
    synthetic = chunk()
    synthetic.start({guard = "protect", event = function(code, msg) log("synthetic " .. code .. " " .. msg) end})
    for _ = 1, 40 do
        t = t + 0.03
        assert(callbacks.Tick, "synthetic controller stopped")
        callbacks.Tick()
    end
    local s = synthetic.stats()
    assert(s.actions == 2 and s.limited == 2, "expected two active damping leases")
    for i = 1, 2 do
        local x, y = props[i]:GetPhysicsObject():GetDamping()
        assert(x > originals[i][1] or y > originals[i][2], "missing real coefficient change")
    end
    assert(synthetic.undo() == 2, "undo did not release both props")
    for i = 1, 2 do
        local x, y = props[i]:GetPhysicsObject():GetDamping()
        assert(math.abs(x - originals[i][1]) < 1e-4 and math.abs(y - originals[i][2]) < 1e-4,
            "undo did not restore both coefficients")
    end
    synthetic.stop()
    log("synthetic pressure and contacts, real VPhysics damping applied and restored on 2 props")
end

local function run()
    assert(SRCDSTurbo, "missing SRCDSTurbo")
    guard = assert(SRCDSTurbo.guard)
    profiler = assert(SRCDSTurbo.profiler)
    local first = guard.stats()
    log(string.format("initial guard mode=%s state=%s samples=%s", first.mode, first.state, first.samples))
    guard.start({guard = "observe", event = function(code, msg) log(code .. " " .. msg) end})
    profiler.stop()
    local anchor = assert(ents.FindByClass("info_player_start")[1], "spawn unavailable")
    local start = anchor:GetPos() + Vector(0, 0, 128)
    for i = 1, 4 do
        local pos = start + Vector((i-1)*76, 0, 0)
        local hit = util.TraceHull({start = pos, endpos = pos, mins = Vector(-23,-23,-23), maxs = Vector(23,23,23)})
        if not hit.StartSolid and not hit.Hit then
            local e = ents.Create("prop_physics")
            assert(IsValid(e))
            props[#props+1] = e
            e:SetModel("models/props_junk/wood_crate001a.mdl")
            e:SetPos(pos)
            e:Spawn()
            local p = e:GetPhysicsObject()
            assert(IsValid(p))
            p:Wake()
            log("spawned " .. #props .. " stable physics handle " .. tostring(p == e:GetPhysicsObject()))
        end
    end
    assert(#props >= 2, "not enough clear spawn positions")
    local origin = props[1]:GetPos()
    local calls = 0
    local function callback(...)
        calls = calls + 1
        if select("#", ...) > 0 then return nil, false, 42, nil end
    end
    hook.Add("Tick", key, callback)
    profiler.start({profiler = true, event = function(code, msg) log(code .. " " .. msg) end})
    local bucket = hook.GetTable().Tick
    local wrapped = assert(bucket[key])
    assert(wrapped ~= callback, "Tick callback not instrumented")
    local function collect(...) return {n = select("#", ...), ...} end
    local values = collect(wrapped(true))
    assert(values.n == 4 and values[1] == nil and values[2] == false and values[3] == 42)
    timer.Simple(2.5, function()
        checked(function()
            local s, p = guard.stats(), profiler.stats()
            log(string.format("live state=%s samples=%d peak_ms=%.6f props=%d active=%d guard_us=%.2f",
                s.state, s.samples, s.peak_ms, s.props, s.active, s.cost_us))
            log(string.format("live profiler tracked=%d top=%d calls=%d", p.tracked, #p.top, calls))
            assert(s.samples > 12 and s.props >= #props and s.actions == 0 and s.state ~= "unsupported")
            assert(props[1]:GetPos():DistToSqr(origin) > 9, "prop never moved")
            assert(p.enabled and p.tracked > 0 and #p.top > 0 and calls > 12)
            local replacement = function() end
            hook.Add("Tick", key, replacement)
            profiler.stop()
            assert(bucket[key] == replacement, "stop replaced newer registration")
            hook.Remove("Tick", key)
            assert(not bucket[key] and not profiler.stats().enabled)
            exerciseProtection()
            finish(true)
        end)
    end)
end

hook.Add("InitPostEntity", key, function()
    timer.Simple(0.8, function() checked(run) end)
end)
