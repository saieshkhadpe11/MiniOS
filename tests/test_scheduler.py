import json
import os
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BINARY = ROOT / "build" / ("minios.exe" if os.name == "nt" else "minios")
BINARY = Path(os.environ.get("MINIOS_BIN", str(DEFAULT_BINARY))).resolve()
WORKLOAD = "1 2 6 3\n2 3 3 2\n3 4 1 1\n4 15 2 0\n"


def run_cli(args, workload):
    return subprocess.run(
        [str(BINARY), *args], input=workload, text=True,
        capture_output=True, timeout=10,
    )


class SchedulerTests(unittest.TestCase):
    def schedule(self, args, workload=WORKLOAD):
        completed = run_cli(args, workload)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, "")
        result = json.loads(completed.stdout)
        self.assertEqual(result["algorithm"], args[0])
        if args[0] == "rr":
            self.assertEqual(result["quantum"], int(args[1]))
        return result

    def assert_schedule(self, args, intervals, metrics, switches):
        result = self.schedule(args)
        self.assertEqual(
            result["timeline"],
            [{"start": 0, "end": 2, "pid": None}]
            + [{"start": start, "end": end, "pid": pid} for start, end, pid in intervals]
            + [{"start": 12, "end": 15, "pid": None}, {"start": 15, "end": 17, "pid": 4}],
        )
        rows = [tuple(map(int, line.split())) for line in WORKLOAD.splitlines()]
        self.assertEqual(
            result["processes"],
            [dict(zip(("pid", "arrival", "burst", "priority", "completion", "waiting",
                       "turnaround", "response"), row + values))
             for row, values in zip(rows, metrics + [(17, 0, 2, 0)])],
        )
        self.assertEqual(result["elapsed_time"], 17)
        self.assertEqual(result["busy_time"], 12)
        self.assertEqual(result["idle_time"], 5)
        self.assertEqual(result["context_switches"], switches)
        self.assertAlmostEqual(result["cpu_utilization"], 1200 / 17)
        self.assertAlmostEqual(result["throughput"], 4 / 17)

    def test_fcfs(self):
        self.assert_schedule(
            ["fcfs"], [(2, 8, 1), (8, 11, 2), (11, 12, 3)],
            [(8, 0, 6, 0), (11, 5, 8, 5), (12, 7, 8, 7)], 2,
        )

    def test_sjf(self):
        self.assert_schedule(
            ["sjf"], [(2, 8, 1), (8, 9, 3), (9, 12, 2)],
            [(8, 0, 6, 0), (12, 6, 9, 6), (9, 4, 5, 4)], 2,
        )

    def test_round_robin(self):
        self.assert_schedule(
            ["rr", "2"], [(2, 4, 1), (4, 6, 2), (6, 7, 3),
                          (7, 9, 1), (9, 10, 2), (10, 12, 1)],
            [(12, 4, 10, 0), (10, 4, 7, 1), (7, 2, 3, 2)], 5,
        )

    def test_nonpreemptive_priority(self):
        self.assert_schedule(
            ["priority"], [(2, 8, 1), (8, 9, 3), (9, 12, 2)],
            [(8, 0, 6, 0), (12, 6, 9, 6), (9, 4, 5, 4)], 2,
        )

    def test_srtf(self):
        self.assert_schedule(
            ["srtf"], [(2, 3, 1), (3, 4, 2), (4, 5, 3), (5, 7, 2), (7, 12, 1)],
            [(12, 4, 10, 0), (7, 1, 4, 0), (5, 0, 1, 0)], 4,
        )

    def test_preemptive_priority(self):
        self.assert_schedule(
            ["preemptive-priority"],
            [(2, 3, 1), (3, 4, 2), (4, 5, 3), (5, 7, 2), (7, 12, 1)],
            [(12, 4, 10, 0), (7, 1, 4, 0), (5, 0, 1, 0)], 4,
        )

    def test_priority_and_burst_rankings_diverge(self):
        workload = "8 0 4 9\n6 1 7 -2\n5 1 1 0\n"
        expected = {
            "sjf": [8, 5, 6],
            "priority": [8, 6, 5],
            "srtf": [8, 5, 8, 6],
            "preemptive-priority": [8, 6, 5, 8],
        }
        for algorithm, pids in expected.items():
            with self.subTest(algorithm=algorithm):
                result = self.schedule([algorithm], workload)
                self.assertEqual([item["pid"] for item in result["timeline"]], pids)

    def test_simultaneous_arrivals_and_equal_ranks(self):
        workload = "4 1 2 0\n9 0 3 0\n2 1 2 0\n"
        expected = [{"start": 0, "end": 3, "pid": 9},
                    {"start": 3, "end": 5, "pid": 4},
                    {"start": 5, "end": 7, "pid": 2}]
        for args in (["fcfs"], ["sjf"], ["rr", "3"], ["priority"],
                     ["srtf"], ["preemptive-priority"]):
            with self.subTest(args=args):
                result = self.schedule(args, workload)
                self.assertEqual(result["timeline"], expected)
                self.assertEqual([row["pid"] for row in result["processes"]], [4, 9, 2])

    def test_round_robin_fast_forwards_to_quantum_boundary(self):
        result = self.schedule(["rr", "3"], "1 0 12 0\n2 7 1 0\n")
        self.assertEqual(result["timeline"], [
            {"start": 0, "end": 9, "pid": 1},
            {"start": 9, "end": 10, "pid": 2},
            {"start": 10, "end": 13, "pid": 1},
        ])

    def test_large_times_and_uncontested_round_robin(self):
        result = self.schedule(["rr", "1"], "3 2147483647 2147483647 0\n")
        self.assertEqual(result["timeline"], [
            {"start": 0, "end": 2147483647, "pid": None},
            {"start": 2147483647, "end": 4294967294, "pid": 3},
        ])
        self.assertEqual(result["processes"][0]["completion"], 4294967294)
        self.assertEqual(result["context_switches"], 0)
        self.assertEqual(result["cpu_utilization"], 50)

    def test_invalid_workloads(self):
        for workload in ("", " \n", "1 0 1", "1 0 1 0 extra", "0 0 1 0",
                         "-1 0 1 0", "1 -1 1 0", "1 0 0 0", "1 0 -1 0",
                         "1 0 1 0\n1 0 2 0", "1 0 1.5 0", "1 2147483648 1 0",
                         "1 0 1 -9223372036854775809"):
            with self.subTest(workload=workload):
                result = run_cli(["fcfs"], workload)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("Error: "))

    def test_invalid_arguments(self):
        for args in ([], ["unknown"], ["rr"], ["rr", "0"], ["rr", "-1"],
                     ["rr", "1ms"], ["rr", "2147483648"], ["fcfs", "1"],
                     ["fcfs", "0"], ["rr", "1", "2"]):
            with self.subTest(args=args):
                result = run_cli(args, WORKLOAD)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("Error: "))


if __name__ == "__main__":
    unittest.main()
