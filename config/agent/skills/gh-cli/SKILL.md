---
name: gh-cli
description: >-
  Use gh for GitHub issues, labels, dependencies, epics, sub-issues, and issue
  reports. Also use for posting issue or PR text with the GitHub CLI.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/gh-cli/**)
  - Read(~/**/config/agent/skills/gh-cli/**)
---

# gh-cli

Run in the target repository or specify `-R OWNER/REPO` for issue and PR
commands. Use `--json` for reads. Each write needs explicit user authorization,
including any standing grant for that exact workflow and action. Loading this
skill grants none. Follow the repository's close rules (`Closes #N` where
specified).

## Issues

Supply a title and body on creation. Edit only the requested fields.
A failed create can still leave an issue, and a batch can partly succeed.
After an error or ambiguous result, check what landed and retry only the
missing authorized operations. Avoid a routine second read on clear success.

```bash
gh issue list --state open --limit 20 --json number,title,state,labels,assignees
gh issue view 12 --json title,body,state,labels
gh issue create --title "Fix export" --body-file "$body_file" --label bug --assignee @me
gh issue edit 12 --add-label bug --remove-label needs-triage
```

## Relationships

Write links as GitHub metadata. Hierarchy groups work, while dependencies
specify ordering. Use full issue URLs for cross-repository links.

```bash
gh issue view 12 --json parent,subIssues,subIssuesSummary,blockedBy,blocking

# Issue 12 waits for 7 and 9.
gh issue edit 12 --add-blocked-by 7,9
gh issue edit 12 --remove-blocked-by 7

# Link during creation when the referenced issues exist.
gh issue create --title "Fix export" --body-file "$body_file" --parent 3 --blocked-by 7,9
```

- A child has one parent. Both `--parent` and `--add-sub-issue` can replace it.
  Compare the existing parent URL, skip an existing match and confirm a move
  if the request doesn't cover replacing the current parent.
- For `subIssues`, `blockedBy` and `blocking`, compare the length of `nodes`
  with `totalCount` before claiming a complete list. See
  [relationship edits, pagination, reports and PR queries](examples/issues_metadata_examples.md).

## Body Files

For bodies on `gh issue create/edit/comment` and
`gh pr create/edit/comment/review`, use `--body-file "$body_file"`. Write
the file with the agent's file-writing tool and keep it local unless asked
to commit it. Inline `--body` / `-b` is only for one short line of letters,
digits, spaces and `. , : ; ! ? - _ /`. Put links, Markdown, code, quotes,
shell metacharacters and multiline text in a file. Never build the body
inside the argument using a heredoc, command substitution, `printf`, `echo`
or `cat`.

## Codex sandbox recovery

Network and keyring restrictions can look like invalid credentials. For a
necessary command that fails this way, request a one-command escalation
(`sandbox_permissions: "require_escalated"`) with a justification. Keep any
reusable prefix specific to a read subcommand such as `gh issue view`.
Escalation does not authorize a write or a blind retry. If authentication
still fails, check the active account with `gh auth status --active --hostname HOST`
before suggesting a login refresh.
