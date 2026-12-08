"""Streamlit entry point for the MiniOS scheduling dashboard."""

import json

import pandas as pd
import streamlit as st

from dashboard.engine import (
    ALGORITHMS, DASHBOARD_TIMEOUT, FIELDS, INT_MAX, INT_MIN, MAX_PROCESSES,
    SimulationError, normalize_workload, run_simulation,
)
from dashboard.presentation import comparison, gantt, results_csv, summary
from dashboard.workloads import SAMPLES, random_workload, sample_workload

COLUMN_LABELS = {
    "pid": "Process ID", "arrival": "Arrival", "burst": "Burst", "priority": "Priority",
    "completion": "Completion", "waiting": "Waiting", "turnaround": "Turnaround",
    "response": "Response",
}

PAGE_HEADER = """
<style>
.block-container {max-width: 1450px; padding-top: 3.25rem; padding-bottom: 3rem;}
[data-testid="stSidebar"] {border-right: 1px solid #304052;}
[data-testid="stMetric"] {min-height: 6.1rem; border-color: #324354; background: #182332;}
[data-testid="stMetricValue"] {color: #4de3c1; font-variant-numeric: tabular-nums;}
[data-testid="stMetricLabel"] p {white-space: normal;}
[data-testid="stBaseButton-primary"] {color: #101721;}
.minios-title {border-left: 4px solid #4de3c1; padding-left: 1rem; margin-bottom: 1.5rem;}
.minios-title h1 {font-size: clamp(2rem, 4vw, 3.25rem); padding: 0; line-height: 1.12;}
.minios-title p {color: #b5c5d8; font-size: 1.05rem; margin: .35rem 0 0;}
@media (max-width: 640px) {
    .block-container {padding-inline: 1rem;}
    [data-testid="stBaseButton-primary"] {width: 100%;}
    [data-testid="stMetric"] {min-height: auto;}
    [data-testid="stMetricValue"] {font-size: clamp(1.05rem, 4.5vw, 1.6rem);}
}
</style>
<header class="minios-title">
<h1>MiniOS</h1><p>CPU Scheduling Lab</p>
</header>
"""


def set_workload(rows, algorithm=None):
    st.session_state.workload = rows
    st.session_state.editor_revision += 1
    if algorithm is not None:
        st.session_state.algorithm = algorithm
        if algorithm == "rr":
            st.session_state.quantum = 2


def load_sample():
    algorithm, rows = sample_workload(st.session_state.sample)
    set_workload(rows, algorithm)


def generate():
    set_workload(random_workload(st.session_state.seed, st.session_state.process_count))


def controls():
    with st.sidebar:
        st.header("Simulation controls")
        mode = st.radio("Mode", ["Single algorithm", "Compare all six"])
        if mode == "Single algorithm":
            algorithm = st.selectbox(
                "Scheduling algorithm", list(ALGORITHMS), key="algorithm",
                format_func=lambda key: ALGORITHMS[key][0],
            )
            selected = [algorithm]
            st.caption(ALGORITHMS[algorithm][1])
        else:
            selected = list(ALGORITHMS)
        if "rr" in selected:
            st.number_input("Round Robin quantum", min_value=1, max_value=INT_MAX,
                            step=1, key="quantum")
        st.divider()
        st.subheader("Sample workloads")
        st.selectbox("Sample", list(SAMPLES), key="sample", label_visibility="collapsed")
        st.button("Load sample", on_click=load_sample, use_container_width=True)
        with st.expander("Random workload"):
            st.number_input("Seed", min_value=0, max_value=INT_MAX, step=1, value=42, key="seed")
            st.number_input("Process count", min_value=1, max_value=MAX_PROCESSES, step=1, value=6,
                            key="process_count")
            st.button("Generate workload", on_click=generate, use_container_width=True)
    return selected


