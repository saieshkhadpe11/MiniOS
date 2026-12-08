"""Chart and export formatting for results returned by the engine."""

import csv
import io
from statistics import mean

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from dashboard.engine import FIELDS, PROCESS_METRICS, TOTALS

METRICS = {
    "waiting": "Average waiting",
    "turnaround": "Average turnaround",
    "response": "Average response",
    "context_switches": "Context switches",
}
SHORT_NAMES = dict(zip(
    ("fcfs", "sjf", "rr", "priority", "srtf", "preemptive-priority"),
    ("FCFS", "SJF", "RR", "Priority", "SRTF", "Preempt. priority"),
))
COLORS = ("#4DE3C1", "#79A9FF", "#F5B971", "#BD9CFF", "#F481AD", "#9BCF79")
AXIS = "#324354"


def summary(result):
    return {
        **{name: mean(row[name] for row in result["processes"])
           for name in ("waiting", "turnaround", "response")},
        **{name: result[name] for name in ("cpu_utilization", "throughput", "context_switches")},
    }


def gantt(result):
    groups = {row["pid"]: [] for row in result["processes"]}
    for interval in result["timeline"]:
        groups.setdefault(interval["pid"], []).append(interval)
    fig = go.Figure()
    for index, (pid, intervals) in enumerate(groups.items()):
        if not intervals:
            continue
        label = "Idle" if pid is None else f"P{pid}"
        if pid is None:
            color = "#64748B"
        elif index < len(COLORS):
            color = COLORS[index]
        else:
            color = f"hsl({(index * 137.508) % 360:.1f},65%,68%)"
        fig.add_bar(
            name=label, orientation="h", y=["CPU"] * len(intervals), width=0.55,
            base=[item["start"] for item in intervals],
            x=[item["end"] - item["start"] for item in intervals],
            customdata=[[item["start"], item["end"]] for item in intervals],
            marker=dict(color=color, line=dict(color="#101721", width=1),
                        pattern=dict(shape="/" if pid is None else "")),
            text=[label] * len(intervals), textposition="inside", insidetextanchor="middle",
            textfont=dict(color="#101721" if pid is not None else "#FFFFFF"),
            hovertemplate=label + "<br>Start %{customdata[0]} · End %{customdata[1]}"
                          "<br>Duration %{x} time units<extra></extra>",
        )
    fig.update_layout(
        barmode="overlay", height=205, margin=dict(l=4, r=12, t=10, b=12),
        legend=dict(orientation="h", y=-0.48), xaxis_title="Simulation time",
        uniformtext=dict(minsize=11, mode="hide"),
    )
    fig.update_yaxes(fixedrange=True, showgrid=False, ticks="")
    fig.update_xaxes(gridcolor=AXIS, range=[0, result["elapsed_time"]])
    return fig


def comparison(results):
    summaries = [summary(result) for result in results]
    fig = make_subplots(rows=2, cols=2, subplot_titles=list(METRICS.values()),
                        vertical_spacing=0.22, horizontal_spacing=0.12)
    for index, metric in enumerate(METRICS):
        fig.add_bar(
            x=[SHORT_NAMES[result["algorithm"]] for result in results],
            y=[values[metric] for values in summaries], marker_color=list(COLORS),
            hovertemplate="%{x}<br>%{y:.3~f}<extra></extra>",
            row=index // 2 + 1, col=index % 2 + 1,
        )
    fig.update_layout(height=590, margin=dict(l=8, r=8, t=36, b=12), showlegend=False)
    fig.update_yaxes(gridcolor=AXIS, rangemode="tozero")
    return fig


def results_csv(results):
    """Flatten process rows and repeat run-wide metrics for filtering in a spreadsheet."""
    stream = io.StringIO(newline="")
    columns = ("algorithm", "quantum") + FIELDS + PROCESS_METRICS + TOTALS
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    for result in results:
        run = {key: result[key] for key in ("algorithm",) + TOTALS}
        run["quantum"] = result.get("quantum")
        writer.writerows({**run, **row} for row in result["processes"])
    return stream.getvalue()
