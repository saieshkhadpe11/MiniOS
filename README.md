# MiniOS v1.0.0

[![Launch Live Demo](https://img.shields.io/badge/Launch_Live_Demo-Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://minios-simulator.streamlit.app/)

**An interactive CPU scheduling simulator for operating systems education.**

MiniOS lets you build a workload, compare six scheduling policies, and inspect
exactly when each process runs or waits. A dependency-free C++11 engine implements
the policies. The Python 3.9 dashboard uses Streamlit for the interface, Plotly
for interactive charts, and pandas for tables. The dashboard and benchmark runner
call the same executable through Python's subprocess API.

## Live Demo

Students, professors, and recruiters can [launch MiniOS](https://minios-simulator.streamlit.app/)
directly in their browser without installing anything. Try a sample workload,
compare all six scheduling policies, or inspect the execution timeline.

The free Streamlit Community Cloud instance may go to sleep after a period of
inactivity. If you see a sleeping-app message, click **Yes, get this app back up!**
and wait for it to start. [Streamlit Community Cloud hibernation guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app#app-hibernation)

## Features

- Edit, add, or remove processes, or generate a repeatable workload from a seed.
- Load samples that illustrate CPU idle periods, preemption, priority, and Round Robin.
- Run one policy or compare all six on identical input. Set the Round Robin quantum.
- Explore a Gantt chart with idle intervals and view per-process results, averages,
  CPU utilization, throughput, and context switches.
- Export engine results as JSON or per-process results and run-level metrics as CSV.

## Dashboard

The screenshots show the built-in **CPU idle periods** workload and results from
the local C++ engine.

![MiniOS workload editor with four sample processes](assets/screenshots/workload-editor.jpg)

![FCFS metrics and execution timeline with two idle intervals](assets/screenshots/execution-timeline.jpg)

![Six-policy comparison for average waiting, turnaround, response, and context switches](assets/screenshots/algorithm-comparison.jpg)

## Architecture

```mermaid
flowchart LR
    UI["Streamlit dashboard"] --> Adapter["Python subprocess adapter"]
    Bench["Benchmark runner"] --> Adapter
    Adapter -->|"CLI arguments and workload on stdin"| CLI["C++11 CLI"]
    CLI --> Engine["Scheduling engine"]
    Engine --> CLI
    CLI -->|"JSON on stdout"| Adapter
    Adapter -->|"Process metrics and timeline"| UI
    Adapter -->|"One result per simulation"| Bench
    UI --> DashboardOutput["Plotly charts, tables, CSV and JSON"]
    Bench --> Reports["CSV, Plotly HTML and Markdown"]
```

## Scheduling policies

| CLI argument | Policy | Decision |
| --- | --- | --- |
| `fcfs` | First Come First Served | Run the earliest arrival to completion. |
| `sjf` | Shortest Job First | Run the shortest ready burst to completion. |
| `rr <quantum>` | Round Robin | Rotate the FIFO queue when each time slice expires. |
| `priority` | Non-preemptive Priority | Run the highest-priority ready job to completion. |
| `srtf` | Shortest Remaining Time First | Reconsider the shortest remaining burst on arrival. |
| `preemptive-priority` | Preemptive Priority | Reconsider the highest-priority job on arrival. |

## Installation and execution

Use Python 3.9 or 3.12 and a GCC compiler with C++11 support. Run the following commands
from the repository root. The virtual environment does not need to be activated.

### Windows PowerShell

With MinGW `g++` on PATH:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Force build | Out-Null
g++ -std=c++11 -Wall -Wextra -Wpedantic -Werror src/main.cpp src/scheduler.cpp -o build/minios.exe
.\launch-dashboard.cmd
```

### Linux

With Python 3.12 (or 3.9), its `venv` module, and `g++` installed:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p build
g++ -std=c++11 -Wall -Wextra -Wpedantic -Werror src/main.cpp src/scheduler.cpp -o build/minios
.venv/bin/python -m streamlit run dashboard/app.py
```

Open [the local dashboard](http://localhost:8501). Press Ctrl+C in the terminal
to stop it. The default engine path is `build/minios.exe` on Windows and
`build/minios` on Linux. Set `MINIOS_BIN` to select another build. Use an absolute
path when running from outside the repository.

### Streamlit Community Cloud

Once the deployment changes are on GitHub, open [Streamlit Community Cloud](https://share.streamlit.io/),
choose **Create app**, and select the option to deploy a public app from GitHub.
Use the following settings.

| Setting | Value |
| --- | --- |
| Repository | `saieshkhadpe11/MiniOS` |
| Branch | `main` |
| Main file path | `streamlit_app.py` |
| Advanced settings → Python version | `3.12` |
| Secrets | Leave empty |
| App URL | Accept the generated URL or choose an available subdomain |

Community Cloud installs `g++` from [packages.txt](packages.txt) and the Python
dependencies from [requirements.txt](requirements.txt). The first simulation
after a fresh checkout compiles `build/minios`. Linux dashboard sessions share
a file lock and publish successful builds atomically. Changes to the C++ source
or header trigger a rebuild. A configured `MINIOS_BIN` uses the specified binary as-is.
On Windows, build the engine before starting the existing launcher.

After deployment, run a sample and select **Compare all six** to verify the
timeline, results table, and CSV/JSON downloads. If the first simulation reports
a compiler error, check the app's logs and the package installation status.
See the [official deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app).

### Command-line example

The CLI accepts one whitespace-separated process per line on stdin, in the order
`PID arrival burst priority`. Input ends at EOF. Invalid input yields exit status
1 and a diagnostic on stderr. Successful runs emit one JSON object on stdout.

```powershell
@'
1 0 5 2
2 1 3 0
3 2 1 1
'@ | .\build\minios.exe rr 2
```

The equivalent Linux command is `printf '1 0 5 2\n2 1 3 0\n3 2 1 1\n' | ./build/minios rr 2`.

## Benchmarks

The release benchmark ran **216 simulations on 36 workloads** using seeds
`17`, `42`, and `101`, with 24 and 48 processes per scenario and a Round Robin
quantum of 3. Each workload has equal weight in the table. Times are simulation
units, throughput is completed processes per simulated time unit, and context
switches are mean counts per workload.

| Policy | Waiting | Turnaround | Response | CPU utilization | Throughput | Context switches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| FCFS | 148.49 | 158.75 | 148.49 | 89.89% | 0.1564 | 33.56 |
| SJF | 114.18 | 124.44 | 114.18 | 89.89% | 0.1564 | 33.56 |
| RR | 225.83 | 236.09 | 33.54 | 89.89% | 0.1564 | 133.39 |
| Priority | 150.03 | 160.29 | 150.03 | 89.89% | 0.1564 | 33.56 |
| SRTF | 113.43 | 123.69 | 110.89 | 89.89% | 0.1564 | 35.56 |
| Preemptive Priority | 150.68 | 160.94 | 145.93 | 89.89% | 0.1564 | 36.31 |

SRTF produced the lowest mean waiting and turnaround on this workload set.
Round Robin produced the lowest mean response and the most context switches.
Utilization and throughput were identical across policies because all six
keep the CPU busy whenever work is ready and dispatch costs zero simulated time.

Rebuild the engine first, then run the benchmark with the project environment.

```powershell
.\.venv\Scripts\python.exe benchmarks/run_benchmarks.py
```

On Linux use `.venv/bin/python benchmarks/run_benchmarks.py`. Use `--output DIR`
to write to a separate directory. See the [method and summary](benchmarks/results/summary.md),
[workload inputs](benchmarks/results/workloads.csv), [individual runs](benchmarks/results/runs.csv),
[scenario means](benchmarks/results/scenario-means.csv), and
[interactive charts](benchmarks/results/comparison.html). Download and open the
HTML in a browser with internet access to load Plotly from its CDN.

## Testing and CI

Build the engine and install the Python dependencies before running the suite.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On Linux substitute `.venv/bin/python`. The tests check hand-calculated
schedules and metrics, invalid arguments and workloads, simultaneous arrivals,
idle intervals, preemption, quantum boundaries, large times, and the subprocess
contract. The [GitHub Actions workflow](.github/workflows/ci.yml) builds and
tests Python 3.9 on Windows and Ubuntu and Python 3.12 on Ubuntu.

## Design decisions and conventions

- Each process has a unique positive PID, a nonnegative arrival, a positive
  burst, and a signed priority. A lower number means higher priority. Inputs and
  the Round Robin quantum are signed 32-bit integers. The simulation uses a 64-bit clock.
- Equal ranks resolve by arrival and then input order. An equal-ranked arrival
  leaves a running job in place. Round Robin admits arrivals at the exact quantum
  boundary before requeuing the expired process.
- The Gantt chart uses half-open intervals `[start, end)`; idle has a JSON
  `null` PID. Adjacent intervals for one PID are merged. A context switch counts
  a direct handoff between different processes, excluding initial dispatch and
  transitions through idle time.
- Turnaround is completion minus arrival. Waiting is turnaround minus the
  burst. Response is first start minus arrival. Utilization divides busy time by
  total simulated time from zero, and throughput divides process count by the
  same span.
- The Python adapter validates inputs and parses engine results. The scheduler
  stays entirely in C++. The dashboard allows 100 processes, up to 3,000
  estimated Round Robin slices per run, three seconds per simulation, and up
  to 512 KiB of engine JSON per result. Each app process runs up to four engine
  calls concurrently. Compilation has a separate 45-second timeout.

## Known limitations and future improvements

MiniOS models one CPU, a single known CPU burst per process, and zero dispatch
cost. The model omits I/O, CPU migration, and cache effects. Results describe the
simulated workload and do not predict host execution time. Small quanta can
produce large timelines. Future extensions could model context-switch costs,
priority aging, multiple CPU bursts, and multicore scheduling.

## Repository structure

```text
src/                  C++11 scheduler and JSON CLI
dashboard/            Streamlit app, adapter, charts, and workload tools
.streamlit/           Dashboard theme
benchmarks/           Reproducible runner and generated reports
tests/                CLI and dashboard integration tests
assets/screenshots/   Captures from the dashboard
.github/workflows/    Windows and Ubuntu CI
launch-dashboard.cmd  Windows launcher
streamlit_app.py      Community Cloud entry point
packages.txt          Linux compiler dependency
requirements.txt      Python dashboard and benchmark dependencies
CHANGELOG.md          Release history
LICENSE              MIT license
```

## License

MiniOS source is available under the [MIT License](LICENSE), copyright 2026
Saiesh Khadpe. Separately installed dependencies retain their own licenses,
including Apache 2.0 for Streamlit, MIT for Plotly.py, and BSD 3-Clause for pandas.
