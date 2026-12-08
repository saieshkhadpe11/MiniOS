# MiniOS v1.0.0 benchmark

The MiniOS C++ engine completed **216 simulations** across **36 workloads**. Every policy ran the same inputs in the same order.

## Method

- Fixed seeds: 17, 42, 101. Process counts: 24 and 48. Round Robin quantum: 3.
- **simultaneous** — All processes arrive at time zero; bursts are 1–16.
- **staggered** — Arrivals span time zero through three times the process count; bursts are 1–16.
- **short** — Arrivals span time zero through half the process count; bursts are 1–4.
- **long** — Arrivals span time zero through the process count; bursts are 16–48.
- **mixed-priority** — Two thirds of the jobs have priority 3–5; the rest have priority −5 to −1.
- **idle** — Groups of up to four arrive every 32 time units starting at time 8; bursts are 1–6.
- Waiting, turnaround, and response are averaged within each run. Every workload then has equal weight in each policy's reported mean. The context-switch column also shows a per-workload mean.
- Time is measured in simulated units. CPU utilization is busy time divided by elapsed time from zero. Throughput is completed jobs per simulated time unit.

## Overall results

| Policy | Waiting | Turnaround | Response | CPU utilization | Throughput | Context switches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| FCFS | 148.49 | 158.75 | 148.49 | 89.89% | 0.1564 | 33.56 |
| SJF | 114.18 | 124.44 | 114.18 | 89.89% | 0.1564 | 33.56 |
| RR | 225.83 | 236.09 | 33.54 | 89.89% | 0.1564 | 133.39 |
| Priority | 150.03 | 160.29 | 150.03 | 89.89% | 0.1564 | 33.56 |
| SRTF | 113.43 | 123.69 | 110.89 | 89.89% | 0.1564 | 35.56 |
| Preempt. priority | 150.68 | 160.94 | 145.93 | 89.89% | 0.1564 | 36.31 |

## Interpretation

- FCFS preserves arrival order and can leave short jobs behind a long burst. SJF favors short ready jobs at dispatch. SRTF can also interrupt a longer job when a shorter one arrives.
- Round Robin gives ready jobs recurring turns. Its quantum trades earlier first service against more handoffs. Priority scheduling favors lower priority numbers and can delay low-priority work; the preemptive variant responds to urgent arrivals sooner.
- These policies are work-conserving on one CPU, so the same workload produces the same busy time and idle time under this zero-dispatch-cost model. Switches count direct handoffs between distinct PIDs, excluding initial dispatch and transitions involving idle time.
- Burst lengths are known in advance and processes have a single CPU burst. The simulator omits I/O, migration, context-switch latency, and cache effects. The figures cannot establish wall-clock performance, fairness under unbounded arrivals, or results on workloads beyond the selected scenarios.

See [workloads.csv](workloads.csv) for the inputs, [runs.csv](runs.csv) for individual simulations, [scenario-means.csv](scenario-means.csv) for scenario averages, and [comparison.html](comparison.html) for interactive charts (Plotly loads from its CDN).
