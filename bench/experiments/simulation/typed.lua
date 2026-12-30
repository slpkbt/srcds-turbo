require("sstcpp")
function SimTyped(ready)
    local direct=SSTCommandFields~=nil
    local failing={}
    local valid,bad,missing,ticks=0,0,0,0
    local function check(p,m)
        if ticks==0 then return end
        local r=(SSTCommandFields or SSTMoveProbe)(m)
        if not r then missing=missing+1 return end
        local a,b,c,d=m:GetOrigin(),m:GetVelocity(),m:GetAngles(),m:GetMoveAngles()
        local w,j=m:GetFinalIdealVelocity(),m:GetFinalJumpVelocity()
        local t={a.x,a.y,a.z,b.x,b.y,b.z,c.p,c.y,c.r,d.p,d.y,d.r,
            m:GetForwardSpeed(),m:GetSideSpeed(),m:GetUpSpeed(),m:GetMaxSpeed(),m:GetMaxClientSpeed(),
            m:GetButtons(),m:GetOldButtons(),m:GetConstraintRadius(),m:GetFinalStepHeight(),w.x,w.y,w.z,j.x,j.y,j.z}
        local ok=true
        for k=1,27 do
            if r[k]~=t[k] then
                ok=false
                local key="field"..k
                failing[key]=(failing[key] or 0)+1
            end
        end
        if ok then valid=valid+1 else bad=bad+1 end
    end
    hook.Add("Move","SimTyped",check)
    if not direct then hook.Add("FinishMove","SimTyped",check) end
    hook.Add("Tick","SimTyped",function()
        if not ready() then return end
        if ticks==0 and direct then assert(SSTZonesBegin()) end
        ticks=ticks+1
        if ticks>64 then
            for _,k in ipairs({"Move","FinishMove","Tick"})do hook.Remove(k,"SimTyped") end
            local report={valid=valid,bad=bad,missing=missing,counts=failing,direct=direct}
            if direct then report.window=SSTZonesEnd() end
            print("[Sim]",util.TableToJSON(report))
        end
    end)
end
