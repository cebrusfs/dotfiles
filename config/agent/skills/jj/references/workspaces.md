# jj workspaces for writable workers

Follow the active delegation and isolation rules. The lead owns workspace
operations.

## Select and verify the base

Choose a single revision (`target`) with the required changes and no
unrelated private work. For example, use the relevant unpushed topic if
the worker needs it, or `trunk()` for an independent upstream task.
Inspect the history before choosing `@-`. Keep the base stable until
integration. Resolve it in the lead checkout and include the full ID in
the brief.

```bash
base=$(jj log -r "${target:?select a revision}" --no-graph -T 'commit_id ++ "\n"') || exit 1
case "$base" in '' | *[!0-9a-f]*) exit 1;; esac
```

Claude's native [WorktreeCreate](https://code.claude.com/docs/en/hooks#worktreecreate-input)
receives a name and no revision (it creates under `~/working/jj-workspaces`).
The [jj default](https://docs.jj-vcs.dev/latest/cli-reference/#jj-workspace-add)
selects the closest immutable ancestors and can omit unpushed work. Use
`isolation: "worktree"` only if `revsets.workspace-add` resolves to `base`;
otherwise create the workspace explicitly.

```bash
revset=$(jj config get revsets.workspace-add) || exit 1
native=$(jj log -r "$revset" --no-graph -T 'commit_id ++ "\n"') || exit 1
[ "$native" = "${base:?}" ] || exit 1
```

For native isolation, have the worker compare
`jj --ignore-working-copy log -r '@-' --no-graph -T commit_id` with the
brief before editing. Stop on a mismatch or failed check.

## Explicit workspace

Create workspaces under `~/working/jj-workspaces` (override via
`JJ_WORKSPACES_DIR`), non-hidden and outside every repo working tree.
`jj-guard.py` checks only literal destinations and skips unexpanded variables
such as `"$ws"` below, so confirm yourself that an overridden parent is outside
every repo. Keep repo-internal dotfile edits (`.env*`, `.github/*`,
`.agents/*`) on the lead so dotfile guardrails do not stall workers. Run from
the lead checkout.

```bash
case "${name:?set a workspace name}" in *[!A-Za-z0-9_-]*) exit 1;; esac
workspace_parent="${JJ_WORKSPACES_DIR:-$HOME/working/jj-workspaces}"
case "$workspace_parent" in /*) ;; *) exit 1;; esac
case "/$workspace_parent/" in */.*) exit 1;; esac
mkdir -p "$workspace_parent" && chmod 0700 "$workspace_parent" || exit 1
workspace_parent=$(cd "$workspace_parent" && pwd -P) || exit 1
case "/$workspace_parent/" in */.*) exit 1;; esac
ws="$workspace_parent/$(basename "$PWD")-$name"
jj workspace add -r "${base:?select a commit ID}" --name "$name" -- "$ws" || exit 1
```

Check the name, path and parent before dispatch. For a hook-created workspace,
use its returned name and path and the canonical directory configured for it.

```bash
ws=$(cd "$ws" && pwd -P) || exit 1
case "$ws" in "${workspace_parent:?}"/?*) ;; *) exit 1;; esac
[ -e "$ws/.jj" ] || exit 1
[ "$(jj workspace root --name "${name:?}")" = "$ws" ] || exit 1
[ "$(jj -R "$ws" workspace root)" = "$ws" ] || exit 1
[ "$(jj -R "$ws" log -r '@-' --no-graph -T 'commit_id')" = "${base:?}" ] || exit 1
```

Follow the active worker launch recipe with the verified workspace as
`repo=$ws`. Keep its sandbox, approval profile and write scope in force.
For Codex CLI, add `--skip-git-repo-check` if the workspace lacks a colocated
`.git`.

## Integration and cleanup

Wait for the worker and any other writers to stop. Claude Code
[keeps hook-created worktrees](https://code.claude.com/docs/en/hooks#worktreeremove)
after subagent and workflow runs. Check the configured hook's cleanup
conditions and review retained workspaces in the lead checkout.

Recheck the name and path as above. Inspect the worker's commits since the
chosen base, `jj -R "$ws" st`, its diff and the files on disk. An empty tip
can follow a new commit. Integrate and verify the result, and preserve any
untracked or ignored files separately. The jj snapshot can omit them.

Only with removal authorized and the registration still matching, run
`jj workspace remove -- "$name"` from the lead checkout. Stop on any failure
or uncertainty. Never fall back to recursive deletion.
