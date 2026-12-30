-- Diagnostic server experiment. No engine state or animation result is cached.
-- Install from begin() after the gamemode initializes. Returns undo, stats.
local function animSource(fn, suffix, a, b)
    if type(fn) ~= "function" then return false end
    local src = debug.getinfo(fn,"S")
    return src and src.what == "Lua" and src.linedefined == a and src.lastlinedefined == b
        and (src.source or ""):gsub("\\","/"):sub(-#suffix) == suffix
end

local function animRevision(path, expected)
    local bytes = file.Read(path,"GAME")
    return bytes and util.SHA256(bytes) == expected
end

function SSTAnimationInstall(track)
    if not SERVER or CLIENT then return nil,"server_only" end
    if _HOLYLIB then return nil,"conflict" end
    local gm = GAMEMODE
    if not gm or not debug or not debug.getinfo or not util.SHA256 then return nil,"missing_introspection" end
    if not animRevision("gamemodes/base/gamemode/animations.lua",
            "816ac224ab2d56036f7cb4fc95ef0350da3252142d7ef436aada0e4b240c2e9d") then
        return nil,"animation_revision"
    end
    local pm,em = FindMetaTable("Player"),FindMetaTable("Entity")
    if not pm or not em then return nil,"missing_meta" end
    local index = pm.__index
    if not animSource(index,"includes/extensions/player.lua",11,35)
        or not animRevision("lua/includes/extensions/player.lua",
            "7caf1c5c7dbd87baa3c9271226b5cc220678c2133ea7eaf3cf9169767311ae15") then
        return nil,"player_index"
    end
    local update, ear = gm.UpdateAnimation, gm.GrabEarAnimation
    local base = "base/gamemode/animations.lua"
    if not animSource(update,base,197,252) then return nil,"UpdateAnimation" end
    local replaceEar = animSource(ear,base,258,280)
    local ownUpdate,ownEar = rawget(gm,"UpdateAnimation"),rawget(gm,"GrabEarAnimation")
    local enabled = true
    local stats = {updates=0,ear=0,vehicles=0,fallback=0,replace_ear=not not replaceEar}

    local function fallback(fn,...)
        if track then stats.fallback = stats.fallback+1 end
        return fn(...)
    end

    local function grab(self,p,state)
        if not enabled or self ~= gm or gm ~= GAMEMODE or CLIENT or _HOLYLIB
            or type(p) ~= "Player" or pm.__index ~= index then
            return fallback(ear,self,p,state)
        end
        if track then stats.ear = stats.ear+1 end
        if not state then
            local get = pm.GetTable
            if get == nil then get = em.GetTable end
            state = (get or p.GetTable)(p)
        end
        state.ChatGestureWeight = state.ChatGestureWeight or 0
        local taunt = pm.__index == index and pm.IsPlayingTaunt or p.IsPlayingTaunt
        if taunt(p) then return end
        local typing = pm.__index == index and pm.IsTyping or p.IsTyping
        local target = typing(p) and 1 or 0
        state.ChatGestureWeight = math.Approach(state.ChatGestureWeight,target,FrameTime()*5)
        if state.ChatGestureWeight > 0 then
            p:AnimRestartGesture(GESTURE_SLOT_VCD,ACT_GMOD_IN_CHAT,true)
            p:AnimSetGestureWeight(GESTURE_SLOT_VCD,state.ChatGestureWeight)
        end
    end

    local function poses(p)
        local seat = p:GetVehicle()
        local movement = seat:GetVelocity()
        local up = seat:GetUp()
        local incline = up:Dot(Vector(0,0,1))
        p:SetPoseParameter("vertical_velocity",(incline < 0 and incline or 0)+up:Dot(movement)*0.005)
        local steering = seat:GetPoseParameter("vehicle_steer")
        if seat:GetClass() == "prop_vehicle_prisoner_pod" then
            steering = 0.5
            p:SetPoseParameter("aim_yaw",math.NormalizeAngle(p:GetAimVector():Angle().y-seat:GetAngles().y-90))
        end
        p:SetPoseParameter("vehicle_steer",steering)
    end

    local function animate(self,p,v,maximum)
        if not enabled or self ~= gm or gm ~= GAMEMODE or CLIENT or _HOLYLIB
            or type(p) ~= "Player" or pm.__index ~= index then
            return fallback(update,self,p,v,maximum)
        end
        if track then stats.updates = stats.updates+1 end
        local speed = v:Length()
        local factor = 1
        if speed > 0.2 then factor = speed/maximum end
        local rate = math.min(factor,2)
        -- Read methods at their original call sites, since a callback may
        -- replace another method or even Player.__index within this update.
        local water = pm.__index == index and pm.WaterLevel
        if water == nil then water = em.WaterLevel end
        if (water or p.WaterLevel)(p) >= 2 then
            rate = math.max(rate,0.5)
        else
            local ground = pm.__index == index and pm.IsOnGround
            if ground == nil then ground = em.IsOnGround end
            if not (ground or p.IsOnGround)(p) and speed >= 1000 then rate = 0.1 end
        end
        local set = pm.__index == index and pm.SetPlaybackRate
        if set == nil then set = em.SetPlaybackRate end
        set = set or p.SetPlaybackRate
        set(p,rate)
        local vehicle = pm.__index == index and pm.InVehicle or p.InVehicle
        if vehicle(p) then
            if track then stats.vehicles = stats.vehicles+1 end
            poses(p)
        end
        -- Always dispatch the current callback with the original argument list.
        GAMEMODE:GrabEarAnimation(p)
    end

    if replaceEar then rawset(gm,"GrabEarAnimation",grab) end
    rawset(gm,"UpdateAnimation",animate)
    return function()
        enabled = false
        if rawget(gm,"UpdateAnimation") == animate then rawset(gm,"UpdateAnimation",ownUpdate) end
        if replaceEar and rawget(gm,"GrabEarAnimation") == grab then rawset(gm,"GrabEarAnimation",ownEar) end
    end,stats
end
