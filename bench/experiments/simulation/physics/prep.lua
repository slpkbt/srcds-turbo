-- Isolated experiment only. Never writes body or environment state.
require("sstcpp")
function SSTWorldTrial(fixtures,active,expected,limit)
    local totals={activeMin=1e9,activeMax=0,fixtureMin=1e9,fixtureMax=0,wall=0}
    local count,last,done=0,nil,false
    local key="SSTWorldSnapshot"
    local sample=assert(SSTBenchmarkSample)
    local function emit(name,fields,status)
        local out={panel=name,status=status,n=count}
        for _,k in ipairs(fields)do out[k]=totals[k] end
        print("[SSTCpp]",util.TableToJSON(out))
    end
    local function finish(status)
        if done then return end
        done=true
        hook.Remove("Think",key)
        emit("physics",{"active","activeMin","activeMax","fixtures","fixtureMin","fixtureMax","points","pairs","external","immovable","unclassified","delta","checks","overlaps","strictMissing","swept","sweptMissing","parts","largest","singles","linked","conservative","joint"},status)
        emit("physics_cost",{"capture","contacts","brute","sap","analysis","wall"},status)
        for _,group in ipairs({"a","f"}) do
            local metrics={}
            for mode=0,2 do
                for _,suffix in ipairs({"n","e","t","M","s"})do
                    metrics[#metrics+1]=group..mode..suffix
                end
            end
            emit("motion_"..group,metrics,status)
        end
    end
    hook.Add("Think",key,function()
        local measuring,finished=active()
        if finished then return finish("incomplete") end
        if not measuring then return end
        local tick=engine.TickCount()
        if last==tick then return end
        if last and tick~=last+1 then return finish("skipped_tick") end
        last=tick
        if #fixtures~=expected then return finish("fixture_count")end
        local ids={}
        for i=1,#fixtures do
            local f=fixtures[i]
            if not IsValid(f.entity) or f.entity:GetCreationID()~=f.serial then return finish("stale") end
            ids[i*2-1]=f.entity:EntIndex()
            ids[i*2]=f.serial
        end
        local begin=sample()
        local r,why=SSTWorldProbe(ids,count+1)
        local final=sample()
        if not r then return finish(why or "unavailable") end
        totals.wall=totals.wall+(final-begin)*1000000
        count=count+1
        totals.activeMin=math.min(totals.activeMin,r.active)
        totals.activeMax=math.max(totals.activeMax,r.active)
        totals.fixtureMin=math.min(totals.fixtureMin,r.fixtures)
        totals.fixtureMax=math.max(totals.fixtureMax,r.fixtures)
        for k,v in pairs(r)do
            if k:sub(-1)=="M" then totals[k]=math.max(totals[k] or 0,v)
            else totals[k]=(totals[k] or 0)+v end
        end
        if count==limit then
            return finish(totals.delta>0 and "mismatch" or "complete")
        end
    end)
end
