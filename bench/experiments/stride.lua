-- Experimental local measurement, not an installed module. Install after InitPostEntity.
-- Uses only public Lua APIs. Skip modified gamemodes; preserve ordinary activity hook dispatch.
local function sourceMatches(fn,path,first,last)
    if type(fn)~="function" then return false end
    local info=debug.getinfo(fn,"S")
    return info and info.what=="Lua" and info.linedefined==first and info.lastlinedefined==last
        and (info.source or ""):gsub("\\","/"):sub(-#path)==path
end

function SSTLabStrideInstall(track)
    local gm=GAMEMODE
    if not gm or not debug or not debug.getinfo then return nil,"missing_introspection" end
    local content=file.Read("gamemodes/base/gamemode/animations.lua","GAME")
    if not content or not util.SHA256 or util.SHA256(content)~="816ac224ab2d56036f7cb4fc95ef0350da3252142d7ef436aada0e4b240c2e9d" then
        return nil,"animation_revision"
    end
    local playerMeta, entityMeta, vectorMeta=FindMetaTable("Player"),FindMetaTable("Entity"),FindMetaTable("Vector")
    if not playerMeta or not entityMeta or not vectorMeta then return nil,"missing_meta" end
    local index=playerMeta.__index
    if not sourceMatches(index,"includes/extensions/player.lua",11,35) then return nil,"player_index" end
    local refs={
        CalcMainActivity={305,330},HandlePlayerJumping={2,53},HandlePlayerDucking={55,69},
        HandlePlayerNoClipping={71,98},HandlePlayerVaulting={100,111},
        HandlePlayerSwimming={113,127},HandlePlayerLanding={129,137},HandlePlayerDriving={139,191}
    }
    for name,span in pairs(refs) do
        if not sourceMatches(gm[name],"base/gamemode/animations.lua",span[1],span[2]) then return nil,name end
    end
    local original, own=gm.CalcMainActivity, rawget(gm,"CalcMainActivity")
    local landing, flying, driving=gm.HandlePlayerLanding,gm.HandlePlayerNoClipping,gm.HandlePlayerDriving
    local vault, jump, swim, duck=gm.HandlePlayerVaulting,gm.HandlePlayerJumping,gm.HandlePlayerSwimming,gm.HandlePlayerDucking
    local function method(key)
        local p=playerMeta[key]
        if p~=nil then return p end
        return entityMeta[key]
    end
    local function isNative(fn)
        if type(fn)~="function" then return false end
        local info=debug.getinfo(fn,"S")
        return info and info.what=="C"
    end
    local tableOf=method("GetTable")
    local movement=method("GetMoveType")
    local grounded=method("IsOnGround")
    local onGround=method("OnGround")
    local vehicle=method("InVehicle")
    local flags=method("IsFlagSet")
    local water=method("WaterLevel")
    local sq, len=vectorMeta.LengthSqr,vectorMeta.Length2DSqr
    for _,key in ipairs({"GetTable","GetMoveType","IsOnGround","OnGround","InVehicle","IsFlagSet","WaterLevel"}) do
        if not isNative(method(key)) then return nil,"nonstandard_"..key end
    end
    if not isNative(sq) or not isNative(len) then return nil,"nonstandard_vector" end
    local now=CurTime
    if not isNative(now) then return nil,"nonstandard_time" end
    local observed={fast=0,air=0,fallback=0}
    local function fallback(...)
        if track then observed.fallback=observed.fallback+1 end
        return original(...)
    end
    local function standard(self)
        return self==gm and now==CurTime and self.HandlePlayerLanding==landing and self.HandlePlayerDriving==driving
            and self.HandlePlayerNoClipping==flying and self.HandlePlayerVaulting==vault
            and self.HandlePlayerJumping==jump and self.HandlePlayerSwimming==swim and self.HandlePlayerDucking==duck
            and playerMeta.__index==index and method("GetTable")==tableOf and method("GetMoveType")==movement
            and method("IsOnGround")==grounded and method("OnGround")==onGround and method("IsFlagSet")==flags
            and method("WaterLevel")==water and method("InVehicle")==vehicle
            and vectorMeta.Length2DSqr==len and vectorMeta.LengthSqr==sq
    end
    local function calculate(self,p,v)
        if not standard(self) or type(p)~="Player" or not isvector(v) then return fallback(self,p,v) end
        local state=tableOf(p)
        if not state or getmetatable(state)~=nil or state.m_bWasNoclipping
            or movement(p)==MOVETYPE_NOCLIP or vehicle(p) then return fallback(self,p,v) end
        local on=grounded(p)
        local speed=len(v)
        if on then
            if not state.m_bWasOnGround or state.m_bJumping or (grounded~=onGround and not onGround(p)) then
                return fallback(self,p,v)
            end
        else
            if not (sq(v)<1000000) or (grounded~=onGround and onGround(p)) then
                return fallback(self,p,v)
            end
            local level=water(p)
            if level>=2 then return fallback(self,p,v) end
            if state.m_bJumping then
                if state.m_bFirstJumpFrame or type(state.m_flJumpStartTime)~="number" then
                    return fallback(self,p,v)
                end
                -- A continuing jump does not reach the swimming handler.
                state.CalcIdeal,state.CalcSeqOverride=ACT_MP_JUMP,-1
                state.m_bWasNoclipping,state.m_bWasOnGround=false,false
                if track then observed.fast=observed.fast+1 observed.air=observed.air+1 end
                return ACT_MP_JUMP,-1
            elseif level<=0 then
                local since=state.m_fGroundTime
                if not since then
                    state.m_fGroundTime=now()
                elseif type(since)~="number" or speed<0.25 then
                    return fallback(self,p,v)
                end
            end
            if track then observed.air=observed.air+1 end
        end
        local moving=speed>0.25
        local activity
        if flags(p,FL_ANIMDUCKING) then
            activity=moving and ACT_MP_CROUCHWALK or ACT_MP_CROUCH_IDLE
        elseif speed>22500 then
            activity=ACT_MP_RUN
        else
            activity=moving and ACT_MP_WALK or ACT_MP_STAND_IDLE
        end
        state.CalcIdeal, state.CalcSeqOverride=activity,-1
        state.m_bInSwim, state.m_bWasNoclipping, state.m_bWasOnGround=false,false,on
        if track then observed.fast=observed.fast+1 end
        return activity,-1
    end
    rawset(gm,"CalcMainActivity",calculate)
    return function()
        if rawget(gm,"CalcMainActivity")==calculate then rawset(gm,"CalcMainActivity",own) end
    end,observed
end
