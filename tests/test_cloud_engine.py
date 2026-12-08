"""Checks for the public workload limits and Linux engine build lifecycle."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dashboard import build_engine, engine


def process(pid=1, burst=2):
    return dict(pid=pid, arrival=0, burst=burst, priority=0)


class LimitTests(unittest.TestCase):
    def test_workload_limit_boundary(self):
        rows = [process(pid) for pid in range(1, engine.MAX_PROCESSES + 1)]
        self.assertEqual(len(engine.normalize_workload(rows)), engine.MAX_PROCESSES)
        with self.assertRaisesRegex(engine.SimulationError, "at most 100"):
            engine.normalize_workload(rows + [process(engine.MAX_PROCESSES + 1)])

    def test_round_robin_limit_uses_rounded_slices_per_process(self):
        with patch("dashboard.engine.subprocess.run") as run:
            with self.assertRaisesRegex(engine.SimulationError, "Increase the quantum"):
                engine.run_simulation(
                    [process(1, 5999), process(2, 1)], "rr", 2, executable=Path(sys.executable)
                )
        run.assert_not_called()

    def test_round_robin_accepts_exact_slice_limit(self):
        result = engine.run_simulation([process(burst=engine.MAX_RR_SLICES)], "rr", 1)
        self.assertEqual(result["busy_time"], engine.MAX_RR_SLICES)

    def test_oversized_response_is_rejected_before_json_parsing(self):
        response = subprocess.CompletedProcess([], 0, stdout=" " * (engine.MAX_OUTPUT_BYTES + 1), stderr="")
        with patch("dashboard.engine.subprocess.run", return_value=response):
            with self.assertRaisesRegex(engine.SimulationError, "output limit"):
                engine.run_simulation([process()], "fcfs", executable=Path(sys.executable))

    def test_busy_server_does_not_launch_another_engine(self):
        with patch("dashboard.engine._SIMULATION_SLOTS") as slots, patch(
                "dashboard.engine.subprocess.run") as run:
            slots.acquire.return_value = False
            with self.assertRaisesRegex(engine.SimulationError, "busy"):
                engine.run_simulation([process()], "fcfs", executable=Path(sys.executable))
            run.assert_not_called()
            slots.release.assert_not_called()

    def test_linux_default_build_error_is_reported(self):
        with patch.dict(os.environ, clear=True), patch(
                "dashboard.engine.sys.platform", "linux"), patch(
                "dashboard.engine.ensure_linux_engine",
                side_effect=build_engine.BuildError("compiler failed")):
            with self.assertRaisesRegex(engine.SimulationError, "compiler failed"):
                engine.run_simulation([process()], "fcfs")

    def test_linux_override_never_attempts_compilation(self):
        with TemporaryDirectory() as directory, patch(
                "dashboard.engine.sys.platform", "linux"), patch(
                "dashboard.engine.ensure_linux_engine") as build, patch.dict(
                os.environ, {"MINIOS_BIN": str(Path(directory) / "missing")}):
            with self.assertRaisesRegex(engine.SimulationError, "not found"):
                engine.run_simulation([process()], "fcfs")
            build.assert_not_called()


class BuildTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.binary = self.root / "build" / "minios"
        (self.root / "src").mkdir()
        for source in build_engine.SOURCE_FILES:
            (self.root / source).touch()

        # File locking itself is exercised by the real Linux integration test.
        lock = patch("dashboard.build_engine._build_lock", side_effect=lambda path: nullcontext())
        lock.start()
        self.addCleanup(lock.stop)

    def build(self):
        build_engine.ensure_linux_engine(self.root, self.binary)

    def test_build_reuses_current_binary_and_rebuilds_stale_binary(self):
        def compile_candidate(args, **kwargs):
            self.assertEqual(args[:-1], ["g++", "-std=c++11", "-O2", "-Wall", "-Wextra",
                                        "-Wpedantic", "src/main.cpp", "src/scheduler.cpp", "-o"])
            self.assertEqual(kwargs["cwd"], self.root)
            self.assertEqual(kwargs["timeout"], build_engine.BUILD_TIMEOUT)
            self.assertFalse(kwargs["shell"])
            candidate = Path(args[-1])
            self.assertNotEqual(candidate.parent, self.binary.parent)
            candidate.write_text("compiled", encoding="utf-8")
            candidate.chmod(0o755)
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        with patch("dashboard.build_engine.subprocess.run", side_effect=compile_candidate) as compiler:
            self.build()
            self.assertEqual(self.binary.read_text(encoding="utf-8"), "compiled")
            self.build()
            self.assertEqual(compiler.call_count, 1)
            os.utime(self.binary, (1000, 1000))
            self.build()
            self.assertEqual(compiler.call_count, 2)

    def test_failed_rebuild_preserves_old_binary(self):
        self.binary.parent.mkdir()
        self.binary.write_text("known version", encoding="utf-8")
        self.binary.chmod(0o755)
        os.utime(self.binary, (1000, 1000))
        response = subprocess.CompletedProcess([], 1, stdout="", stderr="syntax error")
        with patch("dashboard.build_engine.subprocess.run", return_value=response):
            with self.assertRaisesRegex(build_engine.BuildError, "syntax error"):
                self.build()
        self.assertEqual(self.binary.read_text(encoding="utf-8"), "known version")
        self.assertFalse(list(self.binary.parent.glob(".minios-build-*")))

    def test_missing_compiler(self):
        with patch("dashboard.build_engine.subprocess.run", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(build_engine.BuildError, "g\\+\\+ was not found"):
                self.build()

    def test_compiler_timeout(self):
        failure = subprocess.TimeoutExpired("g++", build_engine.BUILD_TIMEOUT)
        with patch("dashboard.build_engine.subprocess.run", side_effect=failure):
            with self.assertRaisesRegex(build_engine.BuildError, "exceeded"):
                self.build()


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("g++"),
                     "Requires Linux with g++ and flock")
class LinuxBuildIntegrationTests(unittest.TestCase):
    def test_concurrent_cold_start_publishes_one_real_engine(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(engine.ROOT / "src", root / "src")
            binary = root / "build" / "minios"
            with patch("dashboard.build_engine.subprocess.run", wraps=subprocess.run) as compiler:
                with ThreadPoolExecutor(max_workers=4) as threads:
                    list(threads.map(lambda _: build_engine.ensure_linux_engine(root, binary), range(4)))
                self.assertEqual(compiler.call_count, 1)
            for algorithm in engine.ALGORITHMS:
                quantum = 2 if algorithm == "rr" else None
                result = engine.run_simulation([process()], algorithm, quantum, executable=binary)
                self.assertEqual(result["processes"][0]["completion"], 2)
