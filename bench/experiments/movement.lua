-- Disposable, server-only experiment. Test the probe and candidates in separate processes.
-- A probe measures inclusive thread CPU when SSTBenchmarkSample is available.
-- Modes: profile, use, setup, moves (all 3), both (all 3 and use).
local function moveCheck(fn,last,first,finish)
    if type(fn)~="function" then return false end
    local d=debug.getinfo(fn,"S")
    return d and d.what=="Lua" and d.linedefined==first and d.lastlinedefined==finish
        and (d.source or ""):gsub("\\","/"):sub(-#last)==last
end
local function moveRevision(path,sha)
    local src=file.Read(path,"GAME")
    if not src and path:sub(1,4)=="lua/" then src=file.Read(path:sub(5),"LUA") end
    return src and util.SHA256 and util.SHA256(src)==sha
end
local function native(fn)
    return type(fn)=="function" and debug.getinfo(fn,"S").what=="C"
end

function SSTLabMovementInstall(mode,track)
    local gm=GAMEMODE
    if not gm or not debug or not debug.getinfo then return nil,"introspection" end
    local profile=mode=="profile"
    local modifyUse=mode=="use" or mode=="both" or profile
    local modifyMove=mode=="setup" or mode=="moves" or mode=="both" or profile
    if not modifyUse and not modifyMove then return nil,"unknown mode" end
    local S="base/gamemode/shared.lua"
    local U="base/gamemode/player_shd.lua"
    local D="includes/modules/drive.lua"
    local M="includes/modules/player_manager.lua"
    local P,E=FindMetaTable("Player"),FindMetaTable("Entity")
    if not P or not E then return nil,"meta" end
    local owner=gm
    if not moveCheck(owner.SetupMove,S,179,184) and gm.Sandbox
      and moveCheck(gm.SetupMove,"base/sh_gamemode_functions.lua",1,6) then owner=gm.Sandbox end
    if modifyUse then
        if not moveCheck(gm.FindUseEntity,U,103,120) then return nil,"FindUseEntity" end
        if not moveRevision("gamemodes/"..U,"698b4ff032f3a5c826f498b224ea15ba54db29aed77aa985e9968cd7c7a840fa") then return nil,"use_revision" end
    end
    if modifyMove then
        if not moveRevision("gamemodes/"..S,"f7d469452574e8b0fe6debb25042d072696cf0cc3ad41192c3444418b33084bc") then return nil,"base_revision" end
        if not moveRevision("lua/"..D,"9409a1dea2c78cebb2eac4ff5a9feafd608d0758645aa3148bb0df5153ce30bb") then return nil,"drive_revision" end
        if not moveRevision("lua/"..M,"643eea174505419d57c37cb386e885f21cfdaec7ad920c1466bfdd14b3ebb992") then return nil,"class_revision" end
        if not moveCheck(owner.SetupMove,S,179,184) or not moveCheck(gm.Move,S,168,173)
            or not moveCheck(gm.FinishMove,S,189,194) then return nil,"modified_move" end
        if not moveCheck(drive.GetMethod,D,56,101) or not moveCheck(drive.StartMove,D,169,177)
          or not moveCheck(drive.Move,D,183,191) or not moveCheck(drive.FinishMove,D,196,209)
          or not moveCheck(player_manager.RunClass,M,374,384) then return nil,"modified_dispatch" end
    end
    local index=P.__index
    if not moveCheck(index,"includes/extensions/player.lua",11,35) then return nil,"player_index" end
    local function get(key)
        local fn=P[key]
        if fn~=nil then return fn end
        return E[key]
    end
    local shoot,aim,trace=get("GetShootPos"),get("GetAimVector"),util.TraceLine
    local driving,classID=get("IsDrivingEntity"),get("GetClassID")
    if not profile then
        if modifyUse and (not native(shoot) or not native(aim) or not native(trace)) then return nil,"use_native" end
        if modifyMove and (not native(driving) or not native(classID)) then return nil,"move_native" end
    end
    local changes,stats={}, {mode=mode,fast=0,fallback=0,used=0}
    local function patch(t,key,fn)
        changes[#changes+1]={t,key,rawget(t,key),fn}
        rawset(t,key,fn)
    end
    local function undo()
        for _,change in ipairs(changes) do
            if rawget(change[1],change[2])==change[4] then rawset(change[1],change[2],change[3]) end
        end
    end
    if profile then
        local cpu=system.IsLinux() and type(SSTBenchmarkSample)=="function" and SSTBenchmarkSample()>=0
        local clock=cpu and SSTBenchmarkSample or SysTime
        stats.clock=cpu and "thread_cpu" or "wall"
        local function observe(label,a,b)
            local row=stats[label]
            if not row then row={n=0,us=0,max_us=0} stats[label]=row end
            local d=(b-a)*1e6
            row.n=row.n+1
            row.us=row.us+d
            if d>row.max_us then row.max_us=d end
        end
        for i=1,4096 do local a=clock() local b=clock() observe("cost",a,b) end
        local setup=owner.SetupMove
        patch(owner,"SetupMove",function(self,p,m,c)
            stats.fast=stats.fast+1
            if stats.fast%17~=1 then return setup(self,p,m,c) end
            local a=clock()
            local busy=drive.StartMove(p,m,c)
            local b=clock()
            if busy then observe("drive",a,b) return true end
            local handled=player_manager.RunClass(p,"StartMove",m,c)
            local last=clock()
            observe("drive",a,b)
            observe("class",b,last)
            if handled then return true end
        end)
        patch(gm,"FindUseEntity",function(self,p,ent)
            stats.used=stats.used+1
            local a=clock()
            local ok=IsValid(ent)
            local b=clock()
            if ok then observe("valid",a,b) return ent end
            local start=p:GetShootPos()
            local c=clock()
            local pos=p:GetShootPos()
            local d=clock()
            local unit=p:GetAimVector()
            local e=clock()
            local args={start=start,endpos=pos+unit*72,filter=p}
            local f=clock()
            local candidate=util.TraceLine(args).Entity
            local g=clock()
            local success=IsValid(candidate)
            local h=clock()
            observe("valid",a,b)
            observe("firstpos",b,c)
            observe("secondpos",c,d)
            observe("aim",d,e)
            observe("form",e,f)
            observe("trace",f,g)
            observe("result",g,h)
            if success then return candidate end
            return ent
        end)
        return undo,stats
    end
    if modifyUse then
        local original=gm.FindUseEntity
        local output={}
        local args={output=output}
        local busy=false
        patch(gm,"FindUseEntity",function(self,p,ent)
            if busy or trace~=util.TraceLine or P.__index~=index or get("GetShootPos")~=shoot
               or get("GetAimVector")~=aim or type(p)~="Player" then return original(self,p,ent) end
            if IsValid(ent) then return ent end
            busy=true
            local pos=shoot(p)
            args.start=pos
            args.endpos=pos+aim(p)*72
            args.filter=p
            trace(args)
            local hit=output.Entity
            args.start,args.endpos,args.filter,output.Entity=nil,nil,nil,nil
            busy=false
            if track then stats.used=stats.used+1 end
            if IsValid(hit) then return hit end
            return ent
        end)
    end
    if modifyMove then
        local lookup,runClass=drive.GetMethod,player_manager.RunClass
        local function path(t,name,key)
            local stock=t[name]
            local move=drive[key]
            local setup=name=="SetupMove"
            patch(t,name,function(self,p,m,cmd)
                if P.__index~=index or drive.GetMethod~=lookup or drive[key]~=move or player_manager.RunClass~=runClass
                    or get("IsDrivingEntity")~=driving or get("GetClassID")~=classID or type(p)~="Player"
                    or driving(p) then
                    if track then stats.fallback=stats.fallback+1 end
                    if setup then return stock(self,p,m,cmd) end
                    return stock(self,p,m)
                end
                local id=classID(p)
                if id==0 then return end
                local class=p.m_CurrentPlayerClass
                if class and class.Player==p and class.ClassID==id and class.Func then
                    local fn=class[key]
                    if fn then
                        if track then stats.fast=stats.fast+1 end
                        local result
                        if setup then result=fn(class,m,cmd) else result=fn(class,m) end
                        if result then return true end
                        return
                    end
                end
                if track then stats.fallback=stats.fallback+1 end
                local result
                if setup then result=runClass(p,key,m,cmd) else result=runClass(p,key,m) end
                if result then return true end
            end)
        end
        path(owner,"SetupMove","StartMove")
        if mode~="setup" then
            path(gm,"Move","Move")
            path(gm,"FinishMove","FinishMove")
        end
    end
    return undo,stats
end
