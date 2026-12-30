-- Extra workloads for the private, disposable server runner only.
-- The runner prepends this file to scenario.lua only for these scenes.
local function makeExtended(cfg, abort, start, bots, props)
    local scene = cfg.scene
    local physics = scene == "heavy" or scene == "quiet" or scene == "weld"
    local phase, c = 0, {}
    local owned, welds, actors, moved, trail = {}, {}, {}, {}, {}
    local ammo, batch, pending, inventory = nil, {}, false, {}
    local function reset()
        phase, moved, trail, inventory = 0, {}, {}, {}
        c = {steps = 0, impulses = 0, awake_sum = 0, awake_peak = 0, asleep_min = #props,
             npc_orders = 0, npc_moved = 0, attacks = 0, bullet_callbacks = 0, bullet_hits = 0,
             bot_hits = 0, created = 0, removed = 0, cleanups = 0, cleanup_done = 0,
             glua_batches = 0, query_matches = 0, serialized_bytes = 0, compressed_bytes = 0,
             messages = 0, recipients = 0, net_bytes = 0, price_checks = 0, offers = 0,
             equip_requests = 0, equips = 0, inventory_items = 0, job_checks = 0}
    end
    reset()

    -- The grid extends away from the bot spawns. Trace to the terrain even if
    -- the player start is on an elevated structure. Acquire the points first.
    local function grid(n, spacing)
        local pts, width = {}, 40
        local offset = scene == "quiet" and cfg.map == "gm_flatgrass" and 4096 or 1350
        for i = 0, width * width - 1 do
            local at = start + Vector(offset + (i % width) * spacing, (math.floor(i / width) - 20) * spacing, 0)
            local tr = util.TraceHull({
                start = at + Vector(0, 0, 192), endpos = at - Vector(0, 0, 4096),
                mins = Vector(-21, -21, 0), maxs = Vector(21, 21, 82), mask = MASK_PLAYERSOLID
            })
            if tr.HitWorld and tr.Hit and not tr.StartSolid and tr.HitNormal.z > 0.95 then
                pts[#pts + 1] = tr.HitPos + Vector(0, 0, 4)
                if #pts == n then return pts end
            end
        end
    end

    if physics or scene == "npc" then
        local need = physics and cfg.props or cfg.npcs
        local pts = grid(need, physics and 55 or 102)
        if not pts then return abort("insufficient_floor_space") end
        if physics then
            -- Protect only the fixture drums from breaking, as in 'mixed'.
            hook.Add("EntityTakeDamage", "SSTExtended", function(e)
                if owned[e] and owned[e] == e:GetCreationID() then return true end
            end)
        end
        for i, pos in ipairs(pts) do
            local e = ents.Create(physics and "prop_physics" or "npc_citizen")
            if not IsValid(e) then return abort("entity_creation_failed") end
            if physics then
                e:SetModel("models/props_c17/oildrum001.mdl")
                e:SetPos(pos + Vector(0, 0, 36))
            else
                e:SetModel("models/Humans/Group01/male_04.mdl")
                e:SetPos(pos)
            end
            e:Spawn()
            e:Activate()
            if not IsValid(e) then return abort("entity_spawn_failed") end
            owned[e] = e:GetCreationID()
            if physics then
                local body = e:GetPhysicsObject()
                if not IsValid(body) or not body:IsMotionEnabled() then return abort("invalid_body") end
                props[i] = {entity = e, serial = owned[e], body = body}
                if scene == "weld" and i % 2 == 0 then
                    local link = constraint.Weld(props[i - 1].entity, e, 0, 0, 0, false, false)
                    if not IsValid(link) then return abort("weld_failed") end
                    welds[#welds + 1] = {entity = link, serial = link:GetCreationID()}
                end
            else
                actors[i] = {entity = e, home = pos}
            end
        end
    elseif scene == "cleanup" or scene == "churn" then
        -- Count actual engine removal events rather than calls to Remove.
        hook.Add("EntityRemoved", "SSTExtendedRemoved", function(e)
            if owned[e] and owned[e] == e:GetCreationID() then
                owned[e] = nil
                c.removed = c.removed + 1
            end
        end)
        if scene == "cleanup" then
            hook.Add("PostCleanupMap", "SSTExtendedClean", function()
                if pending then
                    c.cleanup_done = c.cleanup_done + 1
                    pending = false
                end
            end)
        end
    elseif scene == "rp" then
        ammo = GAMEMODE.AmmoTypes and GAMEMODE.AmmoTypes[1]
        if not DarkRP or not DarkRP.hooks or not ammo then return abort("missing_rp_catalog") end
    elseif scene == "net" then
        util.AddNetworkString("SSTLocalRoster")
    end

    local function physicsStep()
        local awake = 0
        for i, f in ipairs(props) do
            local b = f.body
            if not IsValid(f.entity) or f.entity:GetCreationID() ~= f.serial or
               not IsValid(b) or not b:IsMotionEnabled() then return abort("body_lost") end
            local k = scene == "weld" and math.ceil(i / 2) or i
            local age = phase + 17 * k + cfg.seed
            if scene ~= "quiet" and age % 37 == 0 then
                -- Adjacent drums receive opposite horizontal impulses. Both
                -- members of a welded pair move together. Collisions stay on.
                local sign = (k + math.floor(age / 37)) % 2 == 0 and 1 or -1
                b:Wake()
                b:SetVelocity(Vector(sign * 54, 0, 140))
                c.impulses = c.impulses + 1
            end
            if not b:IsAsleep() then awake = awake + 1 end
        end
        for _, link in ipairs(welds) do
            if not IsValid(link.entity) or link.entity:GetCreationID() ~= link.serial then
                return abort("weld_lost")
            end
        end
        c.awake_sum, c.awake_peak = c.awake_sum + awake, math.max(c.awake_peak, awake)
        c.asleep_min = math.min(c.asleep_min, #props - awake)
        return awake
    end

    local function npcStep()
        for i, actor in ipairs(actors) do
            local npc = actor.entity
            if not IsValid(npc) or npc:GetCreationID() ~= owned[npc] or npc:Health() <= 0 then
                return abort("npc_lost")
            end
            local age = phase + cfg.seed + i * 11
            if age % 51 == 0 then
                local dir = math.floor(age / 51) % 2 == 0 and 1 or -1
                npc:SetLastPosition(actor.home + Vector(0, dir * 65, 0))
                npc:SetSchedule(SCHED_FORCED_GO_RUN)
                c.npc_orders = c.npc_orders + 1
            end
            if phase % 10 == 1 then
                local pos = npc:GetPos()
                if trail[i] and not moved[i] and trail[i]:DistToSqr(pos) >= 16 then
                    moved[i], c.npc_moved = true, c.npc_moved + 1
                end
                trail[i] = pos
            end
        end
    end

    local function hit(_, tr)
        c.bullet_callbacks = c.bullet_callbacks + 1
        if tr.Hit then c.bullet_hits = c.bullet_hits + 1 end
        if IsValid(tr.Entity) and tr.Entity:IsPlayer() and tr.Entity:IsBot() then c.bot_hits = c.bot_hits + 1 end
    end
    local function combatStep()
        for i, shooter in ipairs(bots) do
            if (phase + cfg.seed + 5 * i) % 23 == 0 then
                local other = bots[(i % #bots) + 1]
                if not IsValid(shooter) or not shooter:IsBot() or not IsValid(other) or not other:IsBot()
                    then return abort("bot_lost") end
                if shooter:Alive() and other:Alive() then
                    local src = shooter:GetShootPos()
                    shooter:FireBullets({Src = src, Dir = (other:WorldSpaceCenter() - src):GetNormalized(),
                        Damage = 1, Force = 1, Num = 1, Callback = hit})
                    c.attacks = c.attacks + 1
                end
            end
        end
    end

    local function spawnBatch(n)
        for i = 1, n do
            local e = ents.Create("prop_dynamic_override")
            if not IsValid(e) then return abort("batch_creation_failed") end
            e:SetModel("models/props_c17/oildrum001.mdl")
            e:SetPos(start + Vector(256 + (i % 16) * 56, math.floor(i / 16) * 56, 128))
            e:Spawn()
            if not IsValid(e) then return abort("batch_spawn_failed") end
            owned[e], batch[i] = e:GetCreationID(), e
            c.created = c.created + 1
        end
    end
    local function lifecycleStep(remaining)
        local t = (phase - 1) % (scene == "cleanup" and 151 or 8)
        if t == 0 and remaining >= 0.5 then
            if pending or next(owned) then return abort("batch_retained") end
            spawnBatch(cfg.work)
        elseif t == 3 and #batch > 0 then
            for _, e in ipairs(batch) do
                if not IsValid(e) or e:GetCreationID() ~= owned[e] then return abort("batch_lost") end
                if scene == "churn" then e:Remove() end
            end
            if scene == "cleanup" then
                pending = true
                c.cleanups = c.cleanups + 1
                game.CleanUpMap(false)
            end
            batch = {}
        end
    end

    local function luaStep()
        -- Independent proximity subscriptions and a changing public scoreboard.
        -- Query contents vary with world state. Record the work and result sizes.
        local n = #ents.GetAll()
        for i = 1, cfg.work do
            local centre = start + Vector((i * 53 + cfg.seed) % 840 - 420, (phase + i * 11) % 640 - 320, 0)
            n = n + #ents.FindInSphere(centre, 480) + #ents.FindByClass("prop_physics") + #player.GetAll()
        end
        c.glua_batches, c.query_matches = c.glua_batches + cfg.work, c.query_matches + n
        if phase % 15 == 1 then
            local roster = {}
            for i, p in ipairs(bots) do
                roster[i] = {p:Team(), p:Health(), p:Armor(), p:Frags(), p:Deaths(), p:Alive()}
            end
            local payload = util.TableToJSON({phase, roster})
            local compressed = util.Compress(payload)
            if not compressed or util.Decompress(compressed) ~= payload then return abort("codec_mismatch") end
            c.serialized_bytes = c.serialized_bytes + #payload
            c.compressed_bytes = c.compressed_bytes + #compressed
        end
    end

    local function netStep()
        -- Only the bot recipients are addressed. These are serializer counters,
        -- not packet throughput or evidence of remote-client capacity.
        for j = 1, cfg.work do
            local recipients = {}
            local owner = bots[(phase + j + cfg.seed) % #bots + 1]
            local origin = owner:GetPos()
            net.Start("SSTLocalRoster", true)
            net.WriteUInt(phase % 65536, 16)
            net.WriteUInt(#bots, 8)
            for _, p in ipairs(bots) do
                local pos = p:GetPos()
                net.WriteEntity(p)
                net.WriteVector(pos)
                net.WriteInt(p:Health(), 16)
                if origin:DistToSqr(pos) <= 900 * 900 then recipients[#recipients + 1] = p end
            end
            c.net_bytes = c.net_bytes + net.BytesWritten()
            net.Send(recipients)
            c.messages, c.recipients = c.messages + 1, c.recipients + #recipients
        end
    end

    local function rpStep()
        for i, p in ipairs(bots) do
            if not IsValid(p) or not p:IsBot() then return abort("bot_lost") end
            local age = phase + cfg.seed + 13 * i
            if age % 37 == 0 then
                local canBuy = hook.Call("canBuyAmmo", DarkRP.hooks, p, ammo)
                local wallet = p:getDarkRPVar("money")
                local job = p:getDarkRPVar("job")
                local amount = age % 500 + 1
                if type(wallet) ~= "number" or type(job) ~= "string" or #job == 0 or
                   p:canAfford(amount) ~= (wallet >= amount) then return abort("invalid_rp_state") end
                c.price_checks = c.price_checks + 1
                if canBuy then c.offers = c.offers + 1 end
                -- Run the ordinary job change permission check. No assignment,
                -- purchase, paycheck manipulation or chat message follows.
                gamemode.Call("canChangeJob", p, "Shop Assistant")
                c.job_checks = c.job_checks + 1
            end
            if inventory[i] then
                if p:GetActiveWeapon() == inventory[i] then c.equips = c.equips + 1 end
                inventory[i] = nil
            end
            if age % 73 == 0 and p:Alive() then
                local weapons, current = p:GetWeapons(), p:GetActiveWeapon()
                c.inventory_items = c.inventory_items + #weapons
                for _, weapon in ipairs(weapons) do
                    if IsValid(weapon) and weapon ~= current then
                        p:SelectWeapon(weapon:GetClass())
                        inventory[i] = weapon
                        c.equip_requests = c.equip_requests + 1
                        break
                    end
                end
            end
        end
    end

    local api = {}
    function api.start()
        if pending or next(batch) or c.created ~= c.removed then return abort("unfinished_warmup") end
        reset()
    end
    function api.step(remaining)
        phase, c.steps = phase + 1, c.steps + 1
        local before, awake = SysTime(), 0
        if physics then awake = physicsStep()
        elseif scene == "npc" then npcStep()
        elseif scene == "combat" then combatStep()
        elseif scene == "churn" or scene == "cleanup" then lifecycleStep(remaining)
        elseif scene == "glua" then luaStep()
        elseif scene == "net" then netStep()
        elseif scene == "rp" then rpStep()
        else return abort("unknown_scene") end
        return awake, (SysTime() - before) * 1000
    end
    function api.save(info)
        info.extended = c
        info.extended.npcs, info.extended.welds, info.extended.batch_size = #actors, #welds, cfg.work
        info.awake_peak = c.awake_peak
        info.lua_work_sum = c.query_matches
    end
    return api
end
