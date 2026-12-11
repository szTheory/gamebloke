#!/bin/sh
# Commit pending planning changes inside the private .planning submodule and
# stage the updated gitlink in the parent repository.
#
#   scripts/planning-sync.sh          commit inside .planning, stage the gitlink
#   scripts/planning-sync.sh --check  exit 1 when something would be committed
#
# A public clone has no initialized submodule; both modes then do nothing, so
# the public repository works without access to the private planning repo.
set -eu
LC_ALL=C
export LC_ALL

# A pre-commit hook runs with GIT_INDEX_FILE (and sometimes GIT_DIR) pointing at
# the parent repository. Clear them so the submodule commands use its own index.
unset GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE

root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
planning="$root/.planning"

[ -e "$planning/.git" ] || exit 0
git -C "$planning" rev-parse --git-dir >/dev/null 2>&1 || exit 0

if ! planning_status=$(git -C "$planning" status --porcelain); then
  echo "planning-sync: cannot read the planning repository" >&2
  exit 1
fi

if [ "${1-}" = "--check" ]; then
  [ -n "$planning_status" ] && exit 1
  exit 0
fi

if [ -n "$planning_status" ]; then
  git -C "$planning" add -A
  git -C "$planning" commit -q -m "chore(planning): sync working state"
fi
git -C "$root" add -- .planning
