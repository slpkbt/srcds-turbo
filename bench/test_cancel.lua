-- Offline regression for the real Lua dispatch loop. Run from repository root.
-- The fake completion queue holds permits until native.poll() is called.
local noop = function() end
local hooks, queue, serial, now = {}, {}, 0, 0
local version = assert(io.open("VERSION", "r"))
local tag = version:read("*l"):match("^%s*(.-)%s*$")
version:close()
SERVER = true
game = {IsDedicated = function() return true end, GetMap = function() return "gm_construct" end}
engine = {TickInterval = function() return 0.015 end}
file = {
    CreateDir = noop, Read = function() return "{}" end, Append = noop, Write = noop,
    Size = function() return -1 end
}
util = {JSONToTable = function() return {} end}
concommand = {Add = noop}
function SysTime() return now end
function math.Clamp(n, lo, hi) return math.min(hi, math.max(n, lo)) end
function include() return {start = noop, stop = noop} end
hook = {
    Add = function(name, id, fn) if id == "SRCDSTurbo.Core" then hooks[name] = fn end end,
    Remove = function(name) hooks[name] = nil end
}
package.loaded.srcds_turbo = true
SRCDSTurboNative = {
    version = tag, cpus = 4, start = function() return true, false end,
    stop = function() queue = {} end, tick = noop,
    crc = function()
        if #queue == 16 then return nil end
        serial = serial + 1
        queue[#queue + 1] = serial
        return serial
    end,
    poll = function() return table.remove(queue, 1), 77, 0.001, 0.0005 end,
    stats = function() return {queue = #queue} end
}
dofile("addon/lua/autorun/server/srcds_turbo.lua")
local api = assert(SRCDSTurbo)
local delivered = 0
local function onDelivery() delivered = delivered + 1 end
for i=1,16 do
    local id = assert(api.Checksum("test", onDelivery))
    assert(api.Cancel(id) and not api.Cancel(id))
end
assert(not api.Checksum("full", onDelivery))
for _=1,4 do hooks.Tick() end
assert(#queue == 0 and delivered == 0, "stale jobs after canceling all callbacks")
assert(api.Checksum("accepted", onDelivery))
hooks.Tick()
assert(delivered == 1, "queue did not recover")
assert(api.Checksum("stale", onDelivery))
hooks.PreCleanupMap()
assert(not api.Checksum("while deleting", onDelivery))
hooks.Tick()
hooks.PostCleanupMap()
assert(delivered == 1 and #queue == 0, "pre-cleanup callback leaked into new world")
local reason
assert(api.Checksum("late", function(value, err) if value == nil then reason = err end end, 0.01))
now = now + 0.05
hooks.Tick()
assert(reason == "expired")
dofile("addon/lua/autorun/server/srcds_turbo.lua")
assert(SRCDSTurbo ~= api and not api.Checksum("retired", onDelivery))
api.shutdown()
assert(SRCDSTurbo.Checksum("new", onDelivery))
hooks.Tick()
assert(delivered == 2 and #queue == 0)
-- An addon can hot-reload the autorun from inside a completion callback.
-- The old delivery loop must leave the next generation's results alone.
assert(SRCDSTurbo.Checksum("reload", function()
    dofile("addon/lua/autorun/server/srcds_turbo.lua")
    assert(SRCDSTurbo.Checksum("fresh", onDelivery))
end))
hooks.Tick()
assert(delivered == 2 and #queue == 1, "old dispatcher drained a new-generation result")
hooks.Tick()
assert(delivered == 3 and #queue == 0, "new dispatcher did not receive the result")
hooks.ShutDown()
assert(SRCDSTurbo == nil)
assert(next(hooks) == nil and #queue == 0)
print("Passed cancellation, queue recovery, cleanup, expiry and shutdown.")
