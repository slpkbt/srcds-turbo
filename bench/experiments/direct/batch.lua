-- Compare all lanes against the engine on values from this frame. These
-- diagnostic groups are issued together. Real independent calls cannot wait
-- for a later query, so never include this result in the primary comparison.
require("sstcpp")
function SSTBatchTrial(origin,progress)
    local api=SSTSpatial
    local clock=SSTBenchmarkSample
    local orders={{0,1,2,4,6,8,-1},{-1,8,6,4,2,1,0}}
    local round,index,nextStep,row=1,1,53,nil
    local function compare(ref,got)
        if not got or #got~=#ref then return false end
        for i=1,#ref do
            if ref[i]~=got[i] or ref[i]:GetCreationID()~=got[i]:GetCreationID() then
                return false
            end
        end
        return true
    end
    local function sample(step)
        local input,centers,refs,stock,batch={},{},{},{}
        for i=1,16 do
            local v=origin+Vector(i*16,(step%11)*16,0)
            centers[i]=v
            local k=(i-1)*4
            input[k+1],input[k+2],input[k+3],input[k+4]=v.x,v.y,v.z,512
        end
        local a=clock()
        for _,e in ipairs(ents.GetAll()) do
            if not e:IsEFlagSet(EFL_SERVER_ONLY) then refs[e:EntIndex()]=e end
        end
        row.mapping=row.mapping+(clock()-a)*1e6
        local function baseline()
            local before=clock()
            for i=1,16 do stock[i]=ents.FindInSphere(centers[i],512) end
            row.stock=row.stock+(clock()-before)*1e6
        end
        local function run()
            local start=SysTime()
            local before=clock()
            batch=assert(api.batch(input,refs))
            row.cpu=row.cpu+(clock()-before)*1e6
            row.elapsed=row.elapsed+(SysTime()-start)*1e6
            local dispatched,worker,last,wait,elapsed=api.stats()
            assert(dispatched==row.actual and worker>=0)
            row.worker=row.worker+worker
            row.latency=row.latency+last
            row.wait=row.wait+wait
            row.join=row.join+elapsed
        end
        if row.n%2==0 then baseline() run() else run() baseline() end
        for i=1,16 do
            if not compare(stock[i],batch[i]) then row.mismatch=row.mismatch+1 end
            row.items=row.items+#stock[i]
        end
        row.n=row.n+1
    end
    local function finish(why)
        hook.Remove("Think","SSTBatchTrial")
        api.configure(0)
        print("[SSTCpp]",util.TableToJSON({status=why}))
    end
    hook.Add("Think","SSTBatchTrial",function()
        local step,done=progress()
        if done then finish("partial") return end
        if step<nextStep then return end
        nextStep=step+1
        if not row then
            local request=orders[round][index]
            local actual=api.configure(request)
            if not actual or actual<0 then finish("config") return end
            row={request=request,actual=actual,round=round,n=0,mismatch=0,items=0,stock=0,mapping=0,
                 cpu=0,worker=0,elapsed=0,latency=0,wait=0,join=0}
            return
        end
        local ok,err=pcall(sample,step)
        if not ok then finish(tostring(err)) return end
        if row.n==24 then
            print("[SSTCpp]",util.TableToJSON(row))
            row=nil
            index=index+1
            if index>#orders[round] then
                round=round+1
                if round>#orders then finish("ok") return end
                index=1
            end
        end
    end)
end
