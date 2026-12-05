"""Bound the POSIX rkanoid worker and own its scratch directory."""

import os
import signal
import subprocess
import sys
import tempfile
import time


def signal_group(pgid, signum):
    try:
        os.killpg(pgid, signum)
    except ProcessLookupError:
        return False
    except OSError as exc:
        raise OSError(f"worker group signal {signum}: {exc}") from exc
    return True


def stop_group(pgid, worker):
    if signal_group(pgid, signal.SIGTERM):
        time.sleep(0.2)
        worker.poll()
        signal_group(pgid, signal.SIGKILL)


def run_worker(bin_dir, timeout, cmake, worker_args):
    cancelled = 0

    def cancel(signum, _frame):
        nonlocal cancelled
        cancelled = signum

    signal.signal(signal.SIGINT, cancel)
    signal.signal(signal.SIGTERM, cancel)
    with tempfile.TemporaryDirectory(prefix="homebrew-rkanoid-", dir=bin_dir) as scratch:
        worker = subprocess.Popen(
            [cmake, f"-D_GBL_RKANOID_WORKER_DIR={scratch}", *worker_args],
            start_new_session=True,
        )
        pgid = worker.pid
        deadline = time.monotonic() + timeout
        while not cancelled:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                status = worker.wait(timeout=min(remaining, 0.1))
            except subprocess.TimeoutExpired:
                continue
            if cancelled:
                break
            # A CMake worker can exit after its command fails while a
            # descendant still holds a pipe or can write to scratch.
            if not signal_group(pgid, 0):
                return status
            time.sleep(min(remaining, 0.05))
        stop_group(pgid, worker)
        worker.wait()
    # Report only after workers can no longer write and scratch was removed.
    reason = "worker-cancelled" if cancelled else "worker-timeout"
    print(f"homebrew-rkanoid: route_passes=0 stage=worker checks_not_run=unknown-after-{reason}",
          file=sys.stderr)
    print(f"homebrew-rkanoid: worker: {reason}", file=sys.stderr)
    return 128 + cancelled if cancelled else 124


if __name__ == "__main__":
    bin_dir, timeout, cmake, *worker_args = sys.argv[1:]
    try:
        status = run_worker(os.path.abspath(bin_dir), float(timeout), cmake, worker_args)
    except OSError as exc:
        print("homebrew-rkanoid: route_passes=0 stage=worker "
              "checks_not_run=unknown-after-worker-error", file=sys.stderr)
        print(f"homebrew-rkanoid: worker: {exc}", file=sys.stderr)
        status = 1
    sys.exit(status)
