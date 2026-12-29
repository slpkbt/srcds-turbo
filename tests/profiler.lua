-- Exercise module behavior on the plain event buckets used by the stock dispatcher.
local compile = loadstring or load
local time, tree, tasks, notices = 0, {}, {}, {}
SysTime = function() return time end
function advance(seconds) time = time + seconds end
hook = {GetTable = function() return tree end}
timer = {
    Create = function(name, seconds, repeats, fn)
        assert(not tasks[name] and seconds == 2 and repeats == 0)
        tasks[name] = fn
    end,
    Exists = function(name) return tasks[name] ~= nil end,
    Remove = function(name) tasks[name] = nil end
}
local timerKey = "SRCDSTurbo.HookProfiler"
local profiler = dofile("addon/lua/srcds_turbo/profiler.lua")
local function start()
    profiler.start({profiler = true, event = function(code, message)
        assert(code == "profiler")
        notices[#notices + 1] = message
    end})
end

local function capture(...) return {n = select("#", ...), ...} end
local function keys(bucket)
    local list = {}
    for k in pairs(bucket) do list[#list + 1] = tostring(k) end
    return table.concat(list, "|")
end

local echo = assert(compile("return function(...) advance(0.005) return ... end",
    "@addons/test/lua/module.lua"))()
local fast = assert(compile("return function() advance(0.001) end",
    "@gamemodes/sandbox/gamemode/test.lua"))()
local function throw() error("hook error") end
local object = {}
local event = {echo = echo, fast = fast, [object] = echo, issue = throw, builtin = print,
    SRCDSTurboTest = echo, ["srcds_turbo.diagnostics"] = echo}
local order = keys(event)
tree.Think, tree.Unrelated = event, {echo = echo}
tree.Move = setmetatable({custom = echo}, {})
local dispatcher = hook.GetTable
local oldDebug = debug.gethook()
profiler.start({profiler = false})
assert(event.echo == echo and not next(tasks) and not profiler.stats().enabled)
start()
assert(keys(event) == order and event.echo ~= echo and event.fast ~= fast)
assert(event[object] == echo and event.builtin == print)
assert(event.SRCDSTurboTest == echo and event["srcds_turbo.diagnostics"] == echo)
assert(tree.Unrelated.echo == echo and tree.Move.custom == echo)
assert(hook.GetTable == dispatcher and debug.gethook() == oldDebug)
local result = capture(event.echo(false, nil, 3, nil, "c", nil, 12, nil))
assert(result.n == 8 and result[1] == false and result[2] == nil and result[3] == 3)
assert(result[5] == "c" and result[7] == 12 and result[8] == nil)
assert(capture(event.echo(nil)).n == 1 and capture(event.fast()).n == 0)
local ok, message = pcall(event.issue)
assert(not ok and message:find("hook error", 1, true))
local state = profiler.stats()
assert(state.enabled and state.tracked == 3 and #state.top == 2)
assert(state.top[1].name == "echo" and state.top[1].addon == "test" and state.top[1].calls == 2)
assert(state.top[1].event == "Think" and state.top[1].source == "addons/test/lua/module.lua:1")
assert(math.abs(state.top[1].total_ms - 10) < 0.0001 and state.top[1].max_ms == 5)
assert(state.top[1].avg_ms == 5 and state.addons[2].name == "sandbox")
state.top[1].calls = -1
assert(profiler.stats().top[1].calls == 2)

-- Re-scan never double-wraps. Removal, replacement and event table swaps win.
local existing = event.echo
tasks[timerKey]()
assert(event.echo == existing)
event.echo = nil
event.fast = echo
tasks[timerKey]()
assert(event.echo == nil and event.fast ~= echo and profiler.stats().tracked == 2)
assert(existing(23) == 23 and #profiler.stats().top == 0)
local replacement = function() return "new" end
event.fast = replacement
profiler.stop()
assert(next(tasks) == nil and event.echo == nil and event.fast == replacement and event.issue == throw)
start()
tree.Think = {new = echo}
tasks[timerKey]()
assert(event.fast == replacement and tree.Think.new ~= echo)
profiler.stop()
assert(tree.Think.new == echo)

-- A callback can even stop diagnostics while it runs.
local selfStop = function() profiler.stop() return 7, nil end
tree.Tick = {endSession = selfStop}
start()
assert(capture(tree.Tick.endSession()).n == 2)
assert(tree.Tick.endSession == selfStop and not profiler.stats().enabled)

-- Copied and foreign hook tables are not supported. No writes on incompatibility.
hook.GetTable = function() return {Think = tree.Think} end
start()
assert(not profiler.stats().enabled and tree.Think.new == echo and #notices == 1)
hook.GetTable = dispatcher
start()
hook.GetTable = function() error("foreign library") end
tasks[timerKey]()
assert(not next(tasks) and not profiler.stats().enabled and tree.Think.new == echo)
hook.GetTable = dispatcher
tasks[timerKey] = echo
start()
assert(tasks[timerKey] == echo and not profiler.stats().enabled)
tasks[timerKey] = nil

tree = {Tick = {}}
for i = 1, 560 do tree.Tick["slot" .. i] = echo end
start()
for _, f in pairs(tree.Tick) do f() end
state = profiler.stats()
assert(state.at_capacity and state.tracked == 512 and #state.top == 10)
assert(#state.addons == 1 and state.addons[1].calls == 512)
profiler.stop()
for _, f in pairs(tree.Tick) do assert(f == echo) end
assert(hook.GetTable == dispatcher and debug.gethook() == oldDebug)
print("Hook profiler lifecycle and callback semantics passed")
