#!/bin/sh
# Guard the private planning layout: .planning must be a git submodule gitlink
# and no tracked file may live under it. A public clone without the submodule
# still passes; the gitlink is part of the tree.
#
# Exit 0 when the layout is correct, 1 on a finding, 2 on a usage error.
set -eu
LC_ALL=C
export LC_ALL

root=$(git rev-parse --show-toplevel 2>/dev/null) || {
  echo 'planning: not-a-git-repository' >&2
  exit 2
}
cd "$root"

entry=$(git ls-files -s -- .planning)
mode=$(printf '%s\n' "$entry" | cut -d' ' -f1)
case "$mode" in
  160000) ;;
  *)
    echo "planning: .planning is not a submodule gitlink (mode '${mode:-none}')" >&2
    exit 1
    ;;
esac

if git ls-files -- '.planning/*' | grep -q .; then
  echo 'planning: tracked files exist under .planning/' >&2
  exit 1
fi

exit 0
