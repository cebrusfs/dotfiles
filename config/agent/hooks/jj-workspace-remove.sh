#!/usr/bin/env bash
# Claude WorktreeRemove hook. Leave anything we cannot prove disposable for review.
set -euo pipefail

refuse() {
    echo "Keeping Claude workspace: $1" >&2
    exit 1
}

ws=$(jq -ers 'select(length == 1) | .[0].worktree_path | strings |
    select(startswith("/") and (test("[[:cntrl:]]") | not))') || refuse "invalid worktree path"
home=$(cd -P "$HOME" && pwd)
[ "${ws%/*}" = "$home/working/jj-workspaces" ] &&
    [ ! -L "$home/working" ] && [ ! -L "$home/working/jj-workspaces" ] &&
    [ ! -L "$ws" ] || refuse "unexpected path"
[ -e "$ws" ] || exit 0
cd -P "$ws" || refuse "inaccessible directory"
[ "$PWD" = "$ws" ] && [ -d .jj ] && [ ! -L .jj ] || refuse "invalid workspace root"

receipt=.jj/claude-worktree.json
[ -f "$receipt" ] && [ ! -L "$receipt" ] || refuse "missing creation record"
name=$(jq -er --arg path "$ws" 'select(.path == $path) | .name | strings |
    select(test("\\A[a-zA-Z0-9_-]+\\z"))' "$receipt") || refuse "invalid creation record"
initial=$(jq -er '.initial | strings | select(test("\\A[a-f0-9]+\\z"))' "$receipt") || refuse "missing initial revision"
if [ -e .git ] || [ -L .git ] || [ -e .jj/claude-gitfile ] || [ -L .jj/claude-gitfile ]; then
    for file in .git .jj/claude-gitfile; do
        [ -f "$file" ] && [ ! -L "$file" ] || refuse "changed Git metadata"
    done
    cmp -s .git .jj/claude-gitfile || refuse "changed Git metadata"
fi
registered=$(jj --ignore-working-copy workspace list -T 'if(current_workspace, name ++ " " ++ root)')
[ "$registered" = "$name $ws" ] || refuse "workspace registration changed"

# A clean tip alone could hide new commits. Snapshot without updating a stale
# checkout, then require the exact original revision.
revision=$(jj --config snapshot.auto-update-stale=false log -r @ --no-graph -T 'if(empty && !conflict, commit_id)')
[ "$revision" = "$initial" ] || refuse "changed revision or working copy"

# jj snapshots omit ignored files. Compare the complete on-disk inventory
# with tracked paths, including dotfiles and names containing newlines.
tracked=$(jj --ignore-working-copy file list -T '"./" ++ path ++ "\0"' | LC_ALL=C sort -z | shasum -a 256)
disk=$(find . \( -path ./.jj -o -path ./.git \) -prune -o \( ! -type d -o -empty \) -print0 |
    LC_ALL=C sort -z | shasum -a 256)
[ "$disk" = "$tracked" ] || refuse "extra or missing files"

# Native removal checks the repo and unlinks colocated Git worktrees.
cd "$home"
jj -R "$ws" --config snapshot.auto-update-stale=false workspace remove -- "$name" >&2
[ ! -e "$ws" ] && [ ! -L "$ws" ] || refuse "jj did not remove the directory"
