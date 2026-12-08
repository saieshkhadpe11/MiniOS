"""Build the bundled C++ engine atomically on Linux."""

from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep

SOURCE_FILES = ("src/main.cpp", "src/scheduler.cpp", "src/scheduler.h")
BUILD_TIMEOUT = 45
LOCK_TIMEOUT = 50


class BuildError(Exception):
    """A build failure that can be reported by the dashboard."""


@contextmanager
def _build_lock(path):
    # Linux flock covers both Streamlit session threads and separate app processes.
    import fcntl

    with path.open("a+b") as lock:
        deadline = monotonic() + LOCK_TIMEOUT
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if monotonic() >= deadline:
                    raise BuildError("Timed out waiting for another MiniOS build. Try again.")
                sleep(0.1)
        yield  # Closing the descriptor releases the lock, including on exceptions.


def _is_current(binary, source_times):
    try:
        return (binary.is_file() and os.access(binary, os.X_OK)
                and binary.stat().st_mtime_ns >= max(source_times))
    except FileNotFoundError:
        return False


def ensure_linux_engine(root: Path, binary: Path) -> None:
    """Build missing or stale binaries, preserving the last build if compilation fails."""
    sources = [root / name for name in SOURCE_FILES]
    try:
        source_times = [source.stat().st_mtime_ns for source in sources]
        if _is_current(binary, source_times):
            return
        binary.parent.mkdir(parents=True, exist_ok=True)
        with _build_lock(binary.with_suffix(".lock")):
            source_times = [source.stat().st_mtime_ns for source in sources]
            if _is_current(binary, source_times):
                return
            with TemporaryDirectory(prefix=".minios-build-", dir=binary.parent) as directory:
                candidate = Path(directory) / binary.name
                args = ["g++", "-std=c++11", "-O2", "-Wall", "-Wextra", "-Wpedantic",
                        "src/main.cpp", "src/scheduler.cpp", "-o", str(candidate)]
                try:
                    completed = subprocess.run(
                        args, cwd=root, capture_output=True, encoding="utf-8",
                        errors="replace", timeout=BUILD_TIMEOUT, shell=False,
                    )
                except FileNotFoundError as exc:
                    raise BuildError("g++ was not found. Install the compiler listed in packages.txt.") from exc
                except subprocess.TimeoutExpired as exc:
                    raise BuildError(f"Compiling MiniOS exceeded {BUILD_TIMEOUT} seconds.") from exc
                if completed.returncode:
                    detail = completed.stderr.strip()[:1000] or "No compiler diagnostic was produced."
                    raise BuildError(f"Compilation failed (exit {completed.returncode}). {detail}")
                if not candidate.is_file() or not os.access(candidate, os.X_OK):
                    raise BuildError("The compiler did not produce an executable.")
                if source_times != [source.stat().st_mtime_ns for source in sources]:
                    raise BuildError("MiniOS sources changed during compilation. Run the simulation again.")
                candidate.replace(binary)
    except OSError as exc:
        raise BuildError(f"Unable to build MiniOS: {exc}") from exc
