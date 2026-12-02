"""Bound the POSIX rkanoid worker and own its scratch directory."""

import os
import signal
import subprocess
import sys
import tempfile


def run_worker(bin_dir, timeout, cmake, worker_args):
    with tempfile.TemporaryDirectory(prefix="homebrew-rkanoid-", dir=bin_dir) as scratch:
        worker = subprocess.Popen(
            [cmake, f"-D_GBL_RKANOID_WORKER_DIR={scratch}", *worker_args],
            start_new_session=True,
        )
        try:
            return worker.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            worker.wait()
    # Report only after workers can no longer write and scratch was removed.
    print("homebrew-rkanoid: route_passes=0 stage=worker "
          "checks_not_run=unknown-after-worker-timeout", file=sys.stderr)
    print("homebrew-rkanoid: worker: worker-timeout", file=sys.stderr)
    return 124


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
