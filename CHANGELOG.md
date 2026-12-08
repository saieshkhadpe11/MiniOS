# Changelog

## [1.0.0]

- Added a C++11 engine for FCFS, non-preemptive SJF, Round Robin, non-preemptive
  Priority, SRTF, and preemptive Priority. The JSON CLI reports process timing,
  aggregate CPU metrics, and a timeline that includes idle periods.
- Added a Streamlit dashboard with editable workloads, reproducible seeded input,
  example workloads, Plotly execution and comparison charts, and CSV/JSON exports.
- Added reproducible benchmark reports and Windows/Ubuntu GitHub Actions
  configuration for building the engine and running its Python test suite.
- Documented the architecture, scheduling conventions, installation, and
  limitations. Licensed the project under MIT.
