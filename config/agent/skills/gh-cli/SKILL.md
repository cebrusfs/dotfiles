---
name: gh-cli
description: >-
  Manage GitHub issues using `gh` CLI — CRUD, labels, native dependencies, sub-issues. Use this skill whenever you need to create, list, view, close, or manage GitHub issues, track task dependencies, manage epics, or link parent/child issues — even if the user just says "create a task", "what's blocking this", or "show me open issues".
allowed-tools:
  - Read(~/.claude/skills/gh-cli/**)
  - Read(~/**/config/agent/skills/gh-cli/**)
---

# gh-cli

## Prerequisites
- `gh auth status` — must be authenticated
- Run from inside the repository (scripts use `{owner}/{repo}` context)

## Codex Sandbox Auth Recovery
- If `gh auth status`, any `gh ...` command, or `scripts/gh_issue.sh` fails with `The token ... is invalid` inside Codex, do not immediately tell the user to run `gh auth login`; first consider sandboxed network/auth reachability problems.
- Remember that `web_search = "live"` only affects the agent's web-search tool; it does not grant network access to spawned CLI commands. Some `gh` failures caused by blocked command network can look like invalid-token or auth failures.
- If the command is necessary for the user's request and fails with an invalid token, missing token, not authenticated, credential/keyring, network, or credential helper error, request a one-command sandbox escalation for the same command. Use `sandbox_permissions: "require_escalated"` with a justification such as: `gh may need GitHub network/keyring access outside the current sandbox; allow running this command outside the sandbox?`
- Keep the escalation narrow: only the command needed for the user's current request. For repeated reads, prefer a subcommand prefix such as `["gh", "issue", "view"]` or `["gh", "pr", "check"]`; avoid a broad `["gh"]` prefix rule.
- Write commands still need explicit user instruction before they are run or retried outside the sandbox.
- If the escalated retry also fails with the same auth/token error, then treat the credential as genuinely unavailable or invalid and ask the user to refresh authentication.

## Rules
- Always `--json` when reading; on create/edit always pass `--title` and a body
  flag (see [Body Files](#body-files)) so `gh` never opens an interactive prompt.
- Use `scripts/gh_issue.sh` for dependencies and sub-issues — `gh issue` has no native support
- Dependency and sub-issue requests must be written to GitHub issue metadata with the CLI script, not only described in the issue body, checklist, or comments.
- sub-issue = hierarchy (epic→task); blocked-by = sequential ordering. Don't conflate
- Write actions (create/edit/close/comment/label/assign, dependency changes, sub-issue changes, PR creation) still require explicit user instruction.

## Body Files

Every text-bearing write (`gh issue create/edit/comment`,
`gh pr create/edit/comment`, `gh pr review`) takes its body from
`--body-file <file>`, written with the agent's file-writing tool and kept
local unless the user asks to commit it. Inline `--body` / `-b` is only for
one short line of letters, digits, spaces, and `. , : ; ! ? - _ /`; anything
else (quotes, Markdown, links, code, `$`, backticks, backslashes, other shell
metacharacters, or newlines) goes in a file, because the shell interprets it
inside an argument. Never build the body inside the `gh` argument with a
heredoc, command substitution, `printf`, `echo`, or `cat`.

```bash
gh issue comment 123 --body-file <comment.md>
gh pr create --title "..." --body-file <body.md>
gh pr comment 123 --body-file <comment.md>
```

## CRUD

```bash
gh issue create  --title "..." --body-file <body.md> [--label "bug"] [--assignee "@me"]
gh issue list    --state open --limit 20 --json number,title,state,labels,assignees
gh issue view    123 --json title,body,state,labels
gh issue edit    123 --title "..." --body-file <body.md> --add-label "bug" --remove-label "needs-triage"
gh issue close   123 --reason completed   # or: not_planned
gh issue reopen  123
```

## Extended Operations (`scripts/gh_issue.sh`)

The script lives in `scripts/` beside this SKILL.md. Resolve it against the
directory this skill was loaded from (the host reports that directory when it
loads the skill), so a user-level install and a repository-vendored copy each
run their own script.

This skill pre-approves no Bash command: raw `gh` reads use the host's inspection rules, and the helper script and every write go through its normal review.

```bash
S=<skill-dir>/scripts/gh_issue.sh   # <skill-dir>: the directory holding this SKILL.md

# Full thread dump — body + all comments, multiple issues in one GraphQL call
$S --dump  <issue_num...>

# JSON reads
$S --list-blocked-by   <issue>          # → [{number,title,state}]
$S --list-blocking     <issue>          # → [{number,title,state}]
$S --list-sub-issues   <issue>          # → [{number,title,state}]
$S --show-parent       <issue>          # → {parent, sub_issues_summary}

# Rich multi-issue view (single GraphQL call)
$S --relations  <issue_num...>          # parent/sub-issues/blockedBy
$S --report     [limit=20]              # compact: "#N [STATE] title [labels]"
$S --report     [limit=20] --human      # Markdown table (for display to user)

# Writes (support multiple targets)
$S --add-dependency    <issue> <blocker...>
$S --remove-dependency <issue> <blocker...>
$S --add-sub-issue     <parent> <child...>
$S --remove-sub-issue  <parent> <child...>
```

Each issue has at most one parent. Re-parent = remove old, then add new.

## Creating Issues With Relations

When creating tickets that have dependencies or parent/child relationships:

1. Create every needed issue with `gh issue create --title "..." --body-file <body.md>`.
2. Write relationships into GitHub metadata with `scripts/gh_issue.sh`.
3. Verify with `--relations`, `--list-blocked-by`, `--list-blocking`, or `--show-parent`.

```bash
# #12 cannot start until #7 and #9 are done.
$S --add-dependency 12 7 9

# #15 and #16 are child tasks under epic #3.
$S --add-sub-issue 3 15 16
```

Dependency direction: `--add-dependency <issue> <blocker...>` means `<issue>` is blocked by each `<blocker>`.

## Reference
Advanced filtering, jq patterns, GraphQL, PR queries: `examples/issues_metadata_examples.md`

## Issue resolution flow
This skill covers issue CRUD and metadata only. When a repo's agent guide or
skills define their own implementation workflow, that workflow owns the
plan → implement → verify → close loop and its close semantics (such as
auto-close via `Closes #N`); do not manually `gh issue close` around it.
