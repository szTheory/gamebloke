#!/bin/sh
# Offline docker stand-in for the Phase 44 tests: runs the sibling Python stub.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 -B "$here/phase44_docker_stub.py" "$@"
