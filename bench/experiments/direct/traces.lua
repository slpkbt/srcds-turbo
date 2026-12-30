-- Extra diagnostics in a separate launch only. Read global trace counters without clearing.
require("sstcpp")
function SSTCountTraces()
    local out = {ticks=0,moves=0,traces=0,contents=0,enumerated=0,resets=0,missing=0}
    local a,b,c,first,last,enabled
    hook.Add("Move","SSTTraces",function(p)
        if enabled then
            last=p
            a,b,c=SSTTraceCounts()
        end
    end)
    hook.Add("FinishMove","SSTTraces",function(p)
        if not enabled then return end
        if last~=p or not a then out.missing=out.missing+1 return end
        local x,y,z=SSTTraceCounts()
        if x<a or y<b or z<c then out.resets=out.resets+1 else
            out.traces,out.contents,out.enumerated=out.traces+x-a,out.contents+y-b,out.enumerated+z-c
        end
        out.moves=out.moves+1
        last=nil
    end)
    local wait=60
    hook.Add("Tick","SSTTraces",function()
        if wait>0 then wait=wait-1 return end
        if not enabled then
            first={SSTTraceCounts()}
            enabled=true
            return
        end
        out.ticks=out.ticks+1
        if out.ticks==400 then
            local x,y,z=SSTTraceCounts()
            out.whole={x-first[1],y-first[2],z-first[3]}
            enabled=false
            hook.Remove("Tick","SSTTraces")
            hook.Remove("Move","SSTTraces")
            hook.Remove("FinishMove","SSTTraces")
            print("[SSTCpp]",util.TableToJSON(out))
        end
    end)
end
