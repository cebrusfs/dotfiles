---
name: agent-delegate
description: >-
  For the lead when splitting or reassigning work and when choosing,
  dispatching, checking, resuming or cancelling native or cross-provider
  workers.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/agent-delegate/**)
  - Read(~/**/config/agent/skills/agent-delegate/**)
---

# agent-delegate

Apply the [global delegation policy](../../global.md#delegation) first.

## Choose the work

Use tools for deterministic work. Keep cheap or tightly coupled tasks
inline. Delegate a substantial independent outcome when parallelism,
isolation, a second opinion or sharing subscription load justifies the
handoff. The lead defines each worker's scope within the authorized task.
Assign one owner per outcome, including verification. Batch items with
the same acceptance rule. Agree on shared contracts before edits.

For an isolated change with authorized writes, give the worker both the
implementation and focused tests. The lead decides how to split the work;
for a batch of independent edits — especially behind a slow or single-slot
test runner — one option is to fan edits out across isolated workspaces,
defer shared or heavy test suites, then rebase them together and verify
once. Distribute parallel changes across subscriptions using
[Routes](#routes). Give reviewers distinct risks to check unless a second
opinion on the same risk is the goal.

Start fresh for self-contained tasks and blind reviews. Omit prior verdicts
from blind reviews.

## Routes

- Compare native workers and authorized CLI workers from
  [Codex](references/codex-cli.md), [Claude Code](references/claude-cli.md)
  and [Antigravity](references/antigravity-cli.md) (`agy`) for task fit,
  tools and context. Prefer native workers when shared history or host
  tools would be costly to replace. In Claude Code, consider a
  [workflow](https://code.claude.com/docs/en/workflows) for large batches.
- Check [plan limits](references/plan-limits.md) for every authorized
  subscription once when a substantial task starts and again when a long
  one enters a new phase. Reuse recent readings. For each limit, compare
  the share remaining with the share of time left before its reset.
  Consider short windows, work in flight and room for the lead to finish.
- Among routes whose model, tools and sandbox fit the task, favor the
  subscription with the most room. When the lead's own plan is tight,
  hand over whole outcomes, such as an implementation with focused tests,
  a first diagnosis or bulk reading. Avoid packets that the lead must
  prepare and merge one by one. The lead keeps scope, decisions and
  acceptance. It checks diffs and test output and reads primary sources
  where risk or acceptance requires it.
- Count workers against the subscription they use, even when they run a
  different model. Native workers share the lead's plan and cannot relieve it.
- With similar capacity, favor the plan carrying less work, including
  the lead's own usage. If limits are unknown, rely on task fit and
  observed workload without assuming spare capacity. Never create work
  or spend extra to balance usage.
- Verify subscription login before dispatching a CLI worker. Reuse
  recent evidence in the same session and launch environment until
  the account or environment changes or authentication fails. An auth
  error overrides a successful local login check. If login fails, limits are
  exhausted, or billing is uncertain or separate, use an authorized
  alternative or work inline. Retry only when conditions change.

## Model selection

The lead chooses each worker's model and effort from current options.
Use learned model preferences to judge task fit. Keep all suitable routes
eligible and compare [subscription capacity](#routes) for each assignment.
Prefer an efficient general-purpose model for routine, easily verified work.
Favor stronger reasoning for ambiguity, independent review or costly mistakes.
For an important second opinion, favor a different model provider when
routes are otherwise comparable. Two clients can offer the same model.

Consult the [dated capability notes](references/model-research.md) only
when uncertainty about model capabilities could change the choice. Give
current evidence precedence over older examples.

Pass the model and effort explicitly wherever supported. For `agy`, always
pass `--model` on launch and resume. Choose a concrete slug from
`agy models`, including the effort tier when listed. If you can't verify
the selection, use another authorized route or work inline. Never fall
back to the client's default.

For a fresh Codex subagent, set `fork_turns` to `"none"` and supply both
`model` and `reasoning_effort`. A full Codex fork inherits the lead's model and
accepts neither override. Fork only when shared history is necessary,
in scope and compatible with the worker's model, tools and budget.
Otherwise send a fresh worker the relevant context or work inline if
that would lose essential information.

Reserve lightweight models for very large batches with automated acceptance
checks for every item. Keep judgment calls and reviews on stronger models.

## Handoff

Give the role, outcome, permitted actions and resources, acceptance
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
- When the user changes the split, reconcile completed and in-flight work
  before transferring ownership. Reassign the remaining work.

## Verification

Reconcile accepted, failed and unresolved IDs against batch inputs before
trusting totals. Follow up on exceptions without rerunning accepted items.

The lead verifies the integrated result against the goal, reuses applicable
evidence and reports missing checks or reviews. When the user corrects a
delegation decision or asks to redistribute work, the lead runs
[`agent-learn`](../agent-learn/SKILL.md#delegation-feedback) before finishing.
