-- Standalone diagnostic. CPU numbers are seconds on the game thread.
-- A capital letter marks a method entry and a lowercase letter marks its exit.
function SSTObservePostCalls(index,bots,ready,stride)
    local cpu=assert(SSTBenchmarkSample)
    assert(cpu()>=0 and system.IsLinux())
    local names={F="FinishMove",P="PlayerPostThink",C="CalcMainActivity",
        T="TranslateActivity",U="UpdateAnimation",G="GrabEarAnimation"}
    local gm=assert(GAMEMODE)
    local key="SSTPostIntervals"
    local rows,restore={},{}
    local clock={panel="clock",samples=1000,read=0,empty=0,adjacent=0}
    local total={panel="post",boundary="hook.Call",commands=0,selected=0,ticks=0,rows=0,limit=0,missing=0,
        reentered=0,foreign=0,interleaved=0,changed=0,frame_cpu=0,backwards=0,
        bots=bots,stride=stride,first_tick=-1,last_tick=-1}
    local orders,counts,durations,gaps,gapcount={},{},{},{},{}
    local active,started,turn,actor=false,nil,0,nil
    local function event(r,code)
        local n=r.n+1
        if n>64 then total.limit=total.limit+1 return end
        r.n=n
        r.code[n]=code
        r.turn[n]=turn
        r.localActor[n]=r.id==actor
        r.time[n]=cpu()
    end
    local function finish(r,code,...)
        event(r,code)
        return ...
    end
    local function wrap(original,code,lookup)
        local exit=string.lower(code)
        return function(self,p,...)
            if active then
                local id=lookup[p]
                local r=id and rows[id]
                if r and r.chosen then
                    event(r,code)
                    return finish(r,exit,original(self,p,...))
                end
            end
            return original(self,p,...)
        end
    end
    -- The same call boundary is measured twice with an empty body.
    -- Preserve raw measurements rather than subtracting a guessed overhead.
    local function calibrate()
        local stub={}
        local r=rows[1]
        local f=wrap(function()end,"F",{[stub]=1})
        active,r.chosen=true,true
        for i=1,clock.samples+100 do
            r.n=0
            local t0=cpu()
            local t1=cpu()
            f(gm,stub)
            f(gm,stub)
            if i>100 then
                clock.read=clock.read+t1-t0
                clock.empty=clock.empty+r.time[2]-r.time[1]
                clock.adjacent=clock.adjacent+r.time[3]-r.time[2]
            end
        end
        active,r.chosen,r.n=false,false,0
    end
    for i=1,bots do rows[i]={id=i,n=0,code={},time={},turn={},localActor={},chosen=false} end
    calibrate()
    local function record(r)
        total.rows=total.rows+1
        if r.n==0 or r.commands~=1 then total.missing=total.missing+1 end
        local order=table.concat(r.code,"",1,r.n)
        orders[order]=(orders[order] or 0)+1
        local open={}
        for i=1,r.n do
            local code=r.code[i]
            local label=string.upper(code)
            if not r.localActor[i] then total.foreign=total.foreign+1 end
            if i>1 then
                local dt=r.time[i]-r.time[i-1]
                if dt<0 then total.backwards=total.backwards+1 end
                if r.turn[i]~=r.turn[i-1] then total.interleaved=total.interleaved+1
                elseif r.localActor[i] and r.localActor[i-1] then
                    local edge=r.code[i-1]..code
                    gaps[edge]=(gaps[edge] or 0)+dt
                    gapcount[edge]=(gapcount[edge] or 0)+1
                end
            end
            if code==label then
                if open[code] then total.reentered=total.reentered+1 end
                open[code]=i
            else
                local first=open[label]
                if first and r.turn[first]==r.turn[i] then
                    counts[label]=(counts[label] or 0)+1
                    durations[label]=(durations[label] or 0)+r.time[i]-r.time[first]
                else total.missing=total.missing+1 end
                open[label]=nil
            end
        end
        if next(open) then total.missing=total.missing+1 end
    end
    local function emit(t)
        print("[SSTCpp]",util.TableToJSON(t))
    end
    local function panel(label,values)
        local page,chunk,n=1,{},0
        for k,v in pairs(values) do
            if n==8 then
                emit({panel=label,page=page,values=chunk})
                chunk,n,page={},0,page+1
            end
            n=n+1
            chunk[k]=v
        end
        emit({panel=label,page=page,values=chunk})
    end
    local function close()
        active=false
        hook.Remove("StartCommand",key)
        hook.Remove("Tick",key)
        hook.Remove("ShutDown",key)
        for _,v in ipairs(restore) do
            if rawget(hook,"Call")==v.wrapper then rawset(hook,"Call",v.old)
            else total.changed=total.changed+1 end
        end
        emit(total)
        emit(clock)
        panel("orders",orders)
        panel("calls",counts)
        panel("inclusive",durations)
        panel("edges",gapcount)
        panel("elapsed",gaps)
    end
    local entry,exit={},{}
    for code,name in pairs(names) do entry[name]=code exit[name]=string.lower(code) end
    local original=assert(rawget(hook,"Call"))
    local function observe(...)
        if active then
            local name,self,p=...
            local code=entry[name]
            if code then
                local id=index[p]
                local r=id and rows[id]
                if r and r.chosen then
                    event(r,code)
                    return finish(r,exit[name],original(...))
                end
            end
        end
        return original(...)
    end
    restore[1]={wrapper=observe,old=original}
    rawset(hook,"Call",observe)
    hook.Add("StartCommand",key,function(p)
        if not active then return end
        turn=turn+1
        actor=index[p]
        if actor and rows[actor] then
            total.commands=total.commands+1
            local r=rows[actor]
            if r.chosen then total.selected=total.selected+1 r.commands=r.commands+1 end
        end
    end)
    hook.Add("Tick",key,function()
        if active then
            local stop=cpu()
            active=false
            total.frame_cpu=total.frame_cpu+stop-started
            for i=1,bots do if rows[i].chosen then record(rows[i]) end end
            total.ticks=total.ticks+1
            if total.ticks==240 then return close() end
        end
        if not ready() then return end
        total.last_tick=engine.TickCount()
        if total.first_tick<0 then total.first_tick=total.last_tick end
        for i=1,bots do
            local r=rows[i]
            r.n,r.commands,r.chosen=0,0,(i+total.ticks)%stride==0
        end
        actor=nil
        active=true
        started=cpu()
    end)
    hook.Add("ShutDown",key,close)
end
