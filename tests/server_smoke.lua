-- Run only on a disposable, empty, LAN-only Sandbox dedicated server.
-- Copy to garrysmod/lua/autorun/server/zz_turbo_smoke.lua for one run.
if not SERVER or not game.IsDedicated() then return end
local id="TurboSmoke"
local function check()
    if not GetConVar("sv_lan"):GetBool() or game.SinglePlayer() or player.GetCount()~=0
        or engine.ActiveGamemode()~="sandbox" or not GetConVar("sv_hibernate_think"):GetBool() then return end
    local api,native=SRCDSTurbo,SRCDSTurboNative
    assert(api and native and api.version==native.version,"version mismatch")
    assert(native.stats().worker_count>=1,"test requires workers")
    local name="prop_physics"
    local baseline=ents.FindByClass(name)
    local n=#baseline
    baseline[1]=false
    assert(#ents.FindByClass(name)==n and ents.FindByClass(name)[1]~=false,"mutable alias")
    local ent=assert(ents.Create(name))
    ent:SetModel("models/props_c17/oildrum001.mdl")
    ent:SetPos(Vector(0,0,48))
    ent:Spawn()
    local function contains()
        for _,e in ipairs(ents.FindByClass(name)) do if e==ent then return true end end
        return false
    end
    local created=contains()
    ent:Remove()
    assert(created,"creation invisible in same tick")
    local bytes=string.rep("abc"..string.char(0),4096)
    local compressed=util.Compress(bytes)
    assert(util.Compress(bytes)==compressed and util.Decompress(compressed)==bytes,"binary cache")
    assert(not api.Spatial({0,1},{0,1,2,3},function() end),"invalid shape")
    assert(not api.Spatial({},{0,1,2,-1},function() end),"negative radius")
    local cancelled=0
    for _=1,16 do
        local job=assert(api.Checksum(bytes,function() cancelled=cancelled+1 end))
        assert(api.Cancel(job))
    end
    assert(not api.Checksum(bytes,function() end),"queue overflow")
    timer.Simple(.45,function()
        assert(cancelled==0 and native.stats().queue==0,"failed to drain")
        assert(not IsValid(ent) and #ents.FindByClass(name)==n,"removal invisible")
        local hits=0
        assert(api.Spatial({1,0,0,-1,0,0,4,0,0},{0,0,0,2,4,0,0,0},function(data,err)
            if not err and data[1]==2 and data[2]==1 and data[3]==1 and data[4]==3 then hits=hits+1 end
        end))
        assert(api.Checksum("123456789",function(v,err)
            if not err and v==3421780262 then hits=hits+1 end
        end))
        timer.Simple(.5,function()
            assert(hits==2,"failed worker callbacks")
            local s=native.stats()
            assert(s.completed==18 and s.queue==0 and s.dropped==1,"broken counters")
            local line="PASS " .. api.version .. " jobs=" .. s.completed .. " queue=" .. s.queue
            print("[SRCDS Turbo] " .. line)
            file.Write("srcds_turbo/smoke.txt",line)
        end)
    end)
end
hook.Add("InitPostEntity",id,function() timer.Simple(1,check) end)
