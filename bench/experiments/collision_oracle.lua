-- Run independently of speed trials. Compare collision-space variants against
-- the actual server, including order, attached entities and server-only objects.
if CLIENT then return end

function SSTCollisionOracle(origin, cfg, path, progress)
    local result = {samples = 0, variants = {}, capture_us=0, stock_us=0, world=0, networked=0}
    local name = "SSTCollisionOracle_" .. cfg.id
    local function compare(key, reference, actual, cpu)
        local row = result.variants[key]
        if not row then
            row = {n=0, cpu_us=0, different=0, set_mismatch=0, order_mismatch=0, extra={}, missing={}}
            result.variants[key] = row
        end
        row.n, row.cpu_us = row.n+1, row.cpu_us+cpu
        local delta, changed = {}, #reference ~= #actual
        for i,e in ipairs(reference) do
            delta[e] = (delta[e] or 0)+1
            if actual[i] ~= e then changed = true end
        end
        if not changed then return end
        row.different = row.different+1
        for _,e in ipairs(actual) do delta[e] = (delta[e] or 0)-1 end
        local wrong = false
        for e,count in pairs(delta) do
            if count ~= 0 then
                wrong = true
                local target = count > 0 and row.missing or row.extra
                local class = e:GetClass()
                target[class] = (target[class] or 0)+math.abs(count)
                if not row.first then
                    row.first = {class=class, index=e:EntIndex(), solid=e:GetSolid(),
                        flags=e:GetSolidFlags(), serverOnly=e:IsEFlagSet(EFL_SERVER_ONLY)}
                end
            end
        end
        if wrong then row.set_mismatch = row.set_mismatch+1
        else row.order_mismatch = row.order_mismatch+1 end
    end

    local function selectEntities(all, center, includeNone, networked, collision)
        local selected = {}
        for _,entity in ipairs(all) do
            if not networked or not entity:IsEFlagSet(EFL_SERVER_ONLY) then
                local solid = entity:GetSolid()
                local aligned = solid == SOLID_BBOX or (includeNone and solid == SOLID_NONE)
                    or bit.band(entity:GetSolidFlags(),FSOLID_FORCE_WORLD_ALIGNED) ~= 0
                local point = aligned and (center - entity:GetPos()) or entity:WorldToLocal(center)
                local lo, hi
                if collision then lo, hi = entity:GetCollisionBounds()
                else lo, hi = entity:OBBMins(), entity:OBBMaxs() end
                if util.IsBoxIntersectingSphere(lo, hi, point, 512) then
                    selected[#selected+1] = entity
                end
            end
        end
        return selected
    end

    -- Capture immutable *values* for a diagnostic batch on a single thread.
    -- Only the game thread holds or resolves entity references. Between two
    -- independent addon calls the live world can change without a Lua signal.
    local function capture()
        local entities, position, lo, hi, forward, left, up = {}, {}, {}, {}, {}, {}, {}
        local all = ents.GetAll()
        result.world = #all
        for _,entity in ipairs(all) do
            if not entity:IsEFlagSet(EFL_SERVER_ONLY) then
                local i = #entities + 1
                entities[i] = entity
                position[i] = entity:GetPos()
                lo[i],hi[i] = entity:GetCollisionBounds()
                local solid = entity:GetSolid()
                if solid ~= SOLID_BBOX and solid ~= SOLID_NONE
                    and bit.band(entity:GetSolidFlags(),FSOLID_FORCE_WORLD_ALIGNED) == 0 then
                    forward[i],left[i],up[i] = entity:GetForward(),-entity:GetRight(),entity:GetUp()
                end
            end
        end
        result.networked = #entities
        return function(center)
            local output = {}
            for i=1,#entities do
                local v = center - position[i]
                if forward[i] then v = Vector(v:Dot(forward[i]), v:Dot(left[i]), v:Dot(up[i])) end
                if util.IsBoxIntersectingSphere(lo[i],hi[i],v,512) then
                    output[#output+1] = entities[i]
                end
            end
            return output
        end
    end
    local function batch(step)
        local centers, answers = {}, {}
        for i=1,16 do centers[i] = origin + Vector(i*16,(step%11)*16,0) end
        local before = SSTBenchmarkSample()
        for i=1,16 do answers[i] = ents.FindInSphere(centers[i],512) end
        local middle = SSTBenchmarkSample()
        local find = capture()
        local after = SSTBenchmarkSample()
        result.stock_us = result.stock_us + (middle-before)*1e6
        result.capture_us = result.capture_us + (after-middle)*1e6
        for i=1,16 do
            local t = SSTBenchmarkSample()
            local actual = find(centers[i])
            compare("snapshot",answers[i],actual,(SSTBenchmarkSample()-t)*1e6)
            local start = SSTBenchmarkSample()
            local direct = selectEntities(ents.GetAll(),centers[i],true,true,true)
            compare("live_collision",answers[i],direct,(SSTBenchmarkSample()-start)*1e6)
        end
    end
    local function sample(step)
        batch(step)
        local c = origin + Vector((result.samples%16+1)*16,(step%11)*16,0)
        local all = ents.GetAll()
        local reference = ents.FindInSphere(c,512)
        local function variant(key, ...)
            local a = SSTBenchmarkSample()
            local actual = selectEntities(all,c,...)
            local elapsed = (SSTBenchmarkSample()-a)*1e6
            compare(key,reference,actual,elapsed)
        end
        variant("aligned",true,false,false)
        variant("bounds",true,false,true)
        variant("networked",true,true,false)
        variant("networked_bounds",true,true,true)
        variant("bbox",false,false,false)
        local t = SSTBenchmarkSample()
        local repeatList = ents.FindInSphere(c,512)
        compare("repeat_sphere",reference,repeatList,(SSTBenchmarkSample()-t)*1e6)
        result.samples = result.samples+1
    end
    local last
    hook.Add("Think",name,function()
        local step,done = progress()
        if not done and (step < 53 or last and step-last < 5) then return end
        last = step
        local ok,err = true,nil
        if not done then ok,err = pcall(sample,step) end
        if not ok or done or result.samples >= 44 then
            hook.Remove("Think",name)
            result.status = not ok and "error" or done and "partial" or "ok"
            if not ok then result.error=tostring(err) end
            local data = assert(util.TableToJSON(result))
            file.Write(path.."collision_oracle.json",data)
            print("[CollisionOracle]",data)
        end
    end)
end