def process_editor():
    st.subheader("Workload")
    st.caption(f"Edit cells directly. Use the + row to add a process, or select rows and use the table toolbar to remove them. Up to {MAX_PROCESSES} processes.")
    columns = {
        field: st.column_config.NumberColumn(COLUMN_LABELS[field], min_value=minimum,
                                              max_value=INT_MAX, step=1, required=True, format="%d")
        for field, minimum in zip(FIELDS, (1, 0, 1, INT_MIN))
    }
    return st.data_editor(
        pd.DataFrame(st.session_state.workload, columns=FIELDS),
        num_rows="dynamic", hide_index=True, use_container_width=True, column_config=columns,
        key=f"workload_editor_{st.session_state.editor_revision}",
    ).to_dict("records")


def show_results(results):
    st.subheader("Simulation results")
    if len(results) > 1:
        st.plotly_chart(comparison(results), use_container_width=True)
        choices = {result["algorithm"]: result for result in results}
        selected = st.selectbox("Inspect algorithm", list(choices),
                                format_func=lambda key: ALGORITHMS[key][0])
        result = choices[selected]
    else:
        result = results[0]
        st.caption(ALGORITHMS[result["algorithm"]][0])
    values = summary(result)
    cards = (
        ("Avg. waiting", f"{values['waiting']:.2f}"),
        ("Avg. turnaround", f"{values['turnaround']:.2f}"),
        ("Avg. response", f"{values['response']:.2f}"),
        ("CPU utilization", f"{values['cpu_utilization']:.1f}%"),
        ("Throughput", f"{values['throughput']:.3f}"),
        ("Context switches", str(values["context_switches"])),
    )
    for row in (cards[:3], cards[3:]):
        for column, (label, value) in zip(st.columns(3), row):
            column.metric(label, value, border=True)

    timeline_tab, processes_tab = st.tabs(["Execution timeline", "Per-process results"])
    with timeline_tab:
        st.plotly_chart(gantt(result), use_container_width=True)
        st.caption(f"{result['busy_time']} busy · {result['idle_time']} idle time units. "
                   "Hover over an interval for its start, end, and duration.")
    with processes_tab:
        details = pd.DataFrame(result["processes"]).rename(columns=COLUMN_LABELS)
        st.dataframe(details, hide_index=True, use_container_width=True)
    csv, js = st.columns(2)
    csv.download_button("Download CSV", results_csv(results), "minios-results.csv",
                        "text/csv", on_click="ignore", use_container_width=True)
    payload = results[0] if len(results) == 1 else results
    js.download_button("Download JSON", json.dumps(payload, indent=2), "minios-results.json",
                       "application/json", on_click="ignore", use_container_width=True)


def main():
    st.set_page_config(page_title="MiniOS | CPU Scheduling Lab", page_icon="◈", layout="wide")
    st.markdown(PAGE_HEADER, unsafe_allow_html=True)
    state = st.session_state
    if "workload" not in state:
        state.algorithm, state.workload = sample_workload("CPU idle periods")
        state.editor_revision = 0
        state.quantum = 2
        state.results = []
        state.last_run = None
        state.attempted = False

    # Keep these settings while their corresponding widgets are hidden.
    state.algorithm = state.algorithm
    state.quantum = state.quantum
    selected = controls()
    rows = process_editor()
    quantum = state.quantum if "rr" in selected else None
    run = st.button("Run simulation" if len(selected) == 1 else "Run comparison",
                    type="primary")
    if run or not state.attempted:
        state.attempted = True
        state.results = []
        try:
            workload = normalize_workload(rows)
            with st.spinner("Running the MiniOS engine…"):
                state.results = [
                    run_simulation(workload, key, quantum if key == "rr" else None,
                                   timeout=DASHBOARD_TIMEOUT)
                    for key in selected
                ]
            state.last_run = (rows, selected, quantum)
        except SimulationError as exc:
            st.error(str(exc))

    if state.results:
        st.divider()
        if state.last_run != (rows, selected, quantum):
            st.info("Inputs have changed. Charts and downloads show the last completed run.")
        show_results(state.results)
    with st.expander("Scheduling algorithms explained"):
        for name, explanation in ALGORITHMS.values():
            st.markdown(f"**{name}.** {explanation}")
        st.caption("Equal ranks use arrival time and then input order. "
                   "Utilization includes idle time from time zero, and throughput is completions per time unit.")


if __name__ == "__main__":
    main()
