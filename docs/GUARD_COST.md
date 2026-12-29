# How much does observing physics cost?

The three-run physics comparison raised a question about the cost of the observer. This separate follow-up holds the launch options fixed and changes **one** setting between the two Turbo copies. Both run Balanced with two workers. One sets `guard` to `off`. Neither applies damping. A separate Vanilla server runs the same scenario.

Sandbox on gm_construct, 32 bots, 48 movable drum fixtures, 4 s warm-up and 12 s sampled per launch. Five launches per setting with rotating start order. [Host details](../BENCHMARKS.md).

Each timing shows the median followed by the observed range in milliseconds.

| Setup | Finished | Mean CPU | P99 CPU | Physics | Fewest moving bots |
|---|---:|---:|---:|---:|---:|
| Vanilla | 5/5 | 1.4528<br>1.4388–1.4929 | 2.1924<br>2.1179–2.3634 | 0.3281<br>0.3206–0.3290 | 32 |
| Balanced, observe | 5/5 | 1.4769<br>1.4449–1.6384 | 2.2987<br>2.0930–2.5411 | 0.3226<br>0.3115–0.3602 | 30 |
| Balanced, off | 5/5 | 1.4291<br>1.4109–1.4800 | 2.1786<br>1.9933–2.3103 | 0.3174<br>0.3086–0.3387 | 32 |

Within each round, subtracting off from observe gave a median difference of **+47.8 µs per tick**, with a range of -28.2 to +205.4 µs. Positive means the observer run took more thread time. Each trial is a separate simulation. These differences also include scheduler, physics and bot variation.

## Reproduce

Use [the common harness](../bench/README.md) with a separate copy of the Turbo installation for the disabled guard. Change only `guard` from `observe` to `off` in that copy's JSON. Verify the guard states using the console or telemetry before comparing.

```sh
python3 bench/run.py --server vanilla=lab/vanilla --server turbo=lab/turbo --server turbo_noguard=lab/off --probe gmsv_sstprobe_linux64.dll --out results/guardcost --scene physics --bots 32 --warmup 4 --seconds 12 --repeat 5 --continue-on-error
python3 bench/guard_report.py --input results/guardcost --output rebuilt
```

[Run index](results/guardcost/summary.json) · [Traces](results/guardcost/) · [PhysicsGuard design and limits](PHYSICS.md)
