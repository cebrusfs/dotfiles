# jj workspaces for writable workers

Use [agent-delegate](../../agent-delegate/SKILL.md) for authorization, worker
selection and isolation. The lead owns workspace operations.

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
receives a name and no revision. The [jj default](https://docs.jj-vcs.dev/latest/cli-reference/#jj-workspace-add)
selects the closest immutable ancestors and can omit all unpushed work.
Use `isolation: "worktree"` only if the configured revset resolves to the
chosen ID. Otherwise create the workspace explicitly.

```bash
revset=$(jj config get revsets.workspace-add) || exit 1
native=$(jj log -r "$revset" --no-graph -T 'commit_id ++ "\n"') || exit 1
[ "$native" = "${base:?}" ] || exit 1
```

For native isolation, have the worker compare
`jj --ignore-working-copy log -r '@-' --no-graph -T commit_id` with the
brief before editing. Stop on a mismatch or failed check.

## Explicit workspace

Set `name` to a unique workspace name and `ws` to a new path under
`~/.claude/worktrees/`. Run from the lead checkout.

```bash
case "${name:?set a workspace name}" in *[!A-Za-z0-9_-]*) exit 1;; esac
case "${ws:?choose a path}" in "$HOME/.claude/worktrees/"?*) ;; *) exit 1;; esac
jj workspace add -r "${base:?select a commit ID}" --name "$name" "$ws" || exit 1
```

Check the name, path and parent before dispatch. For a hook-created
workspace, check the returned name and path before integration.

```bash
ws=$(cd "$ws" && pwd -P) || exit 1
case "$ws" in "$HOME/.claude/worktrees/"?*) ;; *) exit 1;; esac
[ -e "$ws/.jj" ] || exit 1
[ "$(jj workspace root --name "${name:?}")" = "$ws" ] || exit 1
[ "$(jj -R "$ws" workspace root)" = "$ws" ] || exit 1
[ "$(jj -R "$ws" log -r '@-' --no-graph -T 'commit_id')" = "${base:?}" ] || exit 1
```

For a Codex CLI worker use the [launch recipe](../../agent-delegate/references/codex-cli.md)
with `repo=$ws`. Check for a colocated `.git` in the new checkout.

## Integration and cleanup

Wait for the worker and any other writers to stop. Claude Code
[keeps hook-created worktrees](https://code.claude.com/docs/en/hooks#worktreeremove)
after subagent and workflow runs. When a removal event does fire, the
[hook](../../../hooks/jj-workspace-remove.sh) requires a matching creation
record, the original empty revision and a matching file inventory. Review
retained, legacy and manually created workspaces in the lead checkout.

Recheck the name and path as above. Inspect the worker's commits since the
chosen base, `jj -R "$ws" st`, its diff and the files on disk. An empty tip
can follow a new commit. Integrate and verify the result, and preserve any
untracked or ignored files separately. The jj snapshot can omit them.

Only with removal authorized and the registration still matching, run
`jj workspace remove -- "$name"` from the lead checkout. Stop on any failure
or uncertainty. Never fall back to recursive deletion.
