do
    local undo,report=SSTInstallPost("gesture",false)
    print("[SSTCpp]",util.TableToJSON({post=undo and report.mode or report,active=not not undo,bind=undo and debug.getinfo(GAMEMODE.UpdateAnimation,"S").what or "off"}))
    if undo then
        hook.Add("ShutDown","SSTPostUndo",function()
            undo()
            print("[SSTCpp]",util.TableToJSON(report))
        end)
    end
end
