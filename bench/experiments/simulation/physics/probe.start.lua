do
local fired=false
hook.Add("Think","SSTWorldInspect",function()
    if measuring and not fired then
        fired=true
        hook.Remove("Think","SSTWorldInspect")
        SSTWorldCheck()
    end
end)
end
