import argparse
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path


def find_python(repo_root: Path) -> Path:
    candidates = [
        repo_root / ".venv" / "Scripts" / "python.exe",  # Windows
        repo_root / ".venv" / "bin" / "python",         # macOS / Linux
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return Path(sys.executable)


def wait_for_port(host: str, port: int, proc: subprocess.Popen, timeout_s: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(
                f"http.server exited early (code {proc.returncode}). Is port {port} already in use?"
            )
        try:
            with socket.create_connection((host, port), timeout=0.25):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"Timed out waiting for http.server on {host}:{port}")


def stream_server_logs(pipe) -> None:
    try:
        for line in iter(pipe.readline, ""):
            print(f"[http.server] {line.rstrip()}", flush=True)
    finally:
        pipe.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run planner regression suite against local http.server.")
    parser.add_argument("--test", type=int, default=0, help="Run a single test number (e.g., 3)")
    parser.add_argument("--port", type=int, default=8000, help="Local server port (default: 8000)")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Stream http.server stdout/stderr logs while tests run",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    python_exe = find_python(repo_root)
    test_script = repo_root / "tests" / "test_planner_regression.py"

    if args.verbose:
        server_kwargs = {
            "cwd": str(repo_root),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "bufsize": 1,
        }
    else:
        server_kwargs = {
            "cwd": str(repo_root),
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }

    if os.name == "nt":
        server_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    server = subprocess.Popen(
        [str(python_exe), "-m", "http.server", str(args.port)],
        **server_kwargs,
    )

    log_thread = None
    if args.verbose and server.stdout is not None:
        log_thread = threading.Thread(target=stream_server_logs, args=(server.stdout,), daemon=True)
        log_thread.start()

    exit_code = 1
    try:
        wait_for_port("127.0.0.1", args.port, server)
        cmd = [str(python_exe), str(test_script)]
        if args.test > 0:
            cmd += ["--test", str(args.test)]
        completed = subprocess.run(cmd, cwd=str(repo_root))
        exit_code = completed.returncode
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
        if log_thread is not None:
            log_thread.join(timeout=1)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())