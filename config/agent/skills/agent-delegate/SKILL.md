---
name: agent-delegate
description: Use before delegating to native or cross-provider workers, or when resuming, checking or cancelling their work. Covers routing, review and Claude and Codex CLI recipes.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/agent-delegate/**)
  - Read(~/**/config/agent/skills/agent-delegate/**)
---

# agent-delegate

Apply the [global delegation policy](../../global.md#delegation) first.

## Choose the work

Use existing tools for deterministic work. Keep cheap one-offs inline and
tightly coupled steps with one owner. Delegate independently checkable
outcomes when parallelism, isolated context or a second opinion pays for
the handoff. Settle shared contracts before parallel edits.

## Routes

- Prefer native workers for host-specific tools or shared context.
  Antigravity's native route remains unverified.
- For portable tasks, weigh capability and handoff cost against current
  capacity and reset times. Reserve capacity for integration. If usage is
  unknown or stale, choose by task fit. Never spend extra to equalize usage.
- For an authorized external worker, follow the target's
  [Codex CLI](references/codex-cli.md) or [Claude CLI](references/claude-cli.md)
  recipe. Check the login method first. If the route needs separate billing
  or is unavailable, choose an authorized alternative or work inline.

## Model selection

| Work | Codex model and effort | Claude alias |
|---|---|---|
| Simple extraction only | `gpt-6-luna` low | `haiku` |
| Other clear, checkable batches (e.g. labeling, fixture edits) | `gpt-6-luna` high | `haiku` |
| Bounded implementation, research, fact checks | `gpt-6.2-sol` medium | `sonnet` |
| Independent review or second opinion | `gpt-6.2-sol` xhigh | `opus` |
| Beyond Sol (e.g. a cross-service investigation) | `gpt-6.3-astra` explicit effort | — |

Check the running client's selectors. Set the model and any listed effort
explicitly where supported to avoid inheriting the lead's settings.
Keep ambiguous decisions and reviews off Luna and Haiku. Return exceptions
for judgment instead of rerunning the whole batch. Compare cost per accepted
result, including context, retries and verification, before claiming savings.

## Handoff

Give the worker the goal, read-only scope or bounded write set, acceptance
criteria and evidence to return. Share only needed inputs, never credentials.
Include the worker role because a CLI may load the lead's instructions.

> You are a worker. Stay within scope. Return evidence, assumptions and
> blockers to the lead. Leave delegation, decisions, VCS writes (including
> commits), external actions, user communication and durable lessons to the
> lead.

Keep reviews read-only. Supply exact revisions and paths or a scoped diff
(`jj diff` in jj repos). Check against requirements or challenge a specific
assumption. Request reproducible findings or counterexamples. For blind
review, start fresh without prior verdicts or inherited history.

## Run and recover

- Keep sandbox and approval controls in force. Workers cannot expand their
  authority. Use [separate verified workspaces](../jj/references/workspaces.md)
  for concurrent writers, even on disjoint files. One writer may use the
  lead's checkout while the lead does not edit.
- Wait for blocking results. Run independent work in the background while
  making progress elsewhere. Give each CLI run a fresh private directory
  under `$TMPDIR` for its brief, logs and result.
- Track each job's scope, workspace, base and session ID. Use its host
  handle to check, wait or cancel. Bound waits. After the run stops, resume
  by exact ID only if the task, scope, workspace and base still match.
  Otherwise start fresh.
- If a worker stalls or fails, stop or isolate it and inspect partial
  changes before taking over. Diagnose the cause and recover only unfinished
  work. On user cancellation, stop the affected jobs without retrying.

## Verification

The lead integrates results and verifies the current state against the
original goal. For batches, reconcile input IDs across accepted, failed
and unresolved items. Report missing required checks or reviews. Only
the lead applies durable lessons through `learn`.
