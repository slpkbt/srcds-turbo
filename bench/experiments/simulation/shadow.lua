-- Leave engine movement authoritative. Compute the alternative on the main thread
-- with the same inputs, then compare the saved scalar results in FinishMove.
require("sstcpp")
function SimShadow(ready,limit,infer)
    local gm=GAMEMODE
    local old,own=gm.Move,rawget(gm,"Move")
    local key="SSTMotionCompare"
    local frame,correct,total,prior,full,seen=0,0,0,0,0,0
    local friction,stop,accel,air,gravity=GetConVar("sv_friction"),GetConVar("sv_stopspeed"),
        GetConVar("sv_accelerate"),GetConVar("sv_airaccelerate"),GetConVar("sv_gravity")
    local samples,owners={},{}
    local prime=infer>=15 and SSTPrime
    local options={collisiongroup=COLLISION_GROUP_PLAYER_MOVEMENT,output={}}
    local function reference(x,y,z,a,b,c,u,v,w,l,h,t)
        options.start,options.endpos=Vector(x,y,z),Vector(a,b,c)
        options.mins,options.maxs=Vector(u,v,w),Vector(l,h,t)
        local tr=util.TraceHull(options)
        local pt,n=tr.HitPos,tr.HitNormal
        local id=-1
        if tr.Hit or tr.StartSolid or tr.AllSolid then
            if tr.HitWorld then id=0 elseif IsValid(tr.Entity) then id=tr.Entity:EntIndex() else id=-2 end
        end
        return pt.x,pt.y,pt.z,n.x,n.y,n.z,tr.Fraction,id,tr.StartSolid and 1 or 0,tr.AllSolid and 1 or 0
    end
    local function record(p,m,...)
        if frame>0 and frame<=limit and not (...) then
            local o,v,b,a=m:GetOrigin(),m:GetVelocity(),p:GetBaseVelocity(),m:GetMoveAngles()
            local f,u=m:GetButtons(),m:GetOldButtons()
            local g=p:OnGround()
            local lo,hi
            if p:Crouching() then lo,hi=p:GetHullDuck() else lo,hi=p:GetHull() end
            if infer>=9 then
                samples[p:EntIndex()]={frame,p:EntIndex(),o.x,o.y,o.z,v.x,v.y,v.z,b.x,b.y,b.z,
                    g and p:GetGroundEntity():EntIndex() or -1,p:GetFriction(),f,u}
            end
            if prime and owners[p:EntIndex()]~=p then prime(p:EntIndex()) end
            total=total+1
            options.filter=p
            options.mask=infer>=3 and p.GetSolidMask and p:GetSolidMask() or MASK_PLAYERSOLID
            SSTPredict(p:EntIndex(),o.x,o.y,o.z,v.x,v.y,v.z,b.x,b.y,b.z,
                m:GetForwardSpeed(),m:GetSideSpeed(),m:GetUpSpeed(),a.p,a.y,a.r,
                m:GetMaxSpeed(),m:GetMaxClientSpeed(),engine.TickInterval()*p:GetLaggedMovementValue(),
                friction:GetFloat(),stop:GetFloat(),accel:GetFloat(),air:GetFloat(),gravity:GetFloat(),
                p:GetFriction(),p:GetGravity(),p:GetJumpPower(),g and 1 or 0,p:Crouching() and 1 or 0,
                bit.band(f,IN_JUMP)~=0 and 1 or 0,bit.band(u,IN_JUMP)~=0 and 1 or 0,
                (not p:Alive() or p:WaterLevel()>0 or p:GetMoveType()~=MOVETYPE_WALK or
                m:GetConstraintRadius()~=0 or p:InVehicle()) and 1 or 0,f,u,g and p:GetGroundEntity():EntIndex() or -1,
                lo.x,lo.y,lo.z,hi.x,hi.y,hi.z,p:GetStepSize(),0,infer,options.mask,reference)
            options.filter=nil
        end
        return ...
    end
    local function capture(self,p,m,...)return record(p,m,old(self,p,m,...)) end
    rawset(gm,"Move",capture)
    hook.Add("FinishMove",key,function(p,m)
        if prime then owners[p:EntIndex()]=p end
        if frame==0 then
            if prime then
                local o=m:GetOrigin()
                prime(p:EntIndex(),o.x,o.y,o.z)
            end
            return
        end
        local o,v,w,j=m:GetOrigin(),m:GetVelocity(),m:GetFinalIdealVelocity(),m:GetFinalJumpVelocity()
        local g=p:OnGround()
        local match,prediction=SSTCompare(p:EntIndex(),o.x,o.y,o.z,v.x,v.y,v.z,w.x,w.y,w.z,j.x,j.y,j.z,m:GetFinalStepHeight(),
            g and 1 or 0,g and p:GetGroundEntity():EntIndex() or -1,m:GetButtons(),m:GetOldButtons(),
            m:GetForwardSpeed(),m:GetSideSpeed(),m:GetUpSpeed(),m:GetMaxSpeed(),m:GetMaxClientSpeed())
        if match then
            correct=correct+1
        elseif prediction and samples[p:EntIndex()] then
            local r={o.x,o.y,o.z,v.x,v.y,v.z,w.x,w.y,w.z,j.x,j.y,j.z,m:GetFinalStepHeight(),
                g and 1 or 0,g and p:GetGroundEntity():EntIndex() or -1}
            local diff={}
            for i=1,#r do
                if prediction[i]~=r[i] then diff[#diff+1]={i,prediction[i],r[i]} end
            end
            print("[Mover]",util.TableToJSON({samples[p:EntIndex()],prediction.contacts,prediction.solid,
                prediction.dynamic,diff}))
        end
    end)
    hook.Add("Tick",key,function()
        if not ready() then return end
        if frame>0 and total>seen and correct-prior==total-seen then full=full+1 end
        prior,seen=correct,total
        frame=frame+1
        if frame==limit+1 then
            if gm.Move==capture then rawset(gm,"Move",own) end
            hook.Remove("Tick",key)
            hook.Remove("FinishMove",key)
            local stats=SSTTotals()
            stats.frames=limit
            stats.full=full
            stats.seen=total
            stats.infer=infer
            print("[Sim]",util.TableToJSON(stats))
        end
    end)
end
