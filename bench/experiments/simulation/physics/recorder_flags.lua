require("sstcpp")
function SSTTakeWorld(fixtures,phase)
    local key="SSTWorldRecording"
    local summary={n=0,points=0,fixtures=0,active=0}
    local function done(reason)
        hook.Remove("Think",key)
        summary.status=reason
        print("[SSTCpp]",util.TableToJSON(summary))
    end
    hook.Add("Think",key,function()
        local measuring,finished,step=phase()
        if finished then return done("incomplete") end
        if not measuring then return end
        local ids={}
        for i=1,#fixtures do
            local f=fixtures[i]
            if not IsValid(f.entity) or f.entity:GetCreationID()~=f.serial then return done("identity") end
            ids[i*2-1]=f.entity:EntIndex()
            ids[i*2]=f.serial
        end
        local r,reason=SSTWorldProbe(ids,step)
        if not r then return done(reason or "api") end
        summary.n=r.n
        summary.fixtures=summary.fixtures+r.fixtures
        summary.active=summary.active+r.active
        summary.points=summary.points+r.points
        if r.file then
            summary.file=r.file
            summary.tested=r.tested
            summary.held=r.held
            summary.profile=r.profile
            summary.both=r.both
            return done("saved")
        end
    end)
end
