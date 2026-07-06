---
name: jj
description: >-
  Use before editing a jj repository or rewriting its history. Covers working-copy flow, topic amendments, non-interactive commits and splits, conflict resolution, and recovery. Routine read-only probes do not require it.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/jj/**)
  - Read(~/**/config/agent/skills/jj/**)
---

# jj

Follow the active user and repository VCS rules. Before editing, check
`jj st` and inspect `jj log -r 'trunk()..@'` for an existing unpushed owner.
This range can include unrelated work. Wait for concurrent edits to the
same working copy or overlapping history before rewriting it.

For workers barred from VCS writes, the lead runs these checks in the
worker's workspace before dispatch and inspects the diff after it stops.
Ordinary jj commands can snapshot edits. Workers can verify the assigned
revision with `jj --ignore-working-copy log` and inspect files directly.

On resume, confirm the workspace, topic and remaining diff. Sync only when
authorized and needed. A successful pull can leave conflicts. After a sync,
recheck ownership and [resolve conflicts](references/recovery.md#conflict-resolution-non-interactive)
in the affected stack.

- **One existing owner.** From a clean descendant use
  `jj squash --into <owner> -u`. With unrelated changes in `@`, append
  `-- <task-files>` only for files whose changes all belong to that owner.
  For mixed hunks or multiple owners, see
  [amendments](#amending-commits-in-a-stack).
- **New topic.** Start in an empty `@` and describe it in place. To keep
  unrelated changes at the leaf, use
  `jj split -m "<component>: <title>" -- <task-files>` for separable files.
  `jj commit` leaves an empty `@`. Use `jj new` to leave a populated change
  behind or start from another base.

Keep commands non-interactive. Use `-m` for messages or `jj describe --stdin`
for a body. Use `-u` only when keeping the destination description and
discarding the source description is intended. Otherwise supply the combined
message. Verify the final diff and the unselected remainder.

## Amending commits in a stack

Never infer ownership from filenames. For multiple owners, use `jj absorb`
only from a clean descendant when line provenance identifies the owners.
Keep ambiguous leftovers visible. For the inspection and ordering rules see
[stack amendments](references/split.md#stack-amendments).

## References

- [Commit messages](references/commit.md)
- [Mixed changes](references/split.md)
- [Conflict resolution, races and rollback](references/recovery.md).
  Use `jj resolve --list` to inspect conflicts. Bare `jj resolve` opens an
  editor. Confirm discard targets in `jj log` and report the operation ID.
- [Worker workspaces](references/workspaces.md). Choose the base before
  dispatch and verify it and the workspace root before any edits.
