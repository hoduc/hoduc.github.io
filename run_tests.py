import argparse
import importlib.util
import os
import socket
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import List, Optional

from playwright.sync_api import sync_playwright


@dataclass
class TestResult:
    test_id: int
    title: str
    status: str  # "PASS" | "FAIL" | "SKIP"
    duration_s: float
    detail: str = ""


def load_regression_module(repo_root: Path):
    module_path = repo_root / "tests" / "test_planner_regression.py"
    if not module_path.exists():
        raise FileNotFoundError(f"Could not find regression module at {module_path}")

    spec = importlib.util.spec_from_file_location("test_planner_regression", module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not create module spec for {module_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex((host, port)) == 0


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        # Suppress per-request HTTP spam during test runs.
        pass


@contextmanager
def managed_static_server(root: Path, host: str = "127.0.0.1", port: int = 8000, verbose: bool = False):
    if _is_port_open(host, port):
        if verbose:
            print(f"Reusing existing server on http://{host}:{port}")
        yield False
        return

    handler = partial(QuietHandler if not verbose else SimpleHTTPRequestHandler, directory=str(root))
    server = ThreadingHTTPServer((host, port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    if verbose:
        print(f"Started local static server on http://{host}:{port}")
    try:
        yield True
    finally:
        server.shutdown()
        server.server_close()
        if verbose:
            print(f"Stopped local static server on http://{host}:{port}")


def _supports_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _colorize(text: str, code: str, enabled: bool) -> str:
    return f"\033[{code}m{text}\033[0m" if enabled else text


def print_summary(results: List[TestResult]) -> None:
    use_color = _supports_color()
    passed = sum(1 for r in results if r.status == "PASS")
    failed = [r for r in results if r.status == "FAIL"]
    skipped = sum(1 for r in results if r.status == "SKIP")

    line = "=" * 68
    print(f"\n{line}")
    print(
        f"TEST SUMMARY: {passed} passed, {len(failed)} failed, "
        f"{skipped} skipped ({len(results)} total)"
    )
    print(line)

    for r in results:
        if r.status == "PASS":
            badge = _colorize("[PASS]", "92", use_color)
        elif r.status == "FAIL":
            badge = _colorize("[FAIL]", "91", use_color)
        else:
            badge = _colorize("[SKIP]", "93", use_color)

        meta = f"{r.duration_s:.2f}s"
        if r.detail:
            meta = f"{meta} — {r.detail}"
        print(f"  {badge} Test {r.test_id}: {r.title} ({meta})")

    if failed:
        ids = " ".join(str(r.test_id) for r in failed)
        print("\nRe-run failed tests:")
        print(f"  .\\.venv\\Scripts\\python.exe .\\run_tests.py --test {ids} --verbose")
    print(line)


def run_suite(
    reg,
    repo_root: Path,
    selected_tests: Optional[List[int]] = None,
    verbose: bool = False,
    port: int = 8000,
) -> List[TestResult]:
    selected_set = set(selected_tests) if selected_tests else None
    results: List[TestResult] = []

    with managed_static_server(repo_root, host="127.0.0.1", port=port, verbose=verbose):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            ctx = {
                "playwright": p,
                "browser": browser,
                "context": context,
                "page": page,
                "selected_tests": selected_set,
            }

            try:
                for num in sorted(reg.TEST_REGISTRY.keys()):
                    title, fn = reg.TEST_REGISTRY[num]

                    if selected_set is not None and num not in selected_set:
                        results.append(TestResult(num, title, "SKIP", 0.0, "filtered"))
                        continue

                    if verbose:
                        print(f"\n--- Running Test {num}: {title} ---")

                    start = time.perf_counter()
                    try:
                        fn(ctx)
                        elapsed = time.perf_counter() - start
                        results.append(TestResult(num, title, "PASS", elapsed))
                    except Exception as exc:
                        elapsed = time.perf_counter() - start
                        msg = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
                        results.append(TestResult(num, title, "FAIL", elapsed, msg))
                        if verbose:
                            print(f"FAIL: Test {num} - {title}: {msg}")
            finally:
                browser.close()

    return results


def main() -> int:
    repo_root = Path(__file__).resolve().parent
    reg = load_regression_module(repo_root)

    parser = argparse.ArgumentParser(
        description="Run Playwright regression tests for posts/planning-road-trip.html"
    )
    parser.add_argument(
        "--test",
        type=int,
        nargs="+",
        choices=sorted(reg.TEST_REGISTRY.keys()),
        help="Run only specific test number(s), e.g. --test 3 or --test 3 5",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print per-test start/failure headers and server lifecycle logs",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Local static server port (default: 8000)",
    )
    args = parser.parse_args()

    results: List[TestResult] = []
    try:
        results = run_suite(
            reg=reg,
            repo_root=repo_root,
            selected_tests=args.test,
            verbose=args.verbose,
            port=args.port,
        )
    finally:
        if results:
            print_summary(results)

    return 1 if any(r.status == "FAIL" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())