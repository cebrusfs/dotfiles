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

- Prefer native workers for host-specific tools or shared context.
  Antigravity's native route remains unverified.
- Weigh task fit and handoff cost. Check
  [plan limits](references/plan-limits.md) only if capacity or reset times
  could change the choice. Ignore stale or missing data. Reserve capacity
  for integration. Never spend extra to equalize usage.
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
explicitly where supported. An alias alone does not specify effort.
Keep ambiguous decisions and reviews off Luna and Haiku.

Compare cost per accepted result on equivalent tasks before claiming
savings. Use lead and worker reports including context, retries and
verification. Count shared totals once. Missing usage is unknown.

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

- Keep sandbox and approval controls in force. Workers cannot expand their
  authority. Use [separate verified workspaces](../jj/references/workspaces.md)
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
