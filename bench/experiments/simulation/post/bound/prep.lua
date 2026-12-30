-- Isolated post-movement animation experiment. The engine's native PostThink
-- continues to run. The affected callbacks are server-side gamemode methods.
require("sstcpp")
do
local function source(fn,first,last)
    if type(fn)~="function" then return false end
    local d=debug.getinfo(fn,"S")
    return d and d.what=="Lua" and d.linedefined==first and d.lastlinedefined==last
        and (d.source or ""):gsub("\\","/"):match("base/gamemode/animations%.lua$")
end
local function seatPose(p)
    local seat=p:GetVehicle()
    local speed=seat:GetVelocity()
    local up=seat:GetUp()
    local tilt=up:Dot(Vector(0,0,1))
    p:SetPoseParameter("vertical_velocity",(tilt<0 and tilt or 0)+up:Dot(speed)*0.005)
    local steering=seat:GetPoseParameter("vehicle_steer")
    if seat:GetClass()=="prop_vehicle_prisoner_pod" then
        steering=0.5
        p:SetPoseParameter("aim_yaw",math.NormalizeAngle(p:GetAimVector():Angle().y-seat:GetAngles().y-90))
    end
    p:SetPoseParameter("vehicle_steer",steering)
end
function SSTInstallPost(mode,track)
    if not SERVER or CLIENT or _HOLYLIB then return nil,"realm" end
    local api,gm=SSTPost,GAMEMODE
    if not api or type(api.animate)~="function" or type(api.gesture)~="function"
        or type(api.rate)~="function" then return nil,"native" end
    if not gm or not debug or not debug.getinfo or not util.SHA256 then return nil,"introspection" end
    local text=file.Read("gamemodes/base/gamemode/animations.lua","GAME")
    if not text or util.SHA256(text)~="816ac224ab2d56036f7cb4fc95ef0350da3252142d7ef436aada0e4b240c2e9d" then
        return nil,"revision"
    end
    local update,ear=gm.UpdateAnimation,gm.GrabEarAnimation
    local oldUpdate,oldEar=rawget(gm,"UpdateAnimation"),rawget(gm,"GrabEarAnimation")
    local doUpdate,doEar=mode~="gesture",mode=="both" or mode=="gesture"
    if mode~="update" and mode~="both" and mode~="gesture" then return nil,"unknown" end
    if doUpdate and not source(update,197,252) then return nil,"update_override" end
    if doEar and not source(ear,258,280) then return nil,"gesture_override" end
    if not api.bind then return nil,"binding" end
    local enabled={true}
    local report={mode=mode,bound=true,restored=0}
    local animate,gesture=api.bind(enabled,gm,FindMetaTable("Player"),api,update,ear,seatPose)
    if not animate or not gesture then return nil,"native_init" end
    if doUpdate then rawset(gm,"UpdateAnimation",animate) end
    if doEar then rawset(gm,"GrabEarAnimation",gesture) end
    return function()
        enabled[1]=false
        if rawget(gm,"UpdateAnimation")==animate then
            rawset(gm,"UpdateAnimation",oldUpdate)
            report.restored=report.restored+1
        end
        if rawget(gm,"GrabEarAnimation")==gesture then
            rawset(gm,"GrabEarAnimation",oldEar)
            report.restored=report.restored+1
        end
    end,report
end
end
