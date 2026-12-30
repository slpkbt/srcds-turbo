require("sstcpp")
function SimZones(ready,length)
    local tick=0
    local key="SSTZones"
    hook.Add("Tick",key,function()
        if not ready() then return end
        if tick==0 then
            local active,why=SSTZonesBegin()
            if not active then
                print("[Sim]","interfaces_unavailable",why)
                hook.Remove("Tick",key)
                return
            end
            if SSTZonesMark then
                hook.Add("Move",key,function(p) SSTZonesMark(1,p:EntIndex()) end)
                hook.Add("FinishMove",key,function() SSTZonesMark(2) end)
            end
            tick=1
            return
        end
        if tick==length then
            local data=SSTZonesEnd()
            if data.sample then
                hook.Remove("Move",key)
                hook.Remove("FinishMove",key)
                for i,r in ipairs(data.sample) do print("[Step]",i,util.TableToJSON(r)) end
                data.sample=nil
            end
            data.ticks=length
            print("[Sim]",util.TableToJSON(data))
            hook.Remove("Tick",key)
        end
        tick=tick+1
    end)
end
