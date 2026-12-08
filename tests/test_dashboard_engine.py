"""Integration tests against the compiled MiniOS executable."""

import csv
import io
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from dashboard.engine import ALGORITHMS, SimulationError, run_simulation
from dashboard.workloads import random_workload

WORKLOAD = [
    {"pid": 9, "arrival": 2, "burst": 4, "priority": 2},
    {"pid": 2, "arrival": 3, "burst": 1, "priority": 0},
]


class DashboardEngineTests(unittest.TestCase):
    def test_all_six_policies(self):
        expected = {
            "fcfs": [(0, 2, None), (2, 6, 9), (6, 7, 2)],
            "sjf": [(0, 2, None), (2, 6, 9), (6, 7, 2)],
            "priority": [(0, 2, None), (2, 6, 9), (6, 7, 2)],
            "rr": [(0, 2, None), (2, 4, 9), (4, 5, 2), (5, 7, 9)],
            "srtf": [(0, 2, None), (2, 3, 9), (3, 4, 2), (4, 7, 9)],
            "preemptive-priority": [(0, 2, None), (2, 3, 9), (3, 4, 2), (4, 7, 9)],
        }
        for key in ALGORITHMS:
            with self.subTest(algorithm=key):
                quantum = 2 if key == "rr" else None
                result = run_simulation(WORKLOAD, key, quantum)
                self.assertEqual(result.get("quantum"), quantum)
                self.assertEqual(
                    [(row["start"], row["end"], row["pid"]) for row in result["timeline"]],
                    expected[key],
                )
                self.assertEqual([row["pid"] for row in result["processes"]], [9, 2])
                self.assertEqual(result["idle_time"], 2)
                self.assertEqual(result["busy_time"], 5)
                self.assertAlmostEqual(result["throughput"], 2 / 7)
                self.assertEqual(result["context_switches"], len(expected[key]) - 2)

    def test_seeded_workload(self):
        self.assertEqual(random_workload(42, 5), random_workload(42, 5))
        self.assertNotEqual(random_workload(42, 5), random_workload(43, 5))
        self.assertEqual(len(run_simulation(random_workload(42, 5), "sjf")["processes"]), 5)

    def test_invalid_inputs(self):
        for rows in ([], WORKLOAD + WORKLOAD, [{**WORKLOAD[0], "burst": 1.5}],
                     [{**WORKLOAD[0], "arrival": None}], [{**WORKLOAD[0], "priority": 2**31}]):
            with self.subTest(rows=rows), self.assertRaises(SimulationError):
                run_simulation(rows, "fcfs")
        with self.assertRaisesRegex(SimulationError, "quantum"):
            run_simulation(WORKLOAD, "rr", 0)

    def test_missing_executable(self):
        with self.assertRaisesRegex(SimulationError, "not found"):
            run_simulation(WORKLOAD, "fcfs", executable=Path("build/no-such-engine"))

    def test_timeout(self):
        with patch("dashboard.engine.subprocess.run", side_effect=subprocess.TimeoutExpired("minios", 1)):
            with self.assertRaisesRegex(SimulationError, "timed out"):
                run_simulation(WORKLOAD, "fcfs", timeout=1)

    def test_nonzero_exit(self):
        response = subprocess.CompletedProcess([], 1, stdout="", stderr="Engine diagnostic")
        with patch("dashboard.engine.subprocess.run", return_value=response):
            with self.assertRaisesRegex(SimulationError, "code 1.*Engine diagnostic"):
                run_simulation(WORKLOAD, "fcfs")

    def test_invalid_response(self):
        for output in ("not JSON", "{}", '{"algorithm":"fcfs","processes":[]}'):
            response = subprocess.CompletedProcess([], 0, stdout=output, stderr="")
            with self.subTest(output=output), patch("dashboard.engine.subprocess.run", return_value=response):
                with self.assertRaisesRegex(SimulationError, "unexpected JSON"):
                    run_simulation(WORKLOAD, "fcfs")


try:
    from dashboard.presentation import comparison, gantt, results_csv
except ModuleNotFoundError as exc:
    if exc.name != "plotly":
        raise
    gantt = None


@unittest.skipIf(gantt is None, "Dashboard dependencies are required for presentation checks")
class DashboardPresentationTests(unittest.TestCase):
    def test_charts_and_export_use_engine_results(self):
        fcfs = run_simulation(WORKLOAD, "fcfs")
        rr = run_simulation(WORKLOAD, "rr", 2)
        timeline = gantt(rr)
        idle = next(trace for trace in timeline.data if trace.name == "Idle")
        self.assertEqual(tuple(idle.base), (0,))
        self.assertEqual(tuple(idle.x), (2,))
        self.assertEqual(tuple(comparison([fcfs, rr]).data[-1].y), (1, 2))
        rows = list(csv.DictReader(io.StringIO(results_csv([fcfs, rr]))))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[-1]["completion"], "5")
        self.assertEqual(rows[-1]["quantum"], "2")
