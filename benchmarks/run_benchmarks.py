"""Run the MiniOS engine on fixed workloads and write reproducible reports."""

import argparse
import csv
from pathlib import Path
from random import Random
from statistics import mean
import sys

# Allow direct execution from any working directory.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plotly import graph_objects as go
from plotly.subplots import make_subplots

from dashboard.engine import ALGORITHMS, SimulationError, run_simulation
from dashboard.presentation import COLORS, SHORT_NAMES, summary

SEEDS = (17, 42, 101)
SIZES = (24, 48)
QUANTUM = 3
SCENARIOS = {
    "simultaneous": "All processes arrive at time zero; bursts are 1–16.",
    "staggered": "Arrivals span time zero through three times the process count; bursts are 1–16.",
    "short": "Arrivals span time zero through half the process count; bursts are 1–4.",
    "long": "Arrivals span time zero through the process count; bursts are 16–48.",
    "mixed-priority": "Two thirds of the jobs have priority 3–5; the rest have priority −5 to −1.",
    "idle": "Groups of up to four arrive every 32 time units starting at time 8; bursts are 1–6.",
}
METRICS = {
    "waiting": "Avg. waiting",
    "turnaround": "Avg. turnaround",
    "response": "Avg. response",
    "cpu_utilization": "CPU utilization (%)",
    "throughput": "Throughput (jobs / time unit)",
    "context_switches": "Context switches",
}


