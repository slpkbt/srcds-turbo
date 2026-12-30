function SSTVProfile(step)
    if step==20 then game.ConsoleCommand("find vprof\nfind sv_parallel\nfind sv_thread\nfind threadpool\n")
    elseif step==50 then game.ConsoleCommand("vprof_on\n")
    elseif step==100 then game.ConsoleCommand("vprof_reset\n")
    elseif step==315 then game.ConsoleCommand("vprof_generate_report\n")
    elseif step==370 then game.ConsoleCommand("vprof_generate_report_hierarchy\n")
    elseif step==415 then game.ConsoleCommand("vprof_off\n") end
end
