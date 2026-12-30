if not SERVER or not game.IsDedicated() then return end

local version = "1.0.0"
local tag = "[SRCDS Turbo] "
if SRCDSTurbo and SRCDSTurbo.shutdown then SRCDSTurbo.shutdown() end
SRCDSTurbo=nil
local ok = pcall(require, "srcds_turbo")
local native = SRCDSTurboNative
if not ok or not native or native.version ~= version then
    print(tag .. "Native module missing or mismatched. Check lua/bin and restart. / Проверьте модуль в lua/bin и перезапустите сервер.")
    return
end
local id = "SRCDSTurbo.Core"
local dir = "srcds_turbo/"
file.CreateDir("srcds_turbo")
local defaults = {
    profile="balanced", language="en", workers=-1, precision=true, queries=true, compression=true,
    telemetry=true, async_export=true, profiler=false, guard="observe", guard_exempt={}, guard_limit=2,
    guard_trigger_pct=75, guard_ticks=8, guard_hold_s=6
}
local config, events, pending, last, nextUpdate, sequence = {}, {}, {}, {}, 0, 0
local guard = include(dir .. "guard.lua")
local profiler = include(dir .. "profiler.lua")
local queries = include(dir .. "queries.lua")
local retired,cleaning=false,false
local api = {version=version, guard=guard, profiler=profiler}
SRCDSTurbo = api
local function msg(en, ru) return config.language=="ru" and ru or en end
local function event(code,message)
    print(tag .. message)
    events[#events + 1] = {time=os.date("%H:%M:%S"),code=code,message=message}
    if #events > 16 then table.remove(events,1) end
    if (file.Size(dir.."events.txt","DATA") or 0) > 262144 then
        file.Write(dir.."events.previous.txt",file.Read(dir.."events.txt","DATA") or "")
        file.Write(dir.."events.txt","")
    end
    file.Append(dir.."events.txt",os.date("%Y-%m-%d %H:%M:%S ") .. code .. " " .. message .. "\n")
end
local function readConfig()
    local name = dir.."config.json"
    local data = file.Read(name,"DATA")
    if data == nil then
        data = util.TableToJSON(defaults,true)
        file.Write(name,data)
    end
    local parsed = data and util.JSONToTable(data)
    if type(parsed)~="table" or not string.match(data,"^%s*{") then
        event("config_error",msg("Invalid JSON. Keeping previous settings.","Ошибка JSON. Сохранены прежние настройки."))
        return nil
    end
    local c = {}
    for key, v in pairs(defaults) do
        if type(parsed[key])==type(v) then c[key]=parsed[key] else c[key]=v end
    end
    if c.profile=="safe" then
        c.queries,c.compression,c.precision,c.profiler,c.workers=false,false,false,false,0
        if c.guard~="off" then c.guard="observe" end
    elseif c.profile=="diagnostics" then c.profiler=true
    elseif c.profile~="balanced" and c.profile~="performance" and c.profile~="custom" then
        event("profile_error",msg("Unknown profile. Keeping previous settings.","Неизвестный профиль. Сохранены прежние настройки."))
        return nil
    end
    if c.workers<0 then
        c.workers=math.min(c.profile=="performance" and 4 or 2, math.max(0,native.cpus-1))
    end
    c.workers=math.Clamp(math.floor(c.workers),0,math.min(8,native.cpus))
    c.event=event
    return c
end

-- Jobs hold only numbers and byte strings. Callbacks are local to this map.
local function submit(fn, callback, ttl, ...)
    if retired or cleaning or type(callback)~="function" or not config.workers or config.workers==0 then return nil end
    local job=fn(...)
    if job then
        pending[job]={callback=callback,deadline=SysTime()+math.Clamp(tonumber(ttl) or 1,0.01,30)}
    end
    return job
end
function api.Spatial(points,spheres,callback,ttl)
    return submit(native.spatial,callback,ttl,points,spheres)
end
function api.Checksum(bytes,callback,ttl)
    return submit(native.crc,callback,ttl,bytes)
end
function api.Cancel(job)
    if not pending[job] then return false end
    pending[job]=nil
    api.draining=true
    return true
end
local function deliver()
    for _=1,4 do
        -- A previous callback may have reloaded the autorun and started a new pool.
        if retired then return end
        local job,result,latency,compute=native.poll()
        if not job then break end
        local p=pending[job]
        pending[job]=nil
        if p then
            local err
            if SysTime()>p.deadline then err="expired" elseif result==false then err="worker" end
            if err then result=nil end
            local success=pcall(p.callback,result,err,latency,compute)
            if not success then event("callback_error",msg("A job callback failed.","Ошибка обработчика результата.")) end
        end
    end
end
local precise,compat
local function coexist()
    if retired or compat or not _HOLYLIB then return end
    compat=true
    queries.stop()
    event("compatibility",msg("HolyLib detected. Query and compression caches disabled.",
        "Обнаружен HolyLib. Кэш запросов и сжатия отключён."))
end
local function publish()
    local t = SysTime()
    local s = native.stats(1)
    local q, p = queries.stats(), profiler.stats()
    s.holylib=compat
    s.version,s.profile,s.map,s.mode=version,config.profile,game.GetMap(),engine.ActiveGamemode()
    s.target,s.players,s.bots,s.entities=1/engine.TickInterval(),player.GetCount(),#player.GetBots(),ents.GetCount()
    s.physics,s.events,s.addons,s.profiler_elapsed_s=guard.stats(),events,p.addons,p.elapsed_s
    s.hits,s.misses,s.bypasses=q.hits,q.misses,q.bypasses
    s.modules={workers=s.worker_count>0,queries=q.classes or q.players,compression=q.compression,
        guard=s.physics.state~="off" and s.physics.state~="unsupported",profiler=p.enabled,telemetry=config.telemetry}
    if system.IsWindows() then s.modules.precision=precise end
    sequence=sequence+1
    s.sequence,s.timestamp=sequence,os.time()
    s.export_us=last.export_us or 0
    if config.telemetry then
        local json=util.TableToJSON(s)
        if not (config.async_export and s.worker_count>0 and native.publish(json)) then
            file.Write(dir.."stats.json",json)
        end
    end
    s.export_us=(SysTime()-t)*1000000
    last=s
end
local function tick()
    native.tick()
    if not compat and _HOLYLIB then coexist() end
    if next(pending) then deliver()
    elseif api.draining then deliver() api.draining=native.stats().queue>0 end
    if retired then return end
    local now=SysTime()
    if now>=nextUpdate then
        nextUpdate=now+1
        if config.telemetry then publish() else native.stats(1) end
    end
end
local function stop()
    hook.Remove("Tick",id)
    guard.stop()
    profiler.stop()
    queries.stop()
    pending,last={},{}
    api.draining=false
    native.stop()
end
local function start(c)
    if retired or not c then return end
    stop()
    config=c
    local started
    started,precise=native.start(c.workers,c.precision and 1 or 0)
    if not started then
        config.workers=0
        event("worker_error",msg("Worker startup failed.","Не удалось запустить рабочие потоки."))
    end
    compat=false
    queries.start(c)
    coexist()
    guard.start(c)
    hook.Add("Tick",id,tick)
    profiler.start(c)
    nextUpdate=SysTime()+1
    event("ready",string.format(msg("%s | %s | %d workers | %s | %.2f Hz","%s | %s | Потоков %d | %s | %.2f Гц"),
        version,c.profile,c.workers,game.GetMap(),1/engine.TickInterval()))
end

local function command(name,fn)
    concommand.Add("srcds_turbo_"..name,function(ply)
        if IsValid(ply) then return end
        fn()
    end)
end
command("status",function()
    if not config.telemetry and not retired then publish() end
    local s=last
    print(tag..version.." / "..config.profile)
    print(string.format(msg("Rate %.2f / %.2f Hz | P99 (%s) %.3f ms | CPU mean %.3f ms | hits %d | queue %d",
        "Частота %.2f / %.2f Гц | P99 (%s) %.3f мс | CPU в среднем %.3f мс | попаданий %d | в очереди %d"),
        s.tickrate or 0,1/engine.TickInterval(),s.timing or "-",s.p99_ms or 0,s.cpu_avg_ms or 0,s.hits or 0,s.queue or 0))
    print(util.TableToJSON(s.modules or {}))
end)
command("reload",function() start(readConfig()) end)
command("undo",function()
    local n=guard.undo()
    event("undo",string.format(msg("Restored %d objects.","Восстановлено объектов %d."),n))
end)
command("top",function()
    local profile=profiler.stats()
    if not profile.enabled then print(tag..msg("Select Diagnostics to profile hooks.","Для анализа хуков выберите Diagnostics.")) end
    for _,row in ipairs(profile.top) do
        print(string.format("%8.3f ms | %6d | %s | %s | %s",row.total_ms,row.calls,row.event,row.name,row.source))
    end
end)
function api.shutdown()
    if retired then return end
    retired=true
    if SRCDSTurbo==api then SRCDSTurbo=nil end
    stop()
    hook.Remove("ShutDown",id)
    hook.Remove("PreCleanupMap",id)
    hook.Remove("PostCleanupMap",id)
    hook.Remove("Initialize",id)
    hook.Remove("InitPostEntity",id)
end
hook.Add("ShutDown",id,api.shutdown)
hook.Add("Initialize",id,coexist)
hook.Add("InitPostEntity",id,coexist)
hook.Add("PostCleanupMap",id,function() cleaning=false end)
hook.Add("PreCleanupMap",id,function()
    cleaning=true
    pending={}
    api.draining=true
end)
start(readConfig() or {profile="safe",workers=0,language="en",telemetry=true,guard="observe",event=event})
