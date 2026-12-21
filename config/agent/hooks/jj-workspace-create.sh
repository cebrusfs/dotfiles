#!/usr/bin/env bash
# Claude WorktreeCreate hook. Only hand an untouched workspace to automatic cleanup.
set -euo pipefail

payload=$(jq -ces 'select(length == 1) | .[0]')
cwd=$(jq -er '.cwd | strings | select(startswith("/") and (test("[[:cntrl:]]") | not))' <<<"$payload")
name=$(jq -er '.name | strings | select(test("\\A[a-zA-Z0-9_-]+\\z"))' <<<"$payload")

cd "$cwd"
home=$(cd -P "$HOME" && pwd)
root="$home/working/jj-workspaces"
if [ -L "$home/working" ] || [ -L "$root" ]; then
    echo "Refusing a symlinked jj workspace root" >&2
    exit 1
fi
mkdir -p "$root"
chmod 0700 "$root"
# A delayed removal for a reused name must never target the new checkout.
ws=$(mktemp -d "$root/$(basename "$cwd")-$name-XXXXXXXX")
if ! jj workspace add --name="$name" "$ws" >&2; then
    rmdir "$ws" 2>/dev/null || true
    exit 1
fi

# Record the initial revision before the worker can edit. Keep the receipt
# in jj metadata so it cannot become a tracked project file.
cd -P "$ws"
initial=$(jj --ignore-working-copy log -r @ --no-graph -T commit_id)
if [ -f .git ] && [ ! -L .git ]; then
    cp .git .jj/claude-gitfile
fi
jq -n --arg name "$name" --arg path "$PWD" --arg initial "$initial" \
    '{name: $name, path: $path, initial: $initial}' >.jj/claude-worktree.json
printf '%s\n' "$PWD"
