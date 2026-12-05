#!/bin/sh
# Preserve Phase 12's exact fast selectors, then check the admitted ARM route.
set -eu

usage() {
  printf '%s\n' 'usage: scripts/verify-phase37-fast.sh [--bin DIR] [--receipt PATH]' >&2
  exit 2
}

bin_dir=${PHASE37_FAST_BIN:-build/ci}
receipt=${PHASE37_LOCAL_RECEIPT:-}
while [ "$#" -gt 0 ]; do
  case $1 in
    --bin)
      [ "$#" -ge 2 ] || usage
      bin_dir=$2
      [ -n "$bin_dir" ] || usage
      shift 2
      ;;
    --receipt)
      [ "$#" -ge 2 ] || usage
      receipt=$2
      [ -n "$receipt" ] || usage
      shift 2
      ;;
    -*) usage ;;
    *) usage ;;
  esac
done

repo_root=$(CDPATH= cd "$(dirname "$0")/.." && pwd -P)
case $bin_dir in
  /*) ;;
  *) bin_dir="$repo_root/$bin_dir" ;;
esac
if [ -z "$receipt" ]; then
  run_id=$(date -u +%Y%m%dT%H%M%SZ)-$$
  receipt="$repo_root/private/phase37-verified-improvement/evidence/run-$run_id/local-fast.json"
fi
case $receipt in
  /*) ;;
  *) receipt="$repo_root/$receipt" ;;
esac
run_id=$(date -u +%Y%m%dT%H%M%SZ)-$$
build_dir="$repo_root/build/gamebloke-phase37-fast-$run_id"

python3 -B "$repo_root/tests/gates/phase37_arm.py" preflight
python3 -B "$repo_root/tests/gates/phase37_arm.py" fast \
  --bin "$bin_dir" --build-dir "$build_dir" --receipt "$receipt"