def workload(scenario, seed, size):
    rng = Random(seed)
    rows = []
    for index in range(size):
        arrival = rng.randint(0, size * 3)
        burst = rng.randint(1, 16)
        priority = rng.randint(0, 5)
        if scenario == "simultaneous":
            arrival = 0
        elif scenario == "short":
            arrival, burst = rng.randint(0, size // 2), rng.randint(1, 4)
        elif scenario == "long":
            arrival, burst = rng.randint(0, size), rng.randint(16, 48)
        elif scenario == "mixed-priority":
            priority = rng.randint(-5, -1) if index % 3 == 0 else rng.randint(3, 5)
        elif scenario == "idle":
            arrival, burst = 8 + (index // 4) * 32, rng.randint(1, 6)
        rows.append(dict(pid=index + 1, arrival=arrival, burst=burst, priority=priority))
    return rows


def collect():
    inputs, runs = [], []
    for scenario in SCENARIOS:
        for seed in SEEDS:
            for size in SIZES:
                metadata = dict(scenario=scenario, seed=seed, size=size)
                rows = workload(scenario, seed, size)
                inputs.extend({**metadata, **row} for row in rows)
                for algorithm in ALGORITHMS:
                    quantum = QUANTUM if algorithm == "rr" else None
                    try:
                        result = run_simulation(rows, algorithm, quantum)
                    except SimulationError as exc:
                        raise SimulationError(
                            f"{scenario}, seed {seed}, size {size}, algorithm {algorithm}: {exc}"
                        ) from exc
                    runs.append({
                        **metadata, "algorithm": algorithm, "quantum": quantum,
                        "elapsed_time": result["elapsed_time"], "busy_time": result["busy_time"],
                        "idle_time": result["idle_time"], **summary(result),
                    })
    return inputs, runs


def aggregate(runs, scenario=None):
    groups = {algorithm: [] for algorithm in ALGORITHMS}
    for row in runs:
        if scenario is None or scenario == row["scenario"]:
            groups[row["algorithm"]].append(row)
    return [
        {"algorithm": algorithm, **{metric: mean(row[metric] for row in rows) for metric in METRICS}}
        for algorithm, rows in groups.items()
    ]


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_chart(path, results, workload_count):
    fig = make_subplots(rows=3, cols=2, subplot_titles=list(METRICS.values()),
                        vertical_spacing=0.15)
    for index, metric in enumerate(METRICS):
        fig.add_bar(x=[SHORT_NAMES[row["algorithm"]] for row in results],
                    y=[row[metric] for row in results], marker_color=list(COLORS),
                    hovertemplate="%{x}<br>%{y:.4f}<extra></extra>",
                    row=index // 2 + 1, col=index % 2 + 1)
    fig.update_layout(template="plotly_dark", height=940, showlegend=False,
                      title=f"MiniOS v1.0.0 · Mean simulated metrics across {workload_count} workloads")
    fig.update_yaxes(rangemode="tozero")
    fig.write_html(str(path), include_plotlyjs="cdn", div_id="minios-benchmark")


def write_summary(path, results, run_count):
    lines = [
        "# MiniOS v1.0.0 benchmark",
        "",
        f"The MiniOS C++ engine completed **{run_count} simulations** across "
        f"**{run_count // len(ALGORITHMS)} workloads**. Every policy ran the same "
        "inputs in the same order.",
        "",
        "## Method",
        "",
        f"- Fixed seeds: {', '.join(map(str, SEEDS))}. Process counts: "
        f"{' and '.join(map(str, SIZES))}. Round Robin quantum: {QUANTUM}.",
        *[f"- **{name}** — {description}" for name, description in SCENARIOS.items()],
        "- Waiting, turnaround, and response are averaged within each run. "
        "Every workload then has equal weight in each policy's reported mean. "
        "The context-switch column also shows a per-workload mean.",
        "- Time is measured in simulated units. CPU utilization is busy time divided by "
        "elapsed time from zero. Throughput is completed jobs per simulated time unit.",
        "",
        "## Overall results",
        "",
        "| Policy | Waiting | Turnaround | Response | CPU utilization | Throughput | Context switches |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in results:
        lines.append(
            f"| {SHORT_NAMES[row['algorithm']]} | {row['waiting']:.2f} | "
            f"{row['turnaround']:.2f} | {row['response']:.2f} | "
            f"{row['cpu_utilization']:.2f}% | {row['throughput']:.4f} | "
            f"{row['context_switches']:.2f} |"
        )
    lines.extend([
        "",
        "## Interpretation",
        "",
        "- FCFS preserves arrival order and can leave short jobs behind a long burst. "
        "SJF favors short ready jobs at dispatch. SRTF can also interrupt a longer "
        "job when a shorter one arrives.",
        "- Round Robin gives ready jobs recurring turns. Its quantum trades earlier first "
        "service against more handoffs. Priority scheduling favors lower priority numbers "
        "and can delay low-priority work; the preemptive variant responds to urgent arrivals sooner.",
        "- These policies are work-conserving on one CPU, so the same workload produces "
        "the same busy time and idle time under this zero-dispatch-cost model. "
        "Switches count direct handoffs between distinct PIDs, excluding initial "
        "dispatch and transitions involving idle time.",
        "- Burst lengths are known in advance and processes have a single CPU burst. "
        "The simulator omits I/O, migration, context-switch latency, and cache effects. "
        "The figures cannot establish wall-clock performance, fairness under unbounded "
        "arrivals, or results on workloads beyond the selected scenarios.",
        "",
        "See [workloads.csv](workloads.csv) for the inputs, "
        "[runs.csv](runs.csv) for individual simulations, "
        "[scenario-means.csv](scenario-means.csv) for scenario averages, and "
        "[comparison.html](comparison.html) for interactive charts (Plotly loads from its CDN).",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "benchmarks" / "results",
                        help="report directory (default: benchmarks/results)")
    options = parser.parse_args()
    try:
        inputs, runs = collect()
    except SimulationError as exc:
        parser.exit(1, f"Benchmark failed: {exc}\n")

    output = options.output
    output.mkdir(parents=True, exist_ok=True)
    results = aggregate(runs)
    write_csv(output / "workloads.csv", inputs)
    write_csv(output / "runs.csv", runs)
    write_csv(output / "scenario-means.csv", [
        {"scenario": scenario, **row} for scenario in SCENARIOS for row in aggregate(runs, scenario)
    ])
    write_chart(output / "comparison.html", results, len(runs) // len(ALGORITHMS))
    write_summary(output / "summary.md", results, len(runs))
    print(f"Wrote {len(runs)} engine results to {output.resolve()}")


if __name__ == "__main__":
    main()
