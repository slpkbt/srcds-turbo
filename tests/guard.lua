-- Deterministic VPhysics API double. No engine or network required.
local now, duration, scene, journal, callbacks = 0, 0, {}, {}, {}
SysTime = function() return now end
IsValid = function(value) return type(value) == "table" and value.valid == true end
engine = {TickInterval = function() return 0.015 end}
physenv = {GetLastSimulationTime = function() return duration end}
ents = {FindByClass = function(class)
    assert(class == "prop_physics")
    return scene
end}
constraint = {HasConstraints = function(ent) return ent.block end}
hook = {
    Add = function(event, key, fn)
        assert(not callbacks[event])
        callbacks[event] = fn
    end,
    Remove = function(event) callbacks[event] = nil end
}
FVPHYSICS_PLAYER_HELD = 4

local function prop(index)
    local p = {valid = true, linear = 0.125, angular = 0.5, writes = 0, reads = 0}
    local e = {valid = true, serial = index + 100, p = p}
    function e:GetClass() return "prop_physics" end
    function e:GetModel() return self.model or "models/normal.mdl" end
    function e:CreatedByMap() return self.map end
    function e:EntIndex() return index end
    function e:GetCreationID() return self.serial end
    function e:GetPhysicsObject() return self.p end
    function e:GetPhysicsObjectCount() return self.count or 1 end
    function e:GetParent() return self.parent end
    function e:IsPlayerHolding() return self.held end
    function p:GetEntity() return e end
    function p:IsMotionEnabled() return not self.frozen end
    function p:IsAsleep() return self.sleep end
    function p:HasGameFlag(flag)
        assert(flag == FVPHYSICS_PLAYER_HELD)
        return self.held
    end
    function p:IsPenetrating() return not self.clear end
    function p:GetFrictionSnapshot()
        self.reads = self.reads + 1
        return {{Other = self.peer}}
    end
    function p:GetDamping() return self.linear, self.angular end
    function p:SetDamping(linear, angular)
        assert(self.valid)
        self.writes = self.writes + 1
        self.linear, self.angular = linear, angular
    end
    return e
end

