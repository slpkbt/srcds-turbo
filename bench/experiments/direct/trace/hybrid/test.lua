package.loaded.sstcpp=true
local callback
hook={Add=function(_,_,fn)callback=fn end,Remove=function()callback=nil end}
engine={TickInterval=function()return 0.015 end}
IsValid=function()return true end
SysTime=os.clock
SSTBenchmarkSample=os.clock
local saved
util={TableToJSON=function(out)if out.panel=="summary" then saved=out end return out.panel end}
local obj={}
function obj:Alive()return true end
function obj:GetPos()return {x=100,y=14,z=42}end
function obj:GetVelocity()return {x=-111,y=23,z=0}end
function obj:EntIndex()return self.id end
function obj:GetCollisionBounds()return {x=-16,y=-16,z=0},{x=16,y=16,z=72}end
function run(mode,count)
    local step,frames=0,0
    if mode=="missing_function" then
        SSTTracePilot=nil
    elseif mode=="engine_interface" then
        function SSTTracePilot()return false,"engine_interface" end
    else
        function SSTTracePilot(rows,ids,dt,first,sweeps)
            assert(#rows==128*12 and #ids==128 and ids[128]==128)
            assert(rows[12]==72 and rows[13]==100 and rows[16]==-111)
            assert(first==frames%2 and count==sweeps and dt==.015)
            frames=frames+1
            local data={actors=128,rays=count*128,mismatches=mode=="mismatch" and 1 or 0,
                        entity=mode=="mismatch" and 1 or 0,first=1,sweep=1,first_bits=4,direct_us=11,list_us=7}
            return setmetatable(data,{__index=function() return 0 end})
        end
    end
    local bots={}
    for i=1,128 do bots[i]=setmetatable({id=i},{__index=obj})end
    SSTTracePilotStart(bots,128,function()return step,false end,count,48,5)
    for n=1,300 do step=n if callback then callback() end end
    assert(callback==nil and saved.status==mode)
    if mode~="engine_interface" and mode~="missing_function" then
        assert(frames==48 and saved.rays==128*48*count)
        assert(saved.direct_first_us==11*24 and saved.direct_second_us==11*24 and saved.list_us==7*48)
        assert(saved.mismatches==(mode=="mismatch" and 48 or 0))
    end
end
