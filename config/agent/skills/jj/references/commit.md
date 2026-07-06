# Writing a jj commit message

Check the selected diff and follow the active repository's commit-message
conventions. By default, keep the first line within 72 characters including
the component, with no trailing period.

When `@` contains only the completed topic:

```bash
jj commit -m "docs: correct the setup command"
```

For a less obvious change, use stdin to preserve paragraph breaks.

```bash
jj describe --stdin <<'MSG' && jj new
jj: preserve workspaces with ignored files

Snapshots can omit ignored files. Cleanup now leaves those workspaces
for review.
MSG
```

After a split, squash or amendment, check the final diff against its
message. Update stale descriptions and flag unexpected empty changes.
