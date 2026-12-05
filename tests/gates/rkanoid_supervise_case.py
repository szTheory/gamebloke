"""Cancel a real rkanoid watchdog and check its worker descendants and scratch."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def cancellation_case(watchdog, directory, signum, leader_exits=False):
    label = signum.name + ("-after-leader-exit" if leader_exits else "")
    workspace = directory / label
    workspace.mkdir()
    marker = workspace / "pids"
    stub = workspace / "worker"
    stub.write_text("""#!/bin/sh
mkdir -p "${1#*=}/source"
(
  if [ "$3" = exited ]; then
    trap '' TERM
  fi
  touch "$2.ready"
  exec sleep 10
) &
child=$!
while [ ! -f "$2.ready" ]; do sleep 0.01; done
printf '%s %s\\n' "$$" "$child" > "$2.tmp"
mv "$2.tmp" "$2"
if [ "$3" = exited ]; then
  exit 0
fi
wait "$child"
""")
    stub.chmod(0o700)
    process = subprocess.Popen(
        [sys.executable, "-I", str(watchdog), str(workspace), "8", str(stub), str(marker),
         "exited" if leader_exits else "running"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    pids = []
    try:
        deadline = time.monotonic() + 3
        while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert marker.is_file(), f"{label}: worker did not start"
        pids = [int(part) for part in marker.read_text().split()]
        assert len(pids) == 2
        if leader_exits:
            while True:
                try:
                    os.kill(pids[0], 0)
                except ProcessLookupError:
                    break
                assert time.monotonic() < deadline, "leader did not exit"
                time.sleep(0.02)
            assert process.poll() is None, "watchdog exited while its descendant was still alive"
        assert list(workspace.glob("homebrew-rkanoid-*/source")), "stub never wrote into scratch"
        process.send_signal(signum)
        # The worker and its sleep child inherit this pipe. A surviving
        # process would hold it open until the ten-second sleep completes.
        output, _ = process.communicate(timeout=3)
        assert process.returncode == 128 + signum, output
        assert "route_passes=0 stage=worker checks_not_run=unknown-after-worker-cancelled" in output
        assert "worker: worker-cancelled" in output
        assert not list(workspace.glob("homebrew-rkanoid-*"))
    except BaseException:
        if pids:
            try:
                os.killpg(pids[0], signal.SIGKILL)
            except ProcessLookupError:
                pass
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
        process.communicate(timeout=9)
        raise
    print(f"rkanoid-supervise-controls: {label} stopped the process group and removed scratch")


for signum in (signal.SIGTERM, signal.SIGINT):
    cancellation_case(Path(sys.argv[1]), Path(sys.argv[2]), signum)
cancellation_case(Path(sys.argv[1]), Path(sys.argv[2]), signal.SIGTERM, leader_exits=True)
