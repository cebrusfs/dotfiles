---
name: agent-delegate
description: >-
  Use before starting substantive implementation, debugging, research or
  review to check subscription headroom and decide whether to keep work
  inline, hand off a whole outcome, or propose another lead. Also use when
  splitting, reassigning, choosing, dispatching, checking, resuming or
  cancelling native or cross-provider workers.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/agent-delegate/**)
  - Read(~/**/config/agent/skills/agent-delegate/**)
---

# agent-delegate

Apply the [global delegation policy](../../global.md#delegation) first.

## Choose the work

Use tools for deterministic work. Keep cheap or tightly coupled tasks
inline. Coupled means a step needs the previous step's result, not that
both serve the same project. Delegate a substantial independent outcome
when parallelism, isolation, a second opinion or [plan balance](#routes)
justifies the handoff.

Judge the work as it accumulates, not message by message. Small requests
in a conversation can grow into a long inline stretch. Once a second
independent outcome is waiting, dispatch it before continuing, starting
with what the user called the main goal. Keep the lead free to answer.

The lead defines each worker's scope within the authorized task. Assign
one owner per outcome, including its focused tests and verification.
Batch items with the same acceptance rule. Agree on shared contracts
before edits. When a heavy or single-slot test suite would serialize
independent edits, make them in isolated workspaces, rebase them together
and run the suite once. Give reviewers distinct risks to check unless a
second opinion on the same risk is the goal.

Start fresh for self-contained tasks and blind reviews. Omit prior verdicts
from blind reviews.

## Design first

Get a design from the strongest suitable model before editing when the
work changes a public interface, schema, migration, security boundary or
concurrency, is hard to reverse, has several materially different designs,
or lacks a check that would fail if the result were wrong. Send the
user's own words and source paths, not just your conclusion. Ask for the
design, acceptance checks and `Re-plan if:` conditions. The strongest
model does not need the highest effort; start at medium or high. Stop and
return to the designer when a `Re-plan if:` condition is met, a failure
survives one fix, or work spreads beyond the plan. Keep small, reversible
changes inline.

## Routes

Choose in this order:

1. **Fit.** Keep routes whose model, tools, context and sandbox suit the
   task: native workers, [Codex](references/codex-cli.md),
   [Claude Code](references/claude-cli.md) and
   [Antigravity](references/antigravity-cli.md) (`agy`). Prefer native
   workers when shared history or host tools would be costly to replace.
2. **Bucket and headroom.** Read the [limits](references/plan-limits.md)
   of fitting plans once when a substantial task starts and again when a
   long one enters a new phase. A fresh `plan-headroom` hook note counts as
   a current reading; query only missing or stale plans. Skip an exhausted
   plan until its reset.
   Headroom is the percentage of a weekly limit remaining minus the
   percentage of its window left. Treat each separately metered group
   (including `agy`'s Claude and GPT group) as its own plan. When using a
   Claude or GPT model that `agy`'s Claude and GPT group offers and whose
   version and tool limits fit the task, spend that `agy` group first;
   draw on native Claude or Codex once it is exhausted or when the task
   needs native-only models (such as Claude 5.6 or GPT-6.x) or host tools.
   Otherwise take the fitting plan with the most headroom whose shorter
   windows can finish the task.
3. **Hand-off.** When the lead's headroom is negative, or another fitting
   plan's is at least 20 points higher, hand off whole self-contained
   outcomes by default: treat even a single self-contained implementation,
   debugging, research or review outcome (including workspace writes, not
   only read-only reviews) as a default hand-off rather than keeping it
   inline as "coupled". Give each `agy` write launch one whole outcome
   including its tests. If the remaining task also fits a brief, propose a
   fresh lead on that plan. The lead keeps scope, decisions and acceptance,
   checking diffs, test output and primary sources where risk requires it.

- Count workers against the plan they draw on. Native workers, parallel or
  side sessions, and same-plan session launchers (such as Claude
  `start_session`) cannot relieve the lead's plan; do not spawn them for
  independent work another plan with headroom can own.
- For more than 10 worker calls, run at most 5 first, read usage again and
  project the full batch. Where per-task cost is unknown, run one first.
  Ask before one task uses over 15% of a weekly limit.
- If limits are unknown or tied, rely on task fit and observed workload.
  Treat limits as unknown only after a lookup fails or is blocked, not
  when skipped. Never create work or spend extra to balance usage.
- Verify subscription login before dispatching a CLI worker. Reuse
  recent evidence in the same session and launch environment until
  the account or environment changes or authentication fails. An auth
  error overrides a successful local login check. If login fails, limits are
  exhausted, or billing is uncertain or separate, use an authorized
  alternative or work inline. Retry only when conditions change.

## Model selection

The lead chooses each worker's model and effort. Start from this map and
adjust to the task and learned preferences; see
[model research](references/model-research.md) for full pricing and
benchmark context when revisiting these defaults.

| Client | Lead | Design | Execution |
|---|---|---|---|
| Codex | GPT-6.3 Astra medium | GPT-6.3 Astra high (Plan Mode when leading) | GPT-6.2 Sol medium |
| Claude Code | Opus 5.6 medium | Opus 5.6 high (fresh context) | Sonnet 5.6 |
| Antigravity | Orchestrator (Neon) | Gemini Neon high or xhigh | Gemini Helium high, or 3p Claude 5.5 |

Local choice, 2026-12-24. Start new Codex sessions on Sol medium while
Codex headroom is negative, and keep Astra threads concise to avoid
long-context surcharges. Choose design workers across plans by headroom.
Use Fable only when the plan includes it without extra usage credits. For
an important second opinion, favor a different model provider — two
clients can offer the same model family.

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
or counterexamples to a specific assumption. For Claude workers, cover the
model-specific checks in
[Claude worker brief notes](references/claude-cli.md#worker-brief-notes).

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
- Once implementation or diagnosis is delegated to a worker (or the user
  assigns a supervisor split), keep follow-up diagnosis and edits on that
  worker until the user changes the split.

## Verification

Reconcile accepted, failed and unresolved IDs against batch inputs before
trusting totals. Follow up on exceptions without rerunning accepted items.

The lead verifies the integrated result against the goal, reuses applicable
evidence and reports missing checks or reviews.
