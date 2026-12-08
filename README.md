# MiniOS

MiniOS is a CPU scheduling simulator for comparing six policies on the same
workload. Use the C++11 command-line engine directly or explore schedules in the
Streamlit dashboard. The dashboard runs the same engine for every simulation.

## Dashboard setup on Windows

From the repository root in PowerShell, with Python 3.9 and MinGW on PATH:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Force build | Out-Null
g++ -std=c++11 -Wall -Wextra -Wpedantic -Werror src/main.cpp src/scheduler.cpp -o build/minios.exe
.\launch-dashboard.cmd
```

Open [http://localhost:8501](http://localhost:8501). The launcher forwards
Streamlit flags, such as `--server.port 8502`. Press Ctrl+C in the terminal to stop
the dashboard. The virtual environment does not need to be activated.

## Dashboard setup on Linux

```bash
python3.9 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p build
g++ -std=c++11 -Wall -Wextra -Wpedantic -Werror src/main.cpp src/scheduler.cpp -o build/minios
.venv/bin/python -m streamlit run dashboard/app.py
```

The app looks for `build/minios.exe` on Windows and `build/minios` on Linux.
Set `MINIOS_BIN` to use a different engine. For the dashboard, relative paths in
that variable are resolved from the repository root.

## Using the dashboard

Edit the workload in the grid, load one of four samples, or generate a workload
using a seed and process count. The same seed and count reproduce the same rows.
Run one policy or compare all six on the same workload. The resulting charts show
averages over completed processes, context switches, and execution and idle
intervals. Hover over intervals for exact times. In comparison mode, select a
policy to inspect its individual timeline and process table.

CSV contains one row per process and algorithm, with aggregate metrics repeated
on each row. JSON contains the original engine result for a single run or an array
of engine results for a comparison, including their full timelines. Both exports
use the last completed run. Each engine call has a 10-second timeout. Very large
workloads, especially with small Round Robin quanta, can generate large timelines.

Run the Phase 1 and dashboard integration tests after building the engine:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On Linux, use `.venv/bin/python` for the same command.

## Build and run on Windows

From the repository root in PowerShell with MinGW on PATH:

```powershell
New-Item -ItemType Directory -Force build | Out-Null
g++ -std=c++11 -Wall -Wextra -Wpedantic -Werror src/main.cpp src/scheduler.cpp -o build/minios.exe
@'
1 0 5 2
2 1 3 0
3 2 1 1
'@ | .\build\minios.exe rr 2
python -m unittest discover -s tests -v
```

The executable reads one process per line from standard input and schedules the
workload at EOF. Each row contains four whitespace-separated integers in this order:
PID, arrival time, burst time, and priority. Blank lines are accepted. PIDs must be
positive and unique, arrivals must be nonnegative, and bursts must be positive.
Priority accepts any signed 32-bit integer, with smaller values indicating higher
priority. Round Robin takes a positive integer quantum as its second argument.
Input integers are signed 32-bit and the simulation clock uses 64-bit integers.

For automated callers, pass the workload on stdin and parse stdout as a single
JSON object. Input errors produce exit code 1, an empty stdout, and a diagnostic
on stderr. Run the executable with `--help` for usage. Tests default to
`build/minios.exe` on Windows. Set `MINIOS_BIN` to test a different build.

## Scheduling policies

| CLI value | Algorithm | Selection rule |
| --- | --- | --- |
| `fcfs` | First Come First Served | Earliest arrival |
| `sjf` | Shortest Job First | Smallest burst among ready processes, non-preemptive |
| `rr` | Round Robin | FIFO ready queue with a configurable time quantum |
| `priority` | Priority | Highest priority among ready processes, non-preemptive |
| `srtf` | Shortest Remaining Time First | Smallest remaining burst, reconsidered on arrivals |
| `preemptive-priority` | Preemptive Priority | Highest priority, reconsidered on arrivals |

Equal ranks are resolved by earliest arrival and then input order. In preemptive
policies, an arrival with rank equal to the running process lets it continue.
Round Robin queues arrivals in arrival and input order, including arrivals at the
exact quantum boundary, before requeuing the expired process.

## JSON results

- `algorithm` identifies the policy. `quantum` appears for Round Robin.
- `processes` preserves input order and reports each original field plus
  `completion`, `turnaround` (completion minus arrival), `waiting` (turnaround
  minus burst), and `response` (first start minus arrival).
- `timeline` contains half-open Gantt intervals with `start`, `end`, and `pid`.
  Idle periods have a JSON `null` PID. Contiguous intervals for the same PID are
  coalesced, including consecutive uncontested Round Robin quanta.
- `elapsed_time` spans time zero through the last completion and includes initial
  and intermediate idle time. `busy_time` and `idle_time` partition that span.
  `cpu_utilization` is busy time divided by elapsed time, expressed as a percentage.
  `throughput` is completed processes per elapsed time unit.
- `context_switches` counts direct handoffs between distinct processes.
  Initial dispatch and transitions into or out of idle time are excluded.

The model assumes one CPU, one CPU burst per process, and zero dispatch cost.
I/O, multiple CPUs, and priority aging are outside Phase 1. Workloads with many
alternating dispatches can produce large timelines.

The reusable engine is exposed in `src/scheduler.h`. The CLI handles input parsing
and JSON serialization. The test suite uses hand-calculated timelines and metrics
and covers scheduling ties, idle time, invalid input, and large clock values.
