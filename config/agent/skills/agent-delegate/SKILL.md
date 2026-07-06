---
name: agent-delegate
description: >-
  Use before starting substantive implementation, debugging, research or
  review to check subscription quota and decide whether to keep work
  inline, hand off a whole outcome, or propose another lead. Also use when
  splitting, reassigning, choosing, dispatching, checking, resuming or
  cancelling native or cross-provider workers.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/agent-delegate/**)
  - Read(~/**/config/agent/skills/agent-delegate/**)
---

# agent-delegate

Apply the [global delegation policy](../../global.md#delegation) first.

## Choose the owner

Use tools for deterministic work. For the rest, look ahead to the next useful
result or the next decision only the lead can make, not to the next step, and
weigh:

- **Context.** Keep work that waits for the user's next decision or takes
  longer to explain than to do. A worker fits once you can describe the
  result and how to check it.
- **Ability.** Go by the task, the [model notes](#model-selection) and recent
  results, not by brand. A check that the worker can run itself widens the
  choice. Get an important second opinion from another model provider.
- **Cost.** Count everything until the result is accepted: handoff, retries,
  review, and the conversation the lead rereads at every step. Prefer quota
  that would otherwise go unused. Any plan can become scarce, so save scarce
  quota and ability for the work that needs them.

Steps that depend on each other need one owner, and that can be a worker.
Split independent outcomes when parallel work or a second view is worth the
coordination. Agree on shared contracts before parallel edits, and run a
shared expensive check once, after integration.

At a natural pause, look back. If you mostly searched, edited and tested
without a decision that needed you, compare finishing with handing over the
rest as a whole. If you mostly explain steps or repeat a worker's checks,
clarify the outcome or bring the work under one owner. If the conversation has
grown long, consider [starting fresh](#start-fresh).

## Start fresh

When an outcome is accepted and the next needs little of a long discussion,
propose a fresh conversation. If your own plan may run out first, propose one
in a client with quota left. A fresh start reloads instructions and tools, so
skip it for short remaining work. Ask once, keep leading until the user
accepts, and have a handoff of at most a page ready:

- The goal in the user's words, the next step and how to check it.
- Settled decisions with their reasons, and open questions.
- Revisions, workspaces, running workers with session IDs, and untested parts.

Link files instead of retelling them. If the client can propose a session
itself, as Claude Desktop can, use that. Otherwise save the handoff where the
next session can read it and give the user its path.

## Design first

Get a design from the strongest suitable model before changing a public
interface, schema, migration, security boundary or concurrency. Do the same
for hard-to-reverse work, materially different designs or weak checks.

Send the user's own words and relevant source paths. Ask for acceptance
checks and `Re-plan if:` conditions. Start at medium or high effort.

Name any point where a wrong decision would cause substantial rework.
Have the worker end its turn there with evidence. Resume dependent work
only after the lead or an assigned reviewer checks it against the plan.
Return to the designer if a condition fires, a failure survives one fix
or work spreads beyond the plan.

## Routes

Workers can be native or run in [Codex](references/codex-cli.md),
[Claude Code](references/claude-cli.md) or
[Antigravity](references/antigravity-cli.md). Prefer native workers when
shared history or host tools would be costly to replace.

Read the [limits](references/plan-limits.md) when they could change the
choice. A fresh quota note counts. Look at what is left, when it resets, the
shorter windows and what each plan will still be needed for, such as lead
conversations. Skip exhausted plans until they recover. Count work against
every limit it draws on. Native workers draw on their host's plan. If plans
are tied or still unreadable after checking, go by fit. Never create work or
spend extra to use up quota.

Verify subscription login and included billing before dispatching a CLI
worker. Reuse recent evidence only in the same session, account and launch
environment. An authentication error overrides a successful login check. If
login fails, limits are exhausted, or billing is uncertain or separate, use
another authorized route or work inline. Retry only when conditions change.

Count reviews and follow-ups. For more than 10 worker calls, run at most 5
first, read usage again and project the batch. If the cost per task is
unknown, start with one. Ask before one task uses over 15% of a weekly limit.

## Model selection

The table holds local defaults of 2026-12-26, in no order of preference.
Recent results outweigh it. See
[model research](references/model-research.md) when revisiting it.

| Client | Lead | Design | Execution |
|---|---|---|---|
| Codex | GPT-6.3 Astra medium | GPT-6.3 Astra high (Plan Mode when leading) | GPT-6.2 Sol medium |
| Claude Code | Opus 5.6 medium | Opus 5.6 high (fresh context) | Sonnet 5.6 |
| Antigravity | Orchestrator (Neon) | Gemini Neon high or xhigh | Gemini Helium high, Neon high for wider changes, or 3p Claude 5.5 |

Select the exact model and effort explicitly wherever supported, including
on resume. Verify the selection. Never fall back to a client default.
Use another authorized route or work inline if necessary.

Use Fable only with included quota. Reserve lightweight models for large batches
with automated checks for every item. Keep judgment and reviews on
stronger models.

## Handoff

Give the outcome, permitted actions and resources, inputs, acceptance
checks, decision rules, stopping points and evidence needed. Use accessible
paths and revisions or relevant excerpts. Omit credentials, lead workflows
and repeated skill text.

> You are a worker. Choose methods within scope. Return concise results,
> evidence, assumptions and blockers. Refer scope and shared contract
> changes to the lead. Never delegate or add tasks. Leave final acceptance,
> VCS writes, external actions, user communication and durable lessons to
> the lead.

Start fresh for self-contained work and blind reviews. Keep reviews
read-only. Omit prior verdicts and shared discussion from blind reviews.
Ask for reproducible findings. Include the applicable
[Claude brief checks](references/claude-cli.md#worker-brief-notes).

## Choose the shape

Use native controls first. If the app running this session dispatches workers
and reports back itself, follow its flow for that and keep the permission,
billing and acceptance checks here. Elsewhere the
[batch script](references/cli-batches.md) handles the last two across accounts
and wakes the lead once.

- **One outcome.** Launch one worker and resume it for follow-ups.
- **Several independent outcomes.** Put them in a queue that free workers
  take from.
- **Costly errors or weak checks.** Pair the owner with a fresh, read-only
  reviewer from another model provider. The owner checks the findings, fixes
  and retests. After two rounds, open points go to the lead.

Give several reviewers distinct risks unless a second opinion on the same
risk is the goal. To correct running work, write on the shared
[board](references/cli-batches.md#correct-work-in-time), which workers read at
milestones. If it is urgent, stop the work.

## Run and recover

Enforce permissions with native controls. Never widen worker authority.
Use [isolated workspaces](../jj/references/workspaces.md) for concurrent
writers, even on disjoint files. One writer may use the lead's checkout
while the lead does not edit.

Run independent work in the background. Let the host or a script wait.
Bound waits. Wake the lead for decisions, unresolved failures and batch
completion. Never poll with a model. End your turn with work outstanding only
if the host wakes you when it finishes.

Use a fresh private directory under `$TMPDIR` per CLI run. Track scope,
workspace, base and session ID. Resume a stopped worker by exact ID with
only the changes while these still match. Otherwise start fresh.

Stop or isolate failed workers. Inspect partial changes before recovery.
Never automatically retry a possible write. Recover only unfinished work.
Keep follow-ups with the owner unless the user changes the split or
recovery requires reassignment. Reconcile work before transferring it.
On cancellation, stop affected jobs without retrying.

## Verification

Account for every task: accepted, failed or unresolved. Follow up on the
exceptions without rerunning accepted ones. The lead checks the integrated
result against the user's goal, reads diffs, test output and primary sources
where the risk calls for it, and reports missing checks.
