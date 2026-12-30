require("sstcpp")
function SSTObserve(step)
    local s=SSTDirect()
    if not s then print("[Direct] missing") return end
    s.luaTick=engine.TickCount() s.outOfOrder=0 s.total=#s.order
    s.count=0 s.descending=0 s.bad=0 s.missing=0 s.noEnt=0 s.different={}
    local prev=0
    for _,e in ipairs(ents.GetAll()) do
        local i=e:EntIndex()
        if not e:IsEFlagSet(EFL_SERVER_ONLY) then
            if i<prev then s.descending=s.descending+1 end
            prev=i
            local b=SSTBounds(i)
            s.count=s.count+1
            if s.order[s.count]~=i then s.outOfOrder=s.outOfOrder+1 s.firstOrder=s.firstOrder or {s.count,e:GetClass(),i,s.order[s.count]} end
            if b then
                local lo,hi=e:GetCollisionBounds()
                local p=e:GetPos()
                local ref={lo.x,lo.y,lo.z,hi.x,hi.y,hi.z,p.x,p.y,p.z}
                local ok=true
                for k,v in ipairs(ref) do if math.abs(b[k]-v)>0.005 then ok=false break end end
                if b[22]~=e:GetSolid() or b[23]~=e:GetSolidFlags() then ok=false end
                if not ok then
                    s.bad=s.bad+1
                    s.different[e:GetClass()]=(s.different[e:GetClass()] or 0)+1
                    s.first=s.first or {e:GetClass(),i,b,ref,e:GetSolid(),e:GetSolidFlags()}
                end
            else s.missing=s.missing+1 s.absent=s.absent or {i,e:GetClass()} end
        elseif i>0 then s.noEnt=s.noEnt+1 end
    end
    s.traces={SSTTraceCounts()} s.order=nil
    print("[Direct]",util.TableToJSON(s))
end
