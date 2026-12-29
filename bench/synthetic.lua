-- Prepended to scenario.lua only for opt-in addon workloads.
-- No engine references cross into workers. All coordinates are small integers.
local function makeWorkload(config, fail)
    local state = (config.seed % 2147483646) + 1
    local function draw(n)
        state = (state * 48271) % 2147483647
        return state % n
    end
    local function reference(points, spheres)
        local out = {}
        for i = 1, #spheres, 4 do
            local x, y, z, radius = spheres[i], spheres[i + 1], spheres[i + 2], spheres[i + 3]
            local count, nearest, best = 0, 0, math.huge
            local r2 = radius * radius
            for j = 1, #points, 3 do
                local dx, dy, dz = points[j] - x, points[j + 1] - y, points[j + 2] - z
                local distance = dx * dx + dy * dy + dz * dz
                if distance <= r2 then
                    count = count + 1
                    if distance < best then
                        best, nearest = distance, (j + 2) / 3
                    end
                end
            end
            out[#out + 1] = count
            out[#out + 1] = nearest
        end
        return out
    end

    local spatial = config.scene == "spatial"
    local fixtures, fingerprints = {}, {}
    for i = 1, 8 do
        local f = {}
        if spatial then
            -- Include two tied nearest points on the query boundary and an empty query.
            f.points = {8193, 0, 0, 8191, 0, 0}
            f.spheres = {8192, 0, 0, 1, 65536, 0, 0, 0}
            for j = 7, 1024 * 3 do f.points[j] = draw(4096) - 2048 end
            for j = 9, 128 * 4 do
                f.spheres[j] = j % 4 == 0 and draw(640) + 128 or draw(4096) - 2048
            end
            f.expected = reference(f.points, f.spheres)
            fingerprints[i] = util.CRC(table.concat(f.expected, ","))
        else
            local chars = {}
            for j = 1, 1024 do chars[j] = string.char(32 + draw(95)) end
            f.bytes = string.rep(table.concat(chars), 64)
            f.expected = tonumber(util.CRC(f.bytes))
            fingerprints[i] = tostring(f.expected)
        end
        fixtures[i] = f
    end

    local rows, pending, submitted, completed, highWater = {}, 0, 0, 0, 0
    local function verify(f, result)
        if not spatial then return result == f.expected end
        if type(result) ~= "table" or #result ~= #f.expected then return false end
        for i = 1, #result do
            if result[i] ~= f.expected[i] then return false end
        end
        return true
    end
    local function submit(seq, warm)
        local index = (seq - 1) % #fixtures + 1
        local f = fixtures[index]
        local t0, request
        pending = pending + 1
        if not warm then
            submitted = submitted + 1
            highWater = math.max(highWater, pending)
        end
        local function complete(value, err, nativeTime, compute)
            local t1 = SysTime()
            pending = pending - 1
            if err then return fail("job_" .. err) end
            if not verify(f, value) then return fail("wrong_job_result") end
            local verified = (SysTime() - t1) * 1000
            if not warm then
                completed = completed + 1
                rows[seq] = string.format("%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f\n", seq, index,
                    request, nativeTime or -1, compute or -1, (t1 - t0) * 1000, verified)
            end
        end
        t0 = SysTime()
        if config.turbo then
            local id
            if spatial then
                id = SRCDSTurbo.Spatial(f.points, f.spheres, complete, 2)
            else
                id = SRCDSTurbo.Checksum(f.bytes, complete, 2)
            end
            request = (SysTime() - t0) * 1000
            if not id then return fail("job_not_accepted") end
        else
            local result = spatial and reference(f.points, f.spheres) or tonumber(util.CRC(f.bytes))
            request = (SysTime() - t0) * 1000
            complete(result)
        end
    end

    local workload = {}
    function workload.step(tick, warm)
        -- Two independent requests per tick. No busy wait or worker join.
        submit(2 * tick + 1, warm)
        submit(2 * tick + 2, warm)
    end
    function workload.outstanding() return pending end
    function workload.save(info, path)
        if pending ~= 0 or completed ~= submitted or submitted ~= info.sample_count * 2 then
            return fail("missing_job_result")
        end
        info.jobs = completed
        info.pending_peak = highWater
        info.fixture_crc = util.CRC(table.concat(fingerprints, ","))
        info.execution = config.turbo and "worker" or (spatial and "lua_scan" or "util_crc")
        file.Write(path .. "jobs.txt", "job,fixture,request_ms,native_ms,worker_ms,response_ms,verify_ms\n"
            .. table.concat(rows))
        return true
    end
    return workload
end
