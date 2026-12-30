-- Capture public arguments at the final gamemode dispatch, then the completed move.
-- Separate from any timed comparison. Save float values with round-trip precision.
function SimCapture(ready,name,limit)
    local gm=GAMEMODE
    local old,own=gm.Move,rawget(gm,"Move")
    local key="SSTMotionCapture"
    local fields="tick id px py pz vx vy vz bx by bz forward side up pitch yaw roll maxSpeed clientMaxSpeed dt friction stopSpeed accelerate airAccelerate gravity surface gravityScale jumpPower grounded ducked jump oldJump unsupported mask oldMask groundId"
    local inputs={}
    local data={fields.." ox oy oz ex ey ez wx wy wz jx jy jz step groundAfter groundIdAfter outMask outOldMask outForward outSide outUp outMaxSpeed outClientMaxSpeed"}
    local count,missing,frame=0,0,0
    local friction,stop,accel,air,gravity=GetConVar("sv_friction"),GetConVar("sv_stopspeed"),
        GetConVar("sv_accelerate"),GetConVar("sv_airaccelerate"),GetConVar("sv_gravity")
    local function record(p,m,...)
        if frame>0 and frame<=limit and not (...) then
            local o,v,b,a=m:GetOrigin(),m:GetVelocity(),p:GetBaseVelocity(),m:GetMoveAngles()
            local f,u=m:GetButtons(),m:GetOldButtons()
            local g=p:OnGround()
            local entry={frame,p:EntIndex(),o.x,o.y,o.z,v.x,v.y,v.z,b.x,b.y,b.z,
                m:GetForwardSpeed(),m:GetSideSpeed(),m:GetUpSpeed(),a.p,a.y,a.r,
                m:GetMaxSpeed(),m:GetMaxClientSpeed(),engine.TickInterval()*p:GetLaggedMovementValue(),
                friction:GetFloat(),stop:GetFloat(),accel:GetFloat(),air:GetFloat(),gravity:GetFloat(),
                p:GetFriction(),p:GetGravity(),p:GetJumpPower(),g and 1 or 0,p:Crouching() and 1 or 0,
                bit.band(f,IN_JUMP)~=0 and 1 or 0,bit.band(u,IN_JUMP)~=0 and 1 or 0,
                (not p:Alive() or p:WaterLevel()>0 or p:GetMoveType()~=MOVETYPE_WALK or
                m:GetConstraintRadius()~=0 or p:InVehicle()) and 1 or 0,f,u,g and p:GetGroundEntity():EntIndex() or -1}
            if inputs[p] then missing=missing+1 end
            inputs[p]=entry
        end
        return ...
    end
    local function capture(self,p,m,...)return record(p,m,old(self,p,m,...)) end
    rawset(gm,"Move",capture)
    hook.Add("FinishMove",key,function(p,m)
        local item=inputs[p]
        if not item then return end
        inputs[p]=nil
        local o,v,w,j=m:GetOrigin(),m:GetVelocity(),m:GetFinalIdealVelocity(),m:GetFinalJumpVelocity()
        local g=p:OnGround()
        local tail={o.x,o.y,o.z,v.x,v.y,v.z,w.x,w.y,w.z,j.x,j.y,j.z,m:GetFinalStepHeight(),
            g and 1 or 0,g and p:GetGroundEntity():EntIndex() or -1,m:GetButtons(),m:GetOldButtons(),
            m:GetForwardSpeed(),m:GetSideSpeed(),m:GetUpSpeed(),m:GetMaxSpeed(),m:GetMaxClientSpeed()}
        for i=1,#tail do item[#item+1]=tail[i] end
        for i=1,#item do item[i]=string.format("%.9g",item[i]) end
        count=count+1
        data[count+1]=table.concat(item," ")
    end)
    hook.Add("Tick",key,function()
        if not ready() then return end
        frame=frame+1
        if frame==limit+1 then
            if gm.Move==capture then rawset(gm,"Move",own) end
            hook.Remove("Tick",key)
            hook.Remove("FinishMove",key)
            assert(not file.Exists(name,"DATA"))
            file.Write(name,table.concat(data,"\n").."\n")
            print("[Sim]",util.TableToJSON({count=count,lost=missing,pending=next(inputs)~=nil,bytes=file.Size(name,"DATA")}))
        end
    end)
end
