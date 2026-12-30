require("sstcpp")
function SSTLookAhead(lead)
    assert(type(SSTPlayerHint)=="function")
    local slots=math.min(128,game.MaxPlayers())
    local warm=SSTPlayerHint
    if lead==0 then
        hook.Add("Tick","SSTLookAhead",function() warm(1,slots) end)
    elseif lead>0 then
        hook.Add("SetupMove","SSTLookAhead",function(p)
            local target=(p:EntIndex()-1+lead)%slots+1
            warm(target,target)
        end)
    end
    print("[SSTCpp]",util.TableToJSON({lead=lead,slots=slots}))
end
