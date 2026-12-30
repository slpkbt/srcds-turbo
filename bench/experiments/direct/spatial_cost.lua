-- Diagnostic only. No result from this instrumented scenario is a speedup.
require("sstcpp")
function SSTCompareSpatial(origin,progress)
    local api=SSTSpatial
    local clock=SSTBenchmarkSample
    local report={samples=0,queries=0,errors=0,diffs=0,stock=0,live=0,batch=0,capture=0,
        mapping=0,touched=0,entries=0,peak=0}
    local function compare(ref,got)
        if not got or #got~=#ref then report.diffs=report.diffs+1 return end
        for i=1,#ref do
            if ref[i]~=got[i] or ref[i]:GetCreationID()~=got[i]:GetCreationID() then
                report.diffs=report.diffs+1
                return
            end
        end
    end
    local function sample(step)
        local input,centers,refs,stock,live={},{},{},{},{}
        for i=1,16 do
            local v=origin+Vector(i*16,(step%11)*16,0)
            centers[i]=v
            local b=(i-1)*4
            input[b+1],input[b+2],input[b+3],input[b+4]=v.x,v.y,v.z,512
        end
        local a=clock()
        for _,e in ipairs(ents.GetAll()) do
            if not e:IsEFlagSet(EFL_SERVER_ONLY) then refs[e:EntIndex()]=e end
        end
        local b=clock()
        local n=assert(api.captureCount())
        local c=clock()
        local function baseline()
            for i=1,16 do stock[i]=ents.FindInSphere(centers[i],512) end
        end
        local function direct()
            for i=1,16 do
                local v=centers[i]
                live[i]=assert(api.query(v.x,v.y,v.z,512,refs))
            end
        end
        local batch
        local function combined()
            batch=assert(api.batch(input,refs))
        end
        local function measure(label,fn)
            local x=clock()
            fn()
            report[label]=report[label]+clock()-x
        end
        if report.samples%2==0 then
            measure("stock",baseline)
            measure("live",direct)
            measure("batch",combined)
        else
            measure("batch",combined)
            measure("live",direct)
            measure("stock",baseline)
        end
        report.entries=report.entries+n
        report.peak=math.max(n,report.peak)
        report.capture=report.capture+c-b
        report.mapping=report.mapping+b-a
        for i=1,16 do
            compare(stock[i],live[i])
            compare(stock[i],batch[i])
            report.touched=report.touched+#stock[i]
            report.queries=report.queries+1
        end
        report.samples=report.samples+1
    end
    local nextStep=50
    hook.Add("Think","SSTSpatialCost",function()
        local step,done=progress()
        if step<nextStep and not done then return end
        local ok,err=pcall(sample,step)
        nextStep=step+5
        if not ok then report.errors=report.errors+1 report.message=tostring(err) end
        if not ok or done or report.samples>=80 then
            hook.Remove("Think","SSTSpatialCost")
            if report.samples>0 then
                for _,k in ipairs({"stock","live","batch","capture","mapping"}) do
                    report[k]=report[k]*1e6/report.samples
                end
            end
            print("[SSTCpp]",util.TableToJSON(report))
        end
    end)
end