local guard = dofile("addon/lua/srcds_turbo/guard.lua")
local function start(mode, count, config)
    guard.stop()
    now, scene, journal = 0, {}, {}
    for i = 1, count or 2, 2 do
        local a, b = prop(i), prop(i + 1)
        a.p.peer, b.p.peer = b.p, a.p
        scene[i], scene[i + 1] = a, b
    end
    config = config or {}
    config.guard = mode
    config.event = function(code, message)
        journal[#journal + 1] = code
        journal[code] = message
    end
    guard.start(config)
    return scene[1], scene[2]
end

local function advance(ticks, ms)
    duration = ms / 1000
    for _ = 1, ticks do
        now = now + math.max(0.015, duration)
        assert(callbacks.Tick, "unexpected guard stop")
        callbacks.Tick()
    end
    return guard.stats()
end

start("off")
assert(next(callbacks) == nil and guard.stats().mode == "off")
local timing = physenv.GetLastSimulationTime
physenv.GetLastSimulationTime = nil
start("protect")
assert(next(callbacks) == nil and guard.stats().state == "unsupported")
physenv.GetLastSimulationTime = timing

local a, b = start("observe")
local link = {valid = true}
a.Constraints, b.Constraints = {link}, {link}
b.p.sleep = true
local s = advance(1, 1.5)
assert(s.ms == 1.5 and s.active == 1 and s.links == 1 and s.constrained == 2)
assert(advance(1, 17).state == "watch")
assert(advance(7, 0).state == "normal")
assert(advance(8, 12).state == "warning")
assert(journal.guard_warning and a.p.reads == 0)
assert(advance(15, 2).state == "warning")
assert(advance(1, 2).state == "normal")
assert(journal.guard_clear and s.samples == 1) -- stats snapshots are independent
assert(advance(40, 21).warnings == 1)
assert(a.p.writes == 0 and b.p.writes == 0)

a, b = start(nil)
s = advance(120, 20)
assert(s.mode == "observe" and s.contacts == 2 and s.candidate == 1)
assert(s.overruns == 120 and s.actions == 0 and a.p.writes == 0)
assert(journal.guard_candidate)

-- Neither a changing peer nor oscillation around the warning threshold is
-- enough to begin or clear an intervention.
a, b = start("protect", 4)
b.SRCDSTurboExempt, scene[3].SRCDSTurboExempt, scene[4].SRCDSTurboExempt = true, true, true
local nextPeer = b.p
function a.p:GetFrictionSnapshot()
    local previousPeer = nextPeer
    nextPeer = nextPeer == b.p and scene[3].p or b.p
    return {{Other = previousPeer}}
end
assert(advance(90, 20).actions == 0)
for _ = 1, 20 do
    assert(advance(1, 11).state == "warning")
    assert(advance(1, 12).state == "warning")
end
assert(advance(16, 3).state == "normal")

a, b = start("protect", 4)
local owner = {valid = true, IsPlayer = function() return true end, UserID = function() return 7 end}
function a:CPPIGetOwner() return owner end
function b:CPPIGetOwner() error("external owner code") end
function b:GetCreator() return owner end
assert(advance(80, 14).actions == 0) -- high but still below the tick budget
assert(advance(7, 20).actions == 0)
assert(advance(50, 20).state == "limited")
assert(journal.guard_candidate:find("CPPIGetOwner #7", 1, true))
assert(journal.guard_limit:find("GetCreator #7", 1, true))
assert(guard.stats().limited == 2 and a.p.writes == 1 and b.p.writes == 1)
assert(a.p.linear == 2.5 and a.p.angular == 2.5)
assert(scene[3].p.writes == 0 and scene[4].p.writes == 0)
assert(advance(16, 0).state == "recovering" and guard.stats().limited == 1)
assert(advance(20, 0).state == "normal")
assert(guard.stats().limited == 0 and journal.guard_restore)
assert(a.p.linear == 0.125 and b.p.angular == 0.5)

a, b = start("protect", 4, {guard_limit = 4})
assert(advance(80, 20).limited == 2) -- unrelated pair stays unaffected
assert(guard.undo() == 2 and guard.undo() == 0)
assert(advance(550, 20).actions == 2) -- suppression lasts throughout incident
assert(a.p.linear == 0.125 and b.p.angular == 0.5)

-- A weld or model change may make a prop ineligible during a live lease.
a, b = start("protect", 2, {guard_exempt = {"models/skip.mdl"}})
assert(advance(60, 20).limited == 2)
a.model, b.Constraints = "models/SKIP.mdl", {{valid = true}}
assert(advance(1, 20).limited == 0)
assert(a.p.writes == 2 and b.p.writes == 2)
a, b = start("protect")
assert(advance(60, 20).limited == 2)
a.block, b.parent = true, {valid = true}
assert(advance(1, 20).limited == 0)
-- Changed values, deleted props, recycled indices and new physics bodies.
a, b = start("protect")
assert(advance(60, 20).limited == 2)
a.p.linear, b.valid = 6, false
assert(guard.undo() == 1 and a.p.linear == 6 and a.p.angular == 0.5)
assert(b.p.writes == 1)
a, b = start("protect")
assert(advance(60, 20).limited == 2)
a.serial, b.p = a.serial + 50, prop(100).p
assert(guard.undo() == 0 and a.p.writes == 1 and b.p.writes == 0)

a, b = start("protect", 2, {guard_hold_s = 1})
assert(advance(100, 20).limited == 0)
assert(a.p.writes == 2 and b.p.writes == 2)
a, b = start("protect")
assert(advance(60, 20).limited == 2)
a.held = true
assert(advance(1, 20).limited == 1 and a.p.writes == 2)
callbacks.PreCleanupMap()
assert(guard.stats().samples == 0 and b.p.writes == 2)
a.held = false
assert(advance(60, 20).limited == 2)
callbacks.ShutDown()
assert(next(callbacks) == nil and a.p.linear == 0.125)

-- Regression for Facepunch #2046. Both engine hold indicators falsely return
-- false after one player drops the prop. An independent grip must still win.
for _, names in ipairs({
    {"OnPhysgunPickup", "PhysgunDrop"}, {"GravGunOnPickedUp", "GravGunOnDropped"},
    {"OnPlayerPhysicsPickup", "OnPlayerPhysicsDrop"}
}) do
    a, b = start("protect")
    local first, second = prop(17), prop(18)
    b.SRCDSTurboExempt = true
    callbacks[names[1]](first, a)
    callbacks[names[1]](second, a)
    callbacks[names[2]](first, a)
    callbacks[names[2]](second, b) -- stale drop for a different entity
    assert(advance(50, 20).actions == 0)
    callbacks.PlayerDisconnected(second)
    assert(advance(40, 20).limited == 1)
    callbacks[names[1]](first, a)
    assert(advance(1, 20).limited == 0)
end

for _, exclude in ipairs({
    function(e) e.held = true end, function(e) e.map = true end,
    function(e) e.Constraints = {link} end, function(e) e.block = true end,
    function(e) e.parent = link end, function(e) e.count = 2 end,
    function(e) e.p.held = true end, function(e) e.p.sleep = true end,
    function(e) e.SRCDSTurboExempt = true end, function(e) e.model = "models/SKIP.mdl" end,
    function(e) e.p.clear = true end, function(e) e.p.frozen = true end,
    function(e) e.p.peer = nil end, function(e) e.p.GetDamping = nil end
}) do
    a, b = start("protect", 2, {guard_exempt = {"models/skip.mdl"}})
    exclude(a)
    exclude(b)
    s = advance(80, 20)
    assert(s.actions == 0 and s.state == "warning")
end

-- A wide scene must never trigger more than six probes on a single tick.
start("protect", 128, {guard_ticks = 1, guard_limit = 200})
advance(3, 20)
local probes = 0
for _, e in ipairs(scene) do probes = probes + e.p.reads end
assert(probes == 6 and guard.stats().actions == 0)
assert(advance(90, 20).actions <= 2)
duration = 0 / 0
callbacks.Tick()
assert(next(callbacks) == nil and guard.stats().state == "unsupported")
assert(journal.guard_error)
for _, e in ipairs(scene) do assert(e.p.linear == 0.125) end
print("PhysicsGuard simulated incidents passed")
