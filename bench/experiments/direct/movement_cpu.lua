-- Separate Vanilla diagnostic. Measure the command interval after GM:Move
-- and before our FinishMove callback. Preserve return count, including nil.
function SSTMoveWindow(stride,ready)
    local read = assert(SSTBenchmarkSample)
    assert(system.IsLinux() and read() >= 0)
    local gm = GAMEMODE
    local old,own = assert(gm.Move),rawget(gm,"Move")
    local key = "SSTMovementWindow"
    local report = {stride=stride, commands=0, samples=0, lost=0, bypass=0,
        ticks=0, cpu=0, overhead=0, all_cpu=0}
    local tick, mark, actor, start, index = -60,nil,nil,nil,0

    local function begin(p,...)
        if actor then report.lost=report.lost+1 end
        if (...) then report.bypass=report.bypass+1 end
        actor = p
        mark = read()
        return ...
    end
    local function move(self,p,...)
        if tick < 0 then return old(self,p,...) end
        index = index+1
        report.commands = report.commands+1
        if (index+tick)%stride ~= 0 then return old(self,p,...) end
        return begin(p,old(self,p,...))
    end
    local function finish(p)
        if not actor then return end
        local t = read()
        if actor ~= p then
            report.lost=report.lost+1
        else
            report.cpu = report.cpu+(t-mark)
            report.samples = report.samples+1
            local a = read()
            local b = read()
            report.overhead = report.overhead+(b-a)
        end
        actor = nil
    end
    rawset(gm,"Move",move)
    hook.Add("FinishMove",key,finish)
    hook.Add("Tick",key,function()
        if ready and not ready() then return end
        tick = tick+1
        index = 0
        if tick == 0 then
            start = read()
        elseif tick == 400 then
            report.all_cpu = read()-start
            report.ticks = tick
            if actor then report.lost=report.lost+1 end
            report.replaced = gm.Move ~= move
            if not report.replaced then rawset(gm,"Move",own) end
            hook.Remove("Tick",key)
            hook.Remove("FinishMove",key)
            print("[SSTCpp]",util.TableToJSON(report))
        end
    end)
end
