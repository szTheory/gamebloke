"""Cancel a real rkanoid watchdog and check its worker descendants and scratch."""

from pathlib import Path
import signal
import subprocess
import sys
import time


def cancellation_case(watchdog, directory, signum):
    workspace = directory / signum.name
    workspace.mkdir()
    marker = workspace / "pids"
    stub = workspace / "worker"
    stub.write_text("""#!/bin/sh
mkdir -p "${1#*=}/source"
sleep 10 &
child=$!
printf '%s %s\\n' "$$" "$child" > "$2.tmp"
mv "$2.tmp" "$2"
wait "$child"
""")
    stub.chmod(0o700)
    process = subprocess.Popen(
        [sys.executable, "-I", str(watchdog), str(workspace), "8", str(stub), str(marker)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        deadline = time.monotonic() + 3
        while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert marker.is_file(), f"{signum.name}: worker did not start"
        pids = [int(part) for part in marker.read_text().split()]
        assert len(pids) == 2
        assert list(workspace.glob("homebrew-rkanoid-*/source")), "stub never wrote into scratch"
        process.send_signal(signum)
        # The worker and its sleep child inherit this pipe. A surviving
        # process would hold it open until the ten-second sleep completes.
        output, _ = process.communicate(timeout=3)
        assert process.returncode == 128 + signum, output
        assert "route_passes=0 stage=worker checks_not_run=unknown-after-worker-cancelled" in output
        assert "worker: worker-cancelled" in output
        assert not list(workspace.glob("homebrew-rkanoid-*"))
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
            process.communicate(timeout=9)
    print(f"rkanoid-supervise-controls: {signum.name} stopped the process group and removed scratch")


for signum in (signal.SIGTERM, signal.SIGINT):
    cancellation_case(Path(sys.argv[1]), Path(sys.argv[2]), signum)
