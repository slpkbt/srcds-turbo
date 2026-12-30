-- One-shot probe of the public movement contract and callback order.
function SimDiscover(ready)
    local names={"StartCommand","SetupMove","Move","FinishMove","PlayerTick","PlayerPostThink","PlayerPreThink","PlayerStepSoundTime","PlayerFootstep","CalcMainActivity","UpdateAnimation","PlayerShouldTaunt","PlayerUse","Think","PhysgunPickup","Tick","PostPlayerThink","PrePlayerThink"}
    local actor,frame,marks,seen=nil,0,{},{}
    local function report(label,data)print("[Sim]",label,util.TableToJSON(data)) end
    local function observe(k,...)
        local p,m=...
        if frame>0 and (p==actor or k=="Tick" or k=="Think") then
            if #marks<55 then marks[#marks+1]=k end
            if p==actor and k=="Move" and not seen.inputs then
                seen.inputs=true
                local function probe(obj,fields)
                    local t={}
                    for method in string.gmatch(fields,"[^ ]+") do
                        local fn=obj[method]
                        if fn then
                            local ok,v=pcall(fn,obj)
                            t[method]=ok and tostring(v) or "error"
                        else t[method]="missing" end
                    end
                    report("inputs",t)
                end
                probe(m,"GetOrigin GetVelocity GetMoveAngles GetAngles GetForwardSpeed GetUpSpeed GetSideSpeed GetMaxSpeed GetMaxClientSpeed GetClientMaxSpeed GetConstraintRadius GetButtons GetOldButtons GetFinalIdealVelocity GetFinalJumpVelocity GetFinalStepHeight")
                probe(p,"GetPos GetVelocity GetLocalVelocity GetBaseVelocity GetGravity GetFriction GetSurfaceFriction GetMoveType OnGround IsOnGround Crouching GetGroundEntity GetStepSize GetLaggedMovementValue GetJumpPower WaterLevel")
                local x={}
                for _,key in ipairs({"m_surfaceFriction","m_flFriction","m_flWaterJumpTime","m_flDucktime","m_vecBaseVelocity","m_flFallVelocity","m_bDucked","m_flLaggedMovementValue","m_flStamina","m_flGravity","m_flMaxspeed"}) do
                    x[key]=tostring((p:GetInternalVariable(key)))
                end
                report("fields",x)
                local cv={}
                for _,key in ipairs({"sv_friction","sv_accelerate","sv_gravity","sv_stopspeed","sv_airaccelerate","sv_maxspeed","sv_maxvelocity","sv_stepsize","sv_bounce"}) do
                    cv[key]=GetConVar(key) and GetConVar(key):GetFloat() or "missing"
                end
                report("convars",cv)
            end
        end
    end
    for _,name in ipairs(names) do
        hook.Add(name,"SimObserver",function(...) observe(name,...) end)
    end
    hook.Add("Tick","SimDiscover",function()
        if not ready() then return end
        actor=player.GetBots()[1]
        frame=frame+1
        if frame==4 then
            for _,name in ipairs(names) do hook.Remove(name,"SimObserver") end
            report("order",marks)
            hook.Remove("Tick","SimDiscover")
        end
    end)
end
