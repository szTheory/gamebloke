#!/bin/sh
# Set up the private planning submodule and the hooks that keep it in sync.
#
#   scripts/setup-planning.sh
#
# A public clone does not have access to the private planning repository. The
# script reports that and still installs the hooks; the code repository builds
# and tests without .planning.
set -eu
root=$(git rev-parse --show-toplevel)
cd "$root"

if [ -e .planning/.git ]; then
  echo "planning submodule already present"
else
  if git submodule update --init -- .planning; then
    echo "planning submodule initialized"
  else
    echo "planning submodule unavailable (private repository access required)" >&2
  fi
fi

if [ -e .planning/.git ]; then
  # Owner-local material (library inventory, captures, machine notes) is kept
  # here and ignored by the planning repository.
  mkdir -p .planning/local
fi
sh scripts/install-git-hooks.sh
