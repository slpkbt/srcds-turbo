-- Check the standalone exercise gate without launching a game.
local callbacks, timer_fn = {}, nil
local marker, lan, count, map, slots = false, false, 1, "gm_flatgrass", 32
local writes = 0
SERVER = true
game = {
    IsDedicated = function() return true end,
    GetMap = function() return map end,
    MaxPlayers = function() return slots end
}
file = {
    Exists = function() return marker end,
    Write = function(name, data)
        assert(name == "soak_sst.txt" and data == "")
        writes = writes + 1
    end
}
hook = {Add = function(name, _, fn) callbacks[name] = fn end}
timer = {Simple = function(delay, fn) assert(delay == 9) timer_fn = fn end}
player = {
    GetCount = function() return count end,
    CreateNextBot = function() error("reached bot creation") end
}
engine = {ActiveGamemode = function() return "sandbox" end}
function GetConVar(name)
    assert(name == "sv_lan")
    return {GetBool = function() return lan end}
end
function IsValid() return true end
function SysTime() return 0 end
local owner = {IsBot = function() return false end, GetPos = function() return {} end}
local function start()
    timer_fn = nil
    callbacks.PlayerInitialSpawn(owner)
    assert(timer_fn)
    timer_fn()
end

dofile("bench/soak.lua")
assert(next(callbacks) == nil)
marker = true
dofile("bench/soak.lua")
callbacks.PlayerInitialSpawn({IsBot = function() return true end})
assert(timer_fn == nil)
lan = true
start()  -- No native module.
SRCDSTurbo = {Spatial = function() end, Checksum = function() end}
lan = false
start()
lan, slots = true, 16
start()
slots, count = 32, 2
start()
count, map = 1, "gm_construct"
start()
assert(writes == 0)
map = "gm_flatgrass"
local ok, reason = pcall(start)
assert(not ok and reason:find("reached bot creation", 1, true) and writes == 1)
print("PASS soak fixture prerequisites")
