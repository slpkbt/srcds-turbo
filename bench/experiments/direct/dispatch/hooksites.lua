-- Optional, independent diagnostic. No registered callback is moved, copied or elided.
do
local active
local function matches(fn,suffix,first,last)
    if type(fn)~="function" then return false end
    local info=debug.getinfo(fn,"S")
    return info and info.what=="Lua" and info.linedefined==first and info.lastlinedefined==last
        and (info.source or ""):gsub("\\","/"):sub(-#suffix)==suffix
end

local function target(H,wrapper)
    local suffix="darkrp/gamemode/modules/chat/sv_chat.lua"
    if not matches(wrapper,suffix,130,156) then
        if engine and engine.ActiveGamemode and engine.ActiveGamemode()=="darkrp" then
            return nil,"darkrp_wrapper_missing"
        end
        return H,"Call"
    end
    if engine and engine.ActiveGamemode and engine.ActiveGamemode()~="darkrp" then
        return nil,"darkrp_wrong_mode"
    end
    if not getfenv or getfenv(wrapper)~=_G or rawget(_G,"hook")~=H then
        return nil,"darkrp_environment"
    end
    local source=file.Read("gamemodes/"..suffix,"GAME")
    if not source or util.SHA256(source)~="23a1a97df7d0fbe2349d34d05f0aec81acf97d0eda4e8e1a5c8b36679075b212" then
        return nil,"darkrp_revision"
    end
    local dependencies={}
    for i=1,8 do
        local name,val=debug.getupvalue(wrapper,i)
        if not name then break end
        if name~="GM" and name~="RP_PlayerChat" and name~="RP_ActualDoSay" then
            return nil,"darkrp_upvalues"
        end
        dependencies[name]=val
    end
    if type(dependencies.GM)~="table" or dependencies.GM~=GAMEMODE
        or not matches(dependencies.RP_PlayerChat,suffix,54,95)
        or not matches(dependencies.RP_ActualDoSay,suffix,97,116) then
        return nil,"darkrp_chat_chain"
    end
    return _G,"g_DarkRPOldHookCall"
end
function SSTHookSitesInstall()
    if active then return nil,"already_installed" end
    if not SERVER or CLIENT then return nil,"server_only" end
    if not debug or not debug.getinfo or not debug.getupvalue or not util or not util.SHA256
        or type(CompileString)~="function" then return nil,"missing_introspection" end
    local H=hook
    if type(H)~="table" then return nil,"missing_hook_table" end
    local wrapper=rawget(H,"Call")
    local owner,key=target(H,wrapper)
    if not owner then return nil,key end
    local original=rawget(owner,key)
    if type(original)~="function" then return nil,"missing_hook_call" end
    local info=debug.getinfo(original,"S")
    if not info or info.what~="Lua" or info.linedefined~=85 or info.lastlinedefined~=143
        or not (info.source or ""):gsub("\\","/"):match("includes/modules/hook%.lua$") then return nil,"hook_override" end
    local input=file.Read("lua/includes/modules/hook.lua","GAME")
    if not input or util.SHA256(input)~="26d94db03ad895b948e3ddab5d40660a2213afdf437e21eef613155a22771f51" then
        return nil,"hook_revision"
    end
    local vars={}
    for i=1,12 do
        local k,v=debug.getupvalue(original,i)
        if not k then break end
        if k~="Hooks" and k~="pairs" and k~="isstring" and k~="IsValid" then return nil,"unexpected_upvalue" end
        vars[k]=v
    end
    if type(vars.Hooks)~="table" or type(vars.pairs)~="function" or type(vars.isstring)~="function"
        or type(vars.IsValid)~="function" then return nil,"no_hook_upvalues" end
    if owner==_G then
        local get=rawget(H,"GetTable")
        if not matches(get,"includes/modules/hook.lua",19,21) then return nil,"darkrp_registry_override" end
        local name,registry=debug.getupvalue(get,1)
        if name~="Hooks" or registry~=vars.Hooks then return nil,"darkrp_registry_mismatch" end
    end
    if type(select)~="function" or debug.getinfo(select,"S").what~="C" then return nil,"select_override" end
    local lines={}
    for line in (input:gsub("\r\n","\n").."\n"):gmatch("(.-)\n") do lines[#lines+1]=line end
    local header=table.concat(lines,"\n",90,91)
    local iter=table.concat(lines,"\n",93,130)
    local tail=table.concat(lines,"\n",131,143)
    local parts={
        "local Hooks,pairs,isstring,IsValid,select=...\nreturn function(name,gm,...)\n",header,
        "\nlocal arity=select('#',...)\n"
    }
    -- The original generic loop remains reachable for arbitrary argument lists.
    -- The fast branch expands only the outgoing varargs inside the iterator.
    for n=0,4 do
        local args={}
        for j=1,n do args[j]="param"..j end
        local names=table.concat(args,",")
        local loop=iter
        if n==0 then loop=loop:gsub(",%s*%.%.%.","") end
        loop=loop:gsub("%.%.%.",names)
        parts[#parts+1]=(n==0 and "if " or "elseif ").."arity=="..n.." then\n"
        if n>0 then parts[#parts+1]="local "..names.."=...\n" end
        parts[#parts+1]=loop.."\n"
    end
    parts[#parts+1]="else\n"..iter.."\nend\n"..tail
    local loader=CompileString(table.concat(parts),"SSTLabHookArity",false)
    if type(loader)~="function" then return nil,"compile_failed" end
    local ok,call=pcall(loader,vars.Hooks,vars.pairs,vars.isstring,vars.IsValid,select)
    if not ok or type(call)~="function" then return nil,"load_failed" end
    if hook~=H or rawget(H,"Call")~=wrapper or rawget(owner,key)~=original then return nil,"concurrent_override" end
    rawset(owner,key,call)
    active=true
    local stats={mode="arity",target=key,installed=1,restored=0,conflicts=0}
    local done=false
    return function()
        if done then return false end
        done=true
        if rawget(owner,key)==call then rawset(owner,key,original) stats.restored=1
        else stats.conflicts=1 end
        active=false
        return true
    end,stats
end
end
