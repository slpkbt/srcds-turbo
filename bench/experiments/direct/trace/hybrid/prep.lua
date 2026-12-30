-- Diagnostic launches only. Injection point in begin() is given by atstart.lua.
require("sstcpp")
function SSTTracePilotStart(bots,expected,progress,count,samples,stride,mode)
    mode=mode or 0
    local key="SSTTracePilotSample"
    count,samples,stride=count or 6,samples or 48,stride or 5
    local rows,ids={},{}
    local counters={"actors","rays","hits","startsolid","mismatches","leaves","entities","direct_us","list_us",
        "solids","fraction","entity","position","plane","contents","surface","part","retries","raw","direct_miss","list_miss","both_miss","both_hit","starts","ends","entry","exit","identical_t","start_both","start_one","raw_fraction","raw_left","raw_ent","raw_masks","raw_surf","misses_with_other","misses_without_self","misses_many_leaves","known_empty","with_other","missing_self","many_leaves","list_hits","repeat_disagrees","raw1","miss1","raw2","miss2","raw3","miss3","raw4","miss4","raw5","miss5","raw6","miss6"}
    local out={mode=mode,samples=0,bots=expected,sweeps=count,skips=0,max_delta=0,max_leaves=0,max_entities=0,
        direct_first_us=0,list_second_us=0,list_first_us=0,direct_second_us=0,capture_us=0,both_total_us=0}
    for _,field in ipairs(counters) do out[field]=0 end
    local peaks={"max_delta","max_leaves","max_entities","max_start","max_end","miss_delta","max_raw_delta","max_left_delta"}
    for _,key in ipairs(peaks)do out[key]=0 end
    local cpu=type(SSTBenchmarkSample)=="function" and SSTBenchmarkSample()>=0
    local clock=cpu and SSTBenchmarkSample or SysTime
    out.outer_clock=cpu and "thread_cpu" or "wall"
    local function emit(panel,selection)
        local t={panel=panel}
        for key in selection:gmatch("%S+") do
            local value=out[key]
            if type(value)=="number" and key:sub(-3)=="_us" then value=math.floor(value*10+.5)/10 end
            t[key]=value
        end
        print("[SSTCpp]",util.TableToJSON(t))
    end
    local function finish(why)
        hook.Remove("Think",key)
        out.status=why
        emit("summary","mode samples bots sweeps skips actors rays hits list_hits startsolid retries raw mismatches repeat_disagrees direct_us list_us direct_first_us direct_second_us list_first_us list_second_us capture_us both_total_us outer_clock max_delta status first")
        emit("raw","direct_miss list_miss both_miss both_hit starts ends entry exit identical_t start_both start_one raw_fraction raw_left raw_ent raw_masks raw_surf max_start max_end miss_delta max_raw_delta max_left_delta first_raw")
        emit("list","known_empty with_other missing_self many_leaves leaves entities max_entities max_leaves misses_with_other misses_without_self misses_many_leaves raw1 raw2 raw3 raw4 raw5 raw6 miss1 miss2 miss3 miss4 miss5 miss6 solids fraction entity position plane contents surface part")
    end
    if type(SSTTracePilot)~="function" then return finish("missing_function") end
    local last=0
    hook.Add("Think",key,function()
        local step,done=progress()
        if done then return finish("partial") end
        if #bots~=expected or step<52 or step-last<stride then return end
        last=step
        local t0=clock()
        for i=1,expected do
            local p=bots[i]
            if not IsValid(p) or not p:Alive() then out.skips=out.skips+1 return end
            local a,b=p:GetPos(),p:GetVelocity()
            local lo,hi=p:GetCollisionBounds()
            ids[i]=p:EntIndex()
            local j=(i-1)*12
            rows[j+1],rows[j+2],rows[j+3]=a.x,a.y,a.z
            rows[j+4],rows[j+5],rows[j+6]=b.x,b.y,b.z
            rows[j+7],rows[j+8],rows[j+9]=lo.x,lo.y,lo.z
            rows[j+10],rows[j+11],rows[j+12]=hi.x,hi.y,hi.z
        end
        local t1=clock()
        local first=out.samples%2
        local result,why=SSTTracePilot(rows,ids,engine.TickInterval(),first,count,mode)
        local t2=clock()
        if not result then return finish(why or "failed") end
        if result.actors~=expected or result.rays~=expected*count then return finish("work_mismatch") end
        if result.raw~=result.direct_miss+result.list_miss+result.both_miss+result.both_hit then return finish("invalid_counts") end
        if result.raw>0 and not out.first_raw then
            out.first_raw={step=step,ply=result.first_raw,sweep=result.first_raw_index,bits=result.first_raw_bits,
                           direct=result.raw_direct,list=result.raw_cached,left_a=result.left_direct,left_b=result.left_cached}
        end
        if result.mismatches>0 and not out.first then
            out.first={step=step,ply=result.first,sweep=result.sweep,bits=result.first_bits,
                       direct=result.direct_frac,list=result.list_frac}
        end
        out.samples=out.samples+1
        out.capture_us=out.capture_us+(t1-t0)*1e6
        out.both_total_us=out.both_total_us+(t2-t0)*1e6
        if first==0 then
            out.direct_first_us=out.direct_first_us+result.direct_us
            out.list_second_us=out.list_second_us+result.list_us
        else
            out.list_first_us=out.list_first_us+result.list_us
            out.direct_second_us=out.direct_second_us+result.direct_us
        end
        for _,field in ipairs(counters) do out[field]=out[field]+result[field] end
        for _,field in ipairs(peaks) do
            out[field]=math.max(out[field],result[field])
        end
        if out.samples>=samples then return finish(out.mismatches==0 and "equal" or "mismatch") end
    end)
end
