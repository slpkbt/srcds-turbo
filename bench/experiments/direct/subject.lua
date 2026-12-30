-- The test must exercise the native path even for stale and missing references.
-- No fallback to the reference answer is allowed here.
require("sstcpp")
function SSTNativeSphere(center,radius)
    local ids = assert(SSTSpatial.query(center.x,center.y,center.z,radius),"no native result")
    local result = {}
    for i=1,#ids do result[i] = Entity(ids[i]) end
    return result
end
