-- Prepend before any replacement. Run separately from performance trials.
if CLIENT then return end
local stockSphere = ents.FindInSphere

function SSTCheckNative(start, cfg, path, progress)
    local candidate = SSTNativeSphere
    local hookID = "SSTNativeCheck_" .. cfg.id
    local report = {queries=0, frames=0, set_mismatch=0, order_mismatch=0,
        invalid=0, errors=0, aliases=0, missing=0, extra=0, first="", max_ref=0,
        cases={}, created=0, removed=0, fixture_hits=0, reused_slot=false}
    local tasks, owned, seen = {}, {}, {}
    local stopped, step, held, token
    local function first(tag)
        if report.first == "" then report.first = tag end
    end
    local function problem(tag, message)
        first(tag)
        report.errors = report.errors + 1
        report.first_error = report.first_error or tostring(message):gsub("[\r\n]+"," "):sub(1,240)
    end
    local function remove(e)
        if IsValid(e) and owned[e] == e:GetCreationID() then
            e:Remove()
            report.removed = report.removed + 1
        end
        owned[e] = nil
    end
    local function finish(status)
        if stopped then return end
        stopped = true
        hook.Remove("Think", hookID)
        hook.Remove("ShutDown", hookID)
        for e in pairs(owned) do
            local ok, message = pcall(remove,e)
            if not ok then problem("cleanup",message) end
        end
        if not status then
            if report.errors > 0 then status = "error"
            elseif report.first ~= "" then status = "mismatch"
            else status = "ok" end
        end
        report.status = status
        local line = {}
        for key,value in pairs(report) do
            if key ~= "cases" then line[key] = value end
        end
        file.Write(path .. "native_check.json", util.TableToJSON(report))
        print("[NativeCheck]", util.TableToJSON(line))
    end
    if type(candidate) ~= "function" then
        problem("setup", "SSTNativeSphere is missing")
        finish("missing")
        return report
    end
    if type(stockSphere) ~= "function" or stockSphere == candidate then
        problem("setup", "reference missing or aliased")
        finish("error")
        return report
    end

    local function pack(...) return {n=select("#",...), ...} end
    -- GMod returns worldspawn in some large queries. IsValid(worldspawn)
    -- is false. Accept only the exact world entity as an exception.
    local world = game and game.GetWorld and game.GetWorld()
    local function live(e)
        return isentity(e) and (IsValid(e) or (world ~= nil and e == world))
    end
    local function valid(t)
        if type(t) ~= "table" or getmetatable(t) ~= nil then return false end
        local n, size = 0, #t
        for k,e in next,t do
            if type(k) ~= "number" or k < 1 or k > size or k % 1 ~= 0
                or not live(e) then return false end
            n = n + 1
        end
        return n == size
    end
    local function describe(e)
        if not live(e) then return false end
        return {index=e:EntIndex(), creation=e:GetCreationID(), class=e:GetClass(),
            solid=e:GetSolid(), flags=e:GetSolidFlags()}
    end
    local function compare(item, ref, got)
        local diff
        for i=1,math.max(#ref,#got) do
            if ref[i] ~= got[i] or ref[i]:GetCreationID() ~= got[i]:GetCreationID() then
                diff = i break
            end
        end
        if not diff then return end
        first(item.tag)
        item.index, item.expected, item.actual = diff, describe(ref[diff]), describe(got[diff])
        local delta = {}
        local function add(e, n)
            local id = e:EntIndex() .. "/" .. e:GetCreationID()
            delta[id] = (delta[id] or 0) + n
        end
        for _,e in ipairs(ref) do add(e,1) end
        for _,e in ipairs(got) do add(e,-1) end
        local missing, extra = 0, 0
        for _,n in pairs(delta) do
            if n > 0 then missing = missing + n else extra = extra - n end
        end
        item.missing, item.extra = missing, extra
        report.missing, report.extra = report.missing + missing, report.extra + extra
        local key = missing + extra > 0 and "set_mismatch" or "order_mismatch"
        item[key], report[key] = true, report[key] + 1
    end
    local function query(tag, point, radius, fixture)
        local item = {tag=tag, step=step, center={point.x,point.y,point.z}, radius=radius}
        report.queries = report.queries + 1
        report.cases[report.queries] = item
        local arg = Vector(point.x,point.y,point.z)
        local a = pack(pcall(stockSphere, Vector(point.x,point.y,point.z), radius))
        local b = pack(pcall(candidate, arg, radius))
        if not a[1] or not b[1] then
            item.reference_error = not a[1] and tostring(a[2]):sub(1,240) or nil
            item.native_error = not b[1] and tostring(b[2]):sub(1,240) or nil
            problem(tag, item.native_error or item.reference_error)
            return
        end
        local ref, got = a[2], b[2]
        if a.n ~= 2 or not valid(ref) then
            problem(tag, "invalid reference result")
            return
        end
        item.reference = #ref
        if ref[1] == world and world ~= nil then report.world_first = (report.world_first or 0)+1 end
        report.max_ref = math.max(report.max_ref,#ref)
        if fixture then
            item.fixture = false
            for _,e in ipairs(ref) do
                if fixture == e then
                    item.fixture = true
                    report.fixture_hits = report.fixture_hits + 1
                    break
                end
            end
        end
        if (type(got) == "table" and (rawequal(got,ref) or seen[got])) or (held and held[1] ~= token) then
            item.alias = true
            report.aliases = report.aliases + 1
            first(tag)
        end
        held = nil
        if b.n ~= 2 or not valid(got) or arg.x ~= point.x or arg.y ~= point.y or arg.z ~= point.z then
            item.invalid, item.returns = true, b.n-1
            report.invalid = report.invalid + 1
            first(tag)
            return
        end
        seen[got], item.native = true, #got
        compare(item,ref,got)
        return got
    end

    local function later(f) tasks[#tasks+1] = f end
    for i=1,16 do
        later(function()
            query("mixed_"..i, start + Vector(i*16,(step%11)*16,0), 512)
        end)
    end
    local negative = Vector(-1024.25,-777.125,-16.5)
    local radii = {-512,-1,-0.125,0,0.001,0.5,1,7.75,16,32,64,96,128,256,511.99,
        512,512.01,1024,2048,4096,8192,16384,65536}
    for i,r in ipairs(radii) do
        later(function()
            query("radius_"..i, i%2==0 and negative or start, r)
        end)
    end
    later(function() query("large_negative", negative, 65536) end)
    later(function() query("far_empty", Vector(-15360,-15360,-15360), 0.125) end)
    later(function()
        local got = query("caller_write",start,512)
        if got then
            held, token = got, {}
            held[1] = token
        end
        query("caller_requery",start,512)
    end)

    -- Only our own temporary entities are modified. Keep them above the bots.
    local base, actor, child, left, right, weld, oldIndex, oldSerial
    local function own(e)
        assert(IsValid(e),"fixture creation failed")
        owned[e] = e:GetCreationID()
        report.created = report.created + 1
        return e
    end
    local function spawn(kind,position)
        local e = own(ents.Create(kind))
        e:SetModel("models/props_c17/oildrum001.mdl")
        e:SetPos(position)
        e:Spawn()
        e:Activate()
        assert(IsValid(e),"fixture spawn failed")
        return e
    end
    local function box(pos)
        local e = spawn("prop_dynamic_override",pos)
        e:SetMoveType(MOVETYPE_NONE)
        e:SetSolid(SOLID_BBOX)
        e:SetCollisionBounds(Vector(-12,-4,-6),Vector(16,7,9))
        return e
    end
    later(function()
        for _,v in ipairs({Vector(0,0,288),Vector(0,0,448),Vector(384,0,256),
                Vector(-384,0,256),Vector(0,384,256),Vector(0,-384,256)}) do
            local p = start + v
            local tr = util.TraceHull({start=p,endpos=p,mask=MASK_SOLID,
                mins=Vector(-112,-112,-60), maxs=Vector(112,112,60)})
            if not tr.Hit and not tr.StartSolid and util.IsInWorld(p) then base = p break end
        end
        assert(base,"no free volume for fixtures")
        query("before_create",base,3)
        actor = box(base)
        query("after_create",base,3,actor)
    end)
    later(function()
        local p = base + Vector(72,0,0)
        actor:SetPos(p)
        query("moved_from",base,3,actor)
        query("moved_to",p,3,actor)
        actor:SetPos(base)
        query("moved_back",base,3,actor)
    end)
    later(function()
        actor:SetSolid(SOLID_NONE)
        query("none",base,1,actor)
        actor:SetSolid(SOLID_BBOX)
        actor:SetAngles(Angle(0,57,0))
        query("bbox_yaw",base+Vector(14,0,0),0.5,actor)
    end)
    for i,v in ipairs({Vector(16,0,0), Vector(3,4,0), Vector(2,3,6)}) do
        later(function()
            local _,hi = actor:GetCollisionBounds()
            local c = base + Vector(hi.x,i>1 and hi.y or 0,i>2 and hi.z or 0) + v
            query("outside_"..i,c,v:Length()-0.03125,actor)
            query("tangent_"..i,c,v:Length(),actor)
            query("inside_"..i,c,v:Length()+0.03125,actor)
        end)
    end
    later(function()
        actor:SetSolid(SOLID_OBB)
        actor:SetAngles(Angle(13,67,-11))
        actor:SetCollisionBounds(Vector(-26,-3,-7),Vector(25,4,8))
        local p = actor:LocalToWorld(Vector(24,0,0))
        query("rotated",p,0.125,actor)
        local flags = actor:GetSolidFlags()
        actor:SetSolidFlags(bit.bor(flags,FSOLID_FORCE_WORLD_ALIGNED))
        query("aligned",p,0.125,actor)
        actor:SetSolidFlags(bit.bor(flags,FSOLID_NOT_SOLID))
        query("not_solid",p,0.125,actor)
        actor:SetSolidFlags(flags)
    end)
    later(function()
        child = box(base + Vector(64,0,0))
        child:SetParent(actor)
        child:SetLocalPos(Vector(55,0,0))
        assert(child:GetParent()==actor,"parent not set")
        local p = child:GetPos()
        query("child",p,2,child)
        actor:SetAngles(Angle(0,180,0))
        actor:SetPos(base+Vector(0,32,0))
        assert(child:GetPos():DistToSqr(p)>1,"child did not move")
        query("parent_old",p,2,child)
        query("parent_new",child:GetPos(),2,child)
    end)
    later(function()
        child:SetParent(NULL)
        query("detached",child:GetPos(),3,child)
        remove(child)
        oldIndex, oldSerial = actor:EntIndex(), actor:GetCreationID()
        local p = actor:GetPos()
        remove(actor)
        query("remove_immediate",p,3)
    end)
    later(function()
        assert(not IsValid(actor),"old handle still valid")
        query("remove_next",base+Vector(0,32,0),3)
        local replacement = box(base)
        report.reused_slot = replacement:EntIndex()==oldIndex
        assert(replacement:GetCreationID()~=oldSerial,"creation ID reused")
        query("replacement",base,3,replacement)
        remove(replacement)
    end)
    later(function()
        left = spawn("prop_physics",base+Vector(-32,0,0))
        right = spawn("prop_physics",base+Vector(32,0,0))
        query("before_weld",base,88,left)
        weld = own(constraint.Weld(left,right,0,0,0,false,false))
        query("welded",base,88,right)
    end)
    later(function()
        assert(IsValid(weld),"weld missing")
        query("weld_next",left:GetPos(),1,left)
        remove(weld)
        query("unwelded",base,88,right)
        remove(left)
        remove(right)
    end)
    later(function()
        assert(not IsValid(left) and not IsValid(right),"physics fixture retained")
        assert(report.fixture_hits>0,"reference never observed a fixture")
        query("after_cleanup",base,88)
    end)

    hook.Add("ShutDown", hookID, function() finish("partial") end)
    hook.Add("Think", hookID, function()
        local current, done = progress()
        if done then finish("partial") return end
        if current < 8 or current == step then return end
        step = current
        report.frames = report.frames + 1
        local ok, message = pcall(tasks[report.frames])
        if not ok then
            problem("frame_"..report.frames,message)
            finish("error")
        elseif report.frames == #tasks then
            finish()
        end
    end)
    return report
end
