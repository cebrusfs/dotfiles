# Splitting a jj Commit (Non-Interactive)

> **Purpose:** carve an already-mixed `@` into separate commits. **Recovery path** — prefer
> committing incrementally. Use only when concerns are *already* tangled in
> one commit.

For existing owners, use [stack amendments](#stack-amendments).
The workflow below splits independent topics into new commits.

Use `jj restore` to populate new commits from the original — no TUI needed.

## Workflow

**1. Recon:** `jj diff --stat -r <COMMIT>` — plan logical units.

**2. Create new commits on the parent:**
```bash
jj new <PARENT> -m "component: first topic"
jj restore --from <COMMIT> path/to/file   # whole file
# partial: restore whole file, then revert unwanted blocks in-editor
jj new -m "component: second topic"
jj restore --from <COMMIT> other/file
```

**3. Verify equivalence:** `jj diff --from <COMMIT> --to @` must be empty.

**4. Cleanup:**
```bash
jj bookmark set <name> -r @   # re-point if needed
jj abandon <COMMIT>
```

## Why sticky junk stays at the leaf (`@`), not the base
A `private:` commit can't be pushed, and jj refuses to push *any descendant* of it (pushing
a descendant would require pushing the private one). So junk parked at the base would make
all work above it unpushable. Keep junk in `@` (the leaf): it has no descendants, work
commits sit below it and don't carry it as an ancestor, so they push cleanly.

## Stack amendments

One file can contain lines from several topics. A path-based squash can
move later work into an earlier commit and cause conflicts in descendants.

- **Several known owners.** Start from a clean descendant, make the review
  edits once and run `jj absorb` when the last changes to those lines
  identify their owners. It routes hunks to the closest matching mutable
  ancestors. Inspect `jj op show -p`, the affected commits and the source
  diff. Keep ambiguous leftovers as one visible fixup until ownership is
  clear. For misrouted edits see [recovery](recovery.md#bad-review-fix-distribution).
- **Cross-cutting or independently reviewable fix.** Keep one fixup at the
  stack tip and skip absorption.
- **Several commits going into one ancestor.** Squash the one closest to
  that ancestor first to avoid transient conflicts in intervening commits.
