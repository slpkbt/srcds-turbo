# Game-thread performance gate

Baseline b10469d, published v1.0.0. Use a new independent server process per launch in the Ubuntu 24.04 WSL2 laboratory. CPU time per tick comes from CLOCK_THREAD_CPUTIME_ID on the game thread in a common probe. A launch contributes the arithmetic mean of its complete tick samples. Do not count startup, sleep, a microbenchmark or queue acceptance as speedup.

Required workloads on gm_construct, 128 slots, fixed shared inputs, default update rates and 20 allowed processors

| Workload | Required activity | Minimum lower 95% confidence limit |
|---|---|---:|
| Sandbox | 128 moving bots | 1.50× |
| DarkRP | 96 moving bots | 1.50× |
| Mixed | 64 moving bots, 48 props, 16 query batches per tick | 1.50× |

Alternate arm order, match seeds and work, record all launches. Invalidate the pair on incomplete activity, unequal inputs, startup or shutdown failure, missed required callbacks, drops, incorrect results or remaining backlog. Keep invalid data and repeat the pair. Discovery screens are separate from an untouched final comparison with at least ten pairs per workload, 30 s warm-up and 120 s observation. Report ratios of mean CPU times and paired bootstrap intervals resampling whole pairs with a fixed seed. Check P99, P99.9, cadence, overall CPU, wait time, RSS and correctness separately.

Amdahl threshold at infinite speed of the modified part is 1 − 1/1.5 = 33.333% of the total. Finite speedups or any transfer cost raise it. Inclusive timing regions overlap and must never be summed. Do not label a measured reachable share an upper bound on all possible optimizations.

Keep release, version update and production use gated. After a qualifying result run the six-hour soak, lifecycle checks, updates, rollback, both platforms and public artifact verification.
