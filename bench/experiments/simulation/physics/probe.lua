require("sstcpp")
function SSTWorldCheck()
    local info,msg=SSTWorldProbe()
    print("[SSTCpp]",util.TableToJSON(info or {failure=msg or "no_function"}))
end
