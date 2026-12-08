"""Validated subprocess adapter for the Phase 1 MiniOS CLI."""

import json
import os
from pathlib import Path
import subprocess
import sys
from numbers import Real
from threading import BoundedSemaphore
from typing import Iterable, Mapping, Optional

from dashboard.build_engine import BuildError, ensure_linux_engine

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("pid", "arrival", "burst", "priority")
PROCESS_METRICS = ("completion", "waiting", "turnaround", "response")
TOTALS = ("elapsed_time", "busy_time", "idle_time", "cpu_utilization",
          "throughput", "context_switches")
INT_MAX = 2**31 - 1
INT_MIN = -2**31
MAX_PROCESSES = 100
MAX_RR_SLICES = 3000
MAX_OUTPUT_BYTES = 512 * 1024
DASHBOARD_TIMEOUT = 3
_SIMULATION_SLOTS = BoundedSemaphore(4)
ALGORITHMS = {
    "fcfs": ("First Come First Served",
             "Runs the earliest arriving ready process to completion. A long burst can delay every job behind it."),
    "sjf": ("Shortest Job First",
            "Chooses the ready process with the smallest burst and runs it to completion."),
    "rr": ("Round Robin",
           "Rotates through a FIFO queue. Arrivals at a quantum boundary join before the expired process."),
    "priority": ("Non-preemptive Priority",
                 "Runs the ready process with the lowest priority number to completion."),
    "srtf": ("Shortest Remaining Time First",
             "An arrival preempts the running job if its burst is shorter than the time remaining."),
    "preemptive-priority": ("Preemptive Priority",
                            "An arrival preempts the running job if its priority number is lower."),
}


class SimulationError(Exception):
    """A workload, executable or subprocess error suitable for display."""


def _integer(value, minimum, label):
    if (isinstance(value, bool) or not isinstance(value, Real)
            or not minimum <= value <= INT_MAX or value != int(value)):
        raise SimulationError(f"{label} must be an integer from {minimum} to {INT_MAX}.")
    return int(value)


def normalize_workload(rows: Iterable[Mapping]) -> list:
    """Return plain Python integers in CLI column order without reordering rows."""
    workload = []
    seen = set()
    for index, row in enumerate(rows, 1):
        if index > MAX_PROCESSES:
            raise SimulationError(f"Use at most {MAX_PROCESSES} processes per workload.")
        process = {
            name: _integer(row.get(name), minimum, f"Row {index} {name}")
            for name, minimum in zip(FIELDS, (1, 0, 1, INT_MIN))
        }
        if process["pid"] in seen:
            raise SimulationError(f"Row {index} repeats PID {process['pid']}.")
        seen.add(process["pid"])
        workload.append(process)
    if not workload:
        raise SimulationError("Add at least one process.")
    return workload


def executable_path(override: Optional[Path] = None) -> Path:
    configured = override if override is not None else os.environ.get("MINIOS_BIN")
    if configured:
        path = Path(configured).expanduser()
    else:
        path = Path("build") / ("minios.exe" if os.name == "nt" else "minios")
    return (ROOT / path).resolve()


def _decode(stdout, algorithm, quantum, workload):
    """Check the response contract before passing results to the UI."""
    try:
        result = json.loads(stdout)
        if result["algorithm"] != algorithm or result.get("quantum") != quantum:
            raise ValueError("algorithm or quantum mismatch")
        processes = result["processes"]
        if not isinstance(processes, list) or len(processes) != len(workload):
            raise ValueError("process count mismatch")
        for process, original in zip(processes, workload):
            if any(process[field] != original[field] for field in FIELDS):
                raise ValueError("workload mismatch")
            if any(type(process[field]) is not int for field in PROCESS_METRICS):
                raise ValueError("invalid process metrics")
        if any(type(result[field]) not in (int, float)
               or not 0 <= result[field] < float("inf") for field in TOTALS):
            raise ValueError("invalid aggregate metrics")
        timeline = result["timeline"]
        if not isinstance(timeline, list) or not timeline:
            raise ValueError("empty or invalid timeline")
        pids = {row["pid"] for row in workload}
        end = 0
        for interval in timeline:
            pid = interval["pid"]
            start = interval["start"]
            if (type(start) is not int or start != end
                    or type(interval["end"]) is not int or interval["end"] <= start
                    or (pid is not None and (type(pid) is not int or pid not in pids))):
                raise ValueError("invalid timeline interval")
            end = interval["end"]
        if end != result["elapsed_time"]:
            raise ValueError("timeline duration mismatch")
    except (KeyError, TypeError, ValueError) as exc:
        raise SimulationError(f"The engine returned unexpected JSON ({exc}).") from exc
    return result


def run_simulation(rows, algorithm, quantum=None, *, executable=None, timeout=10):
    """Run the real scheduler and return its parsed JSON result."""
    if algorithm not in ALGORITHMS:
        raise SimulationError("Choose a supported scheduling algorithm.")
    if algorithm == "rr":
        quantum = _integer(quantum, 1, "Round Robin quantum")
    elif quantum is not None:
        raise SimulationError("Only Round Robin accepts a time quantum.")
    workload = normalize_workload(rows)
    # Each RR dispatch consumes a full quantum or finishes its process. The sum
    # bounds execution intervals before coalescing, plus at most one idle gap
    # per process. Other policies dispatch at completions or arrival events.
    if algorithm == "rr" and sum(
            (row["burst"] + quantum - 1) // quantum for row in workload) > MAX_RR_SLICES:
        raise SimulationError(
            f"Round Robin allows at most {MAX_RR_SLICES:,} time slices. "
            "Increase the quantum or shorten the bursts."
        )
    path = executable_path(executable)
    if sys.platform.startswith("linux") and executable is None and not os.environ.get("MINIOS_BIN"):
        try:
            ensure_linux_engine(ROOT, path)
        except BuildError as exc:
            raise SimulationError(str(exc)) from exc
    if not path.is_file():
        raise SimulationError(f"Engine executable was not found at {path}. Build it or set MINIOS_BIN.")
    args = [str(path), algorithm]
    if quantum is not None:
        args.append(str(quantum))
    stdin = "".join(" ".join(str(row[field]) for field in FIELDS) + "\n" for row in workload)
    if not _SIMULATION_SLOTS.acquire(timeout=1):
        raise SimulationError("The simulator is busy. Try again shortly.")
    try:
        completed = subprocess.run(
            args, input=stdin, capture_output=True, encoding="utf-8",
            errors="replace", timeout=timeout, cwd=ROOT, shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SimulationError(
            f"{ALGORITHMS[algorithm][0]} timed out after {timeout:g} seconds. "
            "Try fewer processes or a larger Round Robin quantum."
        ) from exc
    except OSError as exc:
        raise SimulationError(f"Could not start the engine at {path} ({exc}).") from exc
    finally:
        _SIMULATION_SLOTS.release()
    if completed.returncode:
        detail = completed.stderr.strip()[:500] or "No diagnostic was produced."
        raise SimulationError(f"The engine exited with code {completed.returncode}. {detail}")
    if len(completed.stdout.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise SimulationError("The simulation result exceeded the 512 KiB output limit.")
    return _decode(completed.stdout, algorithm, quantum, workload)
