"""Launcher for the Integrated Inventory & POS System.

Usage:
    python run.py
"""

from __future__ import annotations

import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INVENTORY_URL = "http://127.0.0.1:8001"
POS_URL = "http://127.0.0.1:8002"


def resolve_python() -> str:
    """Prefer the project's .venv Python if available, otherwise use sys.executable."""
    candidates = [
        ROOT / ".venv" / "Scripts" / "python.exe",
        ROOT / ".venv" / "bin" / "python",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return sys.executable


def wait_for_service(url: str, name: str, timeout: float = 15.0) -> None:
    """Wait until a service's /api/health endpoint responds with HTTP 200."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.25)
    raise RuntimeError(f"{name} at {url} failed to start within {timeout:.0f}s.")


def main() -> int:
    python_exe = resolve_python()
    print("Starting Inventory Management...")
    inv_proc = subprocess.Popen(
        [python_exe, "-m", "uvicorn", "inventory_service.app:app", "--host", "127.0.0.1", "--port", "8001", "--log-level", "warning"],
        cwd=str(ROOT),
    )

    print("Starting Point of Sale Terminal...")
    pos_proc = subprocess.Popen(
        [python_exe, "-m", "uvicorn", "pos_service.app:app", "--host", "127.0.0.1", "--port", "8002", "--log-level", "warning"],
        cwd=str(ROOT),
    )

    def shutdown(*_args) -> None:
        print("\nStopping services...")
        for proc in (pos_proc, inv_proc):
            if proc.poll() is None:
                proc.terminate()
        for proc in (pos_proc, inv_proc):
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, shutdown)

    try:
        wait_for_service(INVENTORY_URL, "Inventory Service")
        wait_for_service(POS_URL, "POS Service")
        print("\nSystem is running:")
        print(f"  Inventory : {INVENTORY_URL}")
        print(f"  POS       : {POS_URL}")
        print("\nPress Ctrl+C to stop.\n")

        while True:
            if inv_proc.poll() is not None:
                print(f"Inventory Service exited unexpectedly (code {inv_proc.returncode}).")
                shutdown()
                return inv_proc.returncode or 1
            if pos_proc.poll() is not None:
                print(f"POS Service exited unexpectedly (code {pos_proc.returncode}).")
                shutdown()
                return pos_proc.returncode or 1
            time.sleep(1.0)
    except KeyboardInterrupt:
        shutdown()
        return 0
    except Exception as exc:
        print(f"Startup error: {exc}", file=sys.stderr)
        shutdown()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
