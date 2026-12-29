-- Server side of the one-client stability run. Use only a disposable LAN server.
if not SERVER or not game.IsDedicated() or not file.Exists("enable_sst_soak.txt", "DATA") then return end
local population, byPlayer, trail, fixtures = {}, {}, {}, {}
local origin, began, logAt, lastTick
local submitted, finished, errors, backlog = 0, 0, 0, 0
local peak, slow, stalls, huge = 0, 0, 0, 0
local metrics, movement = {}, {}
local totalTicks = 0

local function bridge(p,cmd)
    local i=byPlayer[p]
    if not i then return end
    local t=SysTime()-began
    local delta=origin-p:GetPos()
    local yaw=t*27+137*i
    if delta:Length2D()>1800 then yaw=delta:Angle().y end
    cmd:ClearButtons()
    cmd:ClearMovement()
    cmd:SetViewAngles(Angle(0,yaw,0))
    cmd:SetForwardMove(190)
    cmd:SetSideMove(60*math.sin(i+t))
    if (engine.TickCount()+i*13)%140==0 then cmd:SetButtons(IN_JUMP) end
end
hook.Add("StartCommand","SSTSoak",bridge)
local function testJob()
    local human=player.GetHumans()[1]
    if IsValid(human) and not human:Alive() then human:Spawn() end
    local snapshot, requests = {}, {}
    for i,b in ipairs(population) do
        if not IsValid(b) then errors=errors+1 return end
        if not b:Alive() then b:Spawn() end
        local v=b:GetPos()
        if trail[i] and v:DistToSqr(trail[i])>4 then movement[i]=true end
        trail[i]=v
        snapshot[#snapshot+1]=v.x
        snapshot[#snapshot+1]=v.y
        snapshot[#snapshot+1]=v.z
        requests[#requests+1]=v.x
        requests[#requests+1]=v.y
        requests[#requests+1]=v.z
        requests[#requests+1]=150
    end
    local id=SRCDSTurbo.Spatial(snapshot,requests,function(data,reason)
        if reason or not data or #data~=#population*2 then errors=errors+1 return end
        for j=1,#data,2 do if data[j]<1 or data[j+1]==0 then errors=errors+1 return end end
        finished=finished+1
    end)
    if id then submitted=submitted+1 else errors=errors+1 end
    local id2=SRCDSTurbo.Checksum("123456789",function(data,reason)
        if reason or data~=3421780262 then errors=errors+1 return end
        finished=finished+1
    end)
    if id2 then submitted=submitted+1 else errors=errors+1 end
    backlog=math.max(backlog,submitted-finished)
    for i,e in ipairs(fixtures) do
        if IsValid(e) then
            local b=e:GetPhysicsObject()
            if IsValid(b) then
                local delta=origin-e:GetPos()
                b:Wake()
                b:ApplyForceCenter((Vector(delta.x*.13,delta.y*.13,180)+VectorRand()*22)*b:GetMass()*66)
            end
        end
    end
end
local function saveReport()
    if not lastTick or #metrics==0 then return end
    local now=SysTime()
    local n=#metrics
    table.sort(metrics)
    local moved=0
    for i=1,#population do if movement[i] then moved=moved+1 end end
    local info={elapsed=now-began,n=n,hz=n/(now-logAt),p95=metrics[math.ceil(.95*n)],p99=metrics[math.ceil(.99*n)],
        max=peak,over50=slow,over100=stalls,over250=huge,moved=moved,bots=#player.GetBots(),humans=#player.GetHumans(),
        submitted=submitted,finished=finished,errors=errors,peak_outstanding=backlog,heap=collectgarbage("count"),ticks=totalTicks}
    local human=player.GetHumans()[1]
    if IsValid(human) then
        info.ping=human:Ping()
        info.loss=human:PacketLoss()
        info.alive=human:Alive()
    end
    local count=0
    for _,e in ipairs(fixtures) do if IsValid(e) then count=count+1 end end
    info.props=count
    local json=util.TableToJSON(info)
    file.Append("soak_sst.txt",json.."\n")
    print("[SOAK] "..json)
    peak,slow,stalls,huge=0,0,0,0
    metrics,movement={},{}
    logAt=now
    game.ConsoleCommand("stats\n")
end
hook.Add("Tick","SSTSoak",function()
    if not lastTick then return end
    local now=SysTime()
    local d=(now-lastTick)*1000
    lastTick=now
    totalTicks=totalTicks+1
    metrics[#metrics+1]=d
    peak=math.max(peak,d)
    if d>50 then slow=slow+1 end
    if d>100 then stalls=stalls+1 end
    if d>250 then huge=huge+1 end
    if now-logAt>=60 then saveReport() end
end)
hook.Add("PlayerDisconnected","SSTSoak",function(p)
    if p:IsBot() then return end
    saveReport()
    lastTick=nil
    timer.Remove("SoakWork")
end)
hook.Add("PlayerInitialSpawn","SSTSoak",function(p)
    if p:IsBot() or origin then return end
    timer.Simple(9,function()
        local lan = GetConVar("sv_lan")
        if not IsValid(p) or origin or not lan or not lan:GetBool() or
           engine.ActiveGamemode() ~= "sandbox" or game.GetMap() ~= "gm_flatgrass" or
           game.MaxPlayers() < 17 or player.GetCount() ~= 1 or not SRCDSTurbo or
           not SRCDSTurbo.Spatial or not SRCDSTurbo.Checksum then
            print("[SOAK] Need an isolated LAN server, Sandbox on gm_flatgrass, 17+ slots, Turbo and one client.")
            return
        end
        origin=p:GetPos()
        began=SysTime()
        file.Write("soak_sst.txt","")
        for i=1,16 do
            local b=player.CreateNextBot("Soak "..i)
            assert(IsValid(b))
            if not b:Alive() then b:Spawn() end
            population[i]=b
            byPlayer[b]=i
            b:SetPos(origin+Angle(0,i*22.5,0):Forward()*450+Vector(0,0,16))
        end
        for i=1,12 do
            local e=ents.Create("prop_physics")
            e:SetModel("models/props_c17/oildrum001.mdl")
            e:SetPos(origin+Angle(0,i*30,0):Forward()*750+Vector(0,0,70))
            e:Spawn()
            fixtures[i]=e
        end
        hook.Add("EntityTakeDamage","SSTSoak",function(e)
            for _,candidate in ipairs(fixtures) do if candidate==e then return true end end
        end)
        began=SysTime()
        logAt=began
        lastTick=began
        timer.Create("SoakWork",1,0,testJob)
    end)
end)
