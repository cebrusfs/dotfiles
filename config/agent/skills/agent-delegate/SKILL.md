---
name: agent-delegate
description: For the lead when dispatching, checking, resuming or cancelling native or cross-provider workers.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/agent-delegate/**)
  - Read(~/**/config/agent/skills/agent-delegate/**)
---

# agent-delegate

Apply the [global delegation policy](../../global.md#delegation) first.

## Choose the work

Use tools for deterministic work. Keep cheap or tightly coupled tasks
inline. Delegate when parallelism, isolation or a second opinion pays
for coordination. Assign one owner per checkable outcome. Batch items
with the same acceptance rule. Agree on shared contracts before edits.

Start fresh for self-contained tasks and blind reviews. Omit prior verdicts
from blind reviews. Fork only when the shared history is needed, in scope
and compatible with the worker's model and tools.

## Routes

- Prefer native workers for shared context or host tools. In Claude Code,
  consider a [workflow](https://code.claude.com/docs/en/workflows) when
  coordinating a large batch would crowd the lead's context.
- Cross providers when task fit, independent judgment or capacity justifies
  the handoff. Check [plan limits](references/plan-limits.md) only when
  they could change the decision. Reserve room for integration. Never spend
  extra to balance usage.
- For an authorized [Codex CLI](references/codex-cli.md) or
  [Claude CLI](references/claude-cli.md) worker, verify subscription login.
  Reuse recent evidence in the same session and launch environment. Recheck
  after account or environment changes or auth errors. If uncertain or
  separately billed, use an authorized alternative or work inline.

## Model selection

Prefer `gpt-6.2-sol` medium or `sonnet` for routine work. For independent
review, favor Sol xhigh or `opus`. Use `gpt-6.3-astra` when the task exceeds
Sol's capabilities. Choose supported settings for the task. Specify effort
when it matters, especially when changing models.

The lead may choose `gpt-6-luna` or `haiku` only for very large batches
with automated acceptance checks for every item. Keep judgment calls and
reviews on the standard routes.

## Handoff

Give the role, outcome, scope (read-only or named writes), acceptance
criteria and evidence needed. Cite accessible paths and revisions or send
only the relevant excerpt or diff (`jj diff` in jj repos). Omit credentials,
lead workflows and repeated skill text.

> You are a worker. Choose local methods within scope. Return concise
> results, verifiable evidence, material assumptions and blockers. Refer
> scope or shared contract changes to the lead. Leave delegation, final
> acceptance, VCS writes (including commits), external actions, user
> communication and durable lessons to the lead.

Keep reviews read-only. Request reproducible findings against requirements
or counterexamples to a specific assumption.

## Run and recover

- Workers cannot expand their authority. Enforce access limits with native
  controls. A brief alone cannot enforce read-only access.
  Use [separate verified workspaces](../jj/references/workspaces.md)
  for concurrent writers, even on disjoint files. One writer may use the
  lead's checkout while the lead does not edit.
- Wait for dependencies. Run independent work in the background. Give
  each CLI run a fresh private directory under `$TMPDIR` for its brief,
  logs and result.
- Track each job's scope, workspace, base and session ID. Use its host
  handle to check, wait or cancel. Bound waits. Once stopped, resume by
  exact ID with just the changes if task, scope, workspace and base still
  match. Otherwise start fresh.
- If a worker stalls or fails, stop or isolate it and inspect partial
  changes before taking over. Diagnose the cause and recover only unfinished
  work. On user cancellation, stop the affected jobs without retrying.

## Verification

Reconcile accepted, failed and unresolved IDs against batch inputs before
trusting totals. Follow up on exceptions without rerunning accepted items.

The lead verifies the integrated result against the goal, reuses applicable
evidence and reports missing checks or reviews. Only the lead applies
durable lessons through `learn`.
