#!/bin/sh
# Install the hooks that keep the private planning submodule in sync. Idempotent;
# run once per clone. scripts/setup-planning.sh calls this.
set -eu
root=$(git rev-parse --show-toplevel)
hooks=$(git rev-parse --git-path hooks)
case "$hooks" in
  /*) ;;
  *) hooks="$root/$hooks" ;;
esac
mkdir -p "$hooks"
for hook in pre-commit pre-push; do
  ln -sf "$root/scripts/git-hooks/$hook" "$hooks/$hook"
done
echo "installed planning hooks in $hooks"
