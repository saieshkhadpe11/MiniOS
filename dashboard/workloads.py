"""Demonstration workloads and a reproducible process generator."""

from random import Random

from dashboard.engine import FIELDS

SAMPLES = {
    "CPU idle periods": (
        "fcfs", ((1, 2, 4, 2), (2, 3, 2, 1), (3, 11, 3, 3), (4, 12, 2, 0)),
    ),
    "Short jobs preempt": (
        "srtf", ((1, 0, 10, 3), (2, 2, 4, 2), (3, 3, 1, 1), (4, 6, 2, 0)),
    ),
    "Priority takes control": (
        "preemptive-priority", ((1, 0, 8, 3), (2, 1, 5, 1), (3, 2, 3, 0), (4, 2, 2, 2)),
    ),
    "Round Robin rotation": (
        "rr", ((1, 0, 7, 0), (2, 0, 4, 0), (3, 2, 5, 0), (4, 4, 2, 0)),
    ),
}


def sample_workload(name):
    algorithm, rows = SAMPLES[name]
    return algorithm, [dict(zip(FIELDS, row)) for row in rows]


def random_workload(seed, count):
    rng = Random(seed)
    return [
        dict(pid=pid, arrival=rng.randint(0, 2 * count),
             burst=rng.randint(1, 12), priority=rng.randint(0, 5))
        for pid in range(1, count + 1)
    ]
