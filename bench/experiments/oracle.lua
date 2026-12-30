-- Diagnostic-only. Add after local start=origin() inside begin():
-- SSTLabOracle(start,bots,props,cfg,path,function() return step,finished end)
-- No writes to engine state. Output in <path>oracle.json and one [Oracle] console line.
-- A sample covers all 16 query centres of the Mixed loop plus one rotating full-world check.
if CLIENT then return end
function SSTLabOracle(start,bots,props,cfg,path,progress,samples,stride)
    samples,stride=samples or 44,stride or 5
    local name="SSTOracle_"..cfg.id
    assert(hook.GetTable().Think==nil or hook.GetTable().Think[name]==nil,"duplicate oracle")
    local cpu=system.IsLinux() and type(SSTBenchmarkSample)=="function" and SSTBenchmarkSample()>=0
    local clock=cpu and SSTBenchmarkSample or SysTime
    local timings,variants={},{}
    local result={clock=cpu and "thread_cpu" or "wall",times=timings,variants=variants,
        samples=0,queries=0,bots=cfg.bots,props=cfg.props,radius=512,skipped=0}
    local function timed(key,a,b)
        local item=timings[key]
        if not item then item={us=0,n=0,max_us=0} timings[key]=item end
        local d=(b-a)*1e6
        item.us=item.us+d
        item.n=item.n+1
        if d>item.max_us then item.max_us=d end
    end
    for n=1,512 do local a=clock() local b=clock() timed("clock",a,b) end
    local function finish(status)
        hook.Remove("Think",name)
        result.status=status
        for key,t in pairs(timings) do t.mean_us=t.us/t.n end
        local json=assert(util.TableToJSON(result))
        file.Write(path.."oracle.json",json)
        print("[Oracle]",json)
        return nil
    end
    local function countClass(t,e)
        local key=IsValid(e) and e:GetClass() or "invalid"
        t[key]=(t[key] or 0)+1
    end
    -- Compare complete entity references (not EntIndex), including multiplicity.
    -- Report order only on equal sets. Count sequence separately for all queries.
    local function compare(key,ref,other,rank,step,id)
        local item=variants[key]
        if not item then
            item={n=0,ref=0,other=0,set_mismatch=0,order_mismatch=0,sequence_mismatch=0,
                sorted_mismatch=0,extra=0,missing=0,extra_class={},missing_class={}}
            variants[key]=item
        end
        item.n=item.n+1
        item.ref=item.ref+#ref
        item.other=item.other+#other
        local delta,disorder={},false
        for i,e in ipairs(ref) do delta[e]=(delta[e] or 0)+1 end
        for i,e in ipairs(other) do
            delta[e]=(delta[e] or 0)-1
            if ref[i]~=e then disorder=true end
        end
        local same=true
        for e,n in pairs(delta) do
            if n>0 then
                same=false
                item.missing=item.missing+n
                countClass(item.missing_class,e)
            elseif n<0 then
                same=false
                item.extra=item.extra-n
                countClass(item.extra_class,e)
            end
        end
        if not same or disorder then
            item.sequence_mismatch=item.sequence_mismatch+1
            if not item.first then item.first={step=step,centre=id,ref=#ref,other=#other} end
            if same then item.order_mismatch=item.order_mismatch+1
            else item.set_mismatch=item.set_mismatch+1 end
        end
        if same then
            local prev=0
            for _,e in ipairs(ref) do
                local k=rank[e]
                if not k or prev>k then item.sorted_mismatch=item.sorted_mismatch+1 break end
                prev=k
            end
        end
    end
    local function positions(set,out)
        local n=0
        for i=1,#set do
            local p=set[i]:GetPos()
            out[n+1],out[n+2],out[n+3]=p.x,p.y,p.z
            n=n+3
        end
        return n
    end
    local function snapshot(set,out)
        local n=0
        for i=1,#set do
            local e=set[i]
            local p,a,l,h=e:GetPos(),e:GetAngles(),e:OBBMins(),e:OBBMaxs()
            out[n+1],out[n+2]=e:EntIndex(),e:GetCreationID()
            out[n+3],out[n+4],out[n+5]=p.x,p.y,p.z
            out[n+6],out[n+7],out[n+8]=a.p,a.y,a.r
            out[n+9],out[n+10],out[n+11]=l.x,l.y,l.z
            out[n+12],out[n+13],out[n+14]=h.x,h.y,h.z
            n=n+14
        end
        return n
    end
    local function filtered(set,c,mode)
        local out={}
        for i=1,#set do
            local e=set[i]
            local low,high,point
            if mode==1 then
                low,high=e:WorldSpaceAABB()
                point=c
            elseif mode==2 then
                local p=e:GetPos()
                low,high=p+e:OBBMins(),p+e:OBBMaxs()
                point=c
            else
                low,high=e:OBBMins(),e:OBBMaxs()
                point=e:WorldToLocal(c)
            end
            if util.IsBoxIntersectingSphere(low,high,point,512) then out[#out+1]=e end
        end
        return out
    end
    local fixtures,xyz,obb,worldData={},{},{},{}
    local ext=Vector(512,512,512)
    local function sample(step)
        for i,p in ipairs(bots) do
            if not IsValid(p) then result.skipped=result.skipped+1 return end
            fixtures[i]=p
        end
        for i,prop in ipairs(props) do
            if not IsValid(prop.entity) or prop.entity:GetCreationID()~=prop.serial then result.skipped=result.skipped+1 return end
            fixtures[#bots+i]=prop.entity
        end
        result.samples=result.samples+1
        local a=clock()
        local npos=positions(fixtures,xyz)
        local b=clock()
        local nobb=snapshot(fixtures,obb)
        local d=clock()
        local encoded=util.TableToJSON(obb)
        local f=clock()
        local all=ents.GetAll()
        local g=clock()
        local nworld=snapshot(all,worldData)
        local h=clock()
        timed("fixture_pos",a,b)
        timed("fixture_obb",b,d)
        timed("fixture_obb_json",d,f)
        timed("getall",f,g)
        timed("world_obb",g,h)
        result.fixture_count=#fixtures
        result.world_count=#all
        result.pos_numbers,result.obb_numbers,result.world_numbers=npos,nobb,nworld
        result.json_bytes=#encoded
        local rank={}
        for i,e in ipairs(all) do rank[e]=i end
        for i=1,16 do
            local c=start+Vector(i*16,(step%11)*16,0)
            local a=clock()
            local ref=ents.FindInSphere(c,512)
            local b=clock()
            local box=ents.FindInBox(c-ext,c+ext)
            local d=clock()
            local aabb=filtered(box,c,1)
            local f=clock()
            local unrotated=filtered(box,c,2)
            local g=clock()
            local rotated=filtered(box,c,3)
            local h=clock()
            timed("sphere",a,b)
            timed("box",b,d)
            timed("box_aabb_filter",d,f)
            timed("box_unrotated_filter",f,g)
            timed("box_local_filter",g,h)
            compare("box",ref,box,rank,step,i)
            compare("box_aabb",ref,aabb,rank,step,i)
            compare("box_unrotated",ref,unrotated,rank,step,i)
            compare("box_local",ref,rotated,rank,step,i)
            if (result.samples-1)%16+1==i then
                for k,key in ipairs({"world_aabb","world_unrotated","world_local"}) do
                    local x=clock()
                    local candidates=filtered(all,c,k)
                    local y=clock()
                    timed(key,x,y)
                    compare(key,ref,candidates,rank,step,i)
                end
                compare("repeat_sphere",ref,ents.FindInSphere(c,512),rank,step,i)
            end
            result.queries=result.queries+1
        end
    end
    local firstAt,lastStep
    hook.Add("Think",name,function()
        local step,done=progress()
        if done then return finish("partial") end
        if #bots~=cfg.bots or #props~=cfg.props or step<=0 then return end
        firstAt=firstAt or step
        if step-firstAt<52 or lastStep and step-lastStep<stride then return end
        lastStep=step
        local ok,why=pcall(sample,step)
        if not ok then result.error=tostring(why) return finish("error") end
        if result.samples>=samples then return finish("ok") end
    end)
    return result
end
