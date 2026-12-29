# Local monitor

Run the optional monitor outside the game directory on the server host. Replace `SERVER` with the directory containing `garrysmod`. Use Python 3.10 or newer. On Linux use `python3`.

```sh
python dashboard/serve.py --root "SERVER"
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). To use another loopback port, add `--port 8766`. Stop the monitor with Ctrl+C. It has no effect on SRCDS operation. All assets are local. The reader binds to IPv4 loopback only and has no administration routes. Other users on the same machine can access it.

Install the optional `psutil` package in the same Python environment to see process CPU, resident memory and host CPU load. Restart the monitor after installing it.

```sh
python -m pip install psutil
```

## Reading the timeline

Enable `"telemetry": true` in `garrysmod/data/srcds_turbo/config.json` and run `srcds_turbo_reload` if the monitor is waiting for data. An empty hibernating server can stop writing snapshots. A snapshot older than eight seconds is flagged as stale. Its timestamp remains visible.

- **Tickrate** shows actual Hz against the configured target over the latest export window, normally about one second. During catch-up, this short-window reading can exceed the configured rate. Human slots and server bots are shown separately.
- **Tick interval** includes waiting and scheduling delays. It can exceed the target interval even with little CPU work. On builds providing main-thread CPU percentiles, the chart title switches to **Main thread CPU time**.
- **Mean, P95 and P99** refer to each exported sample window. They are not percentiles computed across the entire visible time range.
- **Pause view** freezes the browser while the observer keeps sampling. Hover over the plot to inspect a value. Click or use the arrow keys, Home and End to pin a sample while it remains in the chosen window. Click the same point or press Esc on the plot to release it. Change the metric with the menu above the plot. One, five and fifteen minute windows use available samples only.
- **Server process** shows CPU relative to one logical processor, so more than 100% is possible. Per-processor bars include all applications on the host. Missing measurements display a dash.
- **Runtime counters** include the queue, completed and dropped jobs, cache counters and measured costs when present. Windows thread CPU accounting may report zero over short intervals.
- **PhysicsGuard** shows the last observed simulation and the current response state. See [sampling limits](PHYSICS.md). The [hook profiler](PROFILER.md) must be enabled to populate the add-on table.
- **EN / RU** changes the browser interface. Log entries keep the server's original language.

The reader samples `garrysmod/data/srcds_turbo/stats.json` once per second. It keeps at most 901 points in memory, starts a fresh series on a map or server change and never writes to the game directory. Restarting the reader clears its history.

## Review benchmark runs

Pass an explicit `summary.json` from the benchmark runner.

```sh
python dashboard/serve.py --root "SERVER" --bench "results/summary.json"
```

Select **Benchmarks** to filter by build, scene and bot count. Each row represents one run. The number next to the build is the run's original position in the summary. Scroll horizontally to see timing tails, CPU, memory, duration and affinity. The interval columns include waits. The separate CPU columns require a suitable probe. Failed rows remain visible. Use **Refresh** to reload the file.

The page reads local results without starting a benchmark. To avoid competing for host resources, close the monitor during controlled measurements and review results afterward.
