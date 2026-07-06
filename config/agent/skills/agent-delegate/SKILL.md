---
name: agent-delegate
description: Use before delegating to a native subagent or another provider's CLI. Covers batching, model and quota choices, worker scope, and Claude and Codex CLI recipes.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/agent-delegate/**)
  - Read(~/**/config/agent/skills/agent-delegate/**)
---

# agent-delegate

Apply the [global delegation policy](../../global.md#delegation) first.

## Choose the work

Use an existing tool for deterministic work. Batch repeated judgments under
one clear rule with a checkable result for a lightweight worker. Even a
sequential chain can go to one worker if it can finish without repeated
decisions from the lead. Keep cheap one-offs and frequent judgment calls
inline when handing over context and checking results would cost more.

Parallelize substantial independent work. Seek a second opinion when it
could change a consequential decision. For a blind review, start without
inherited conversation history or the lead's answer.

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

Give the worker its goal, read-only scope or bounded write set, relevant
facts with paths, acceptance criteria and evidence to return. Include its
role in the brief, especially when a CLI loads the lead's usual instructions.

> You are a worker. Stay within scope. Return evidence, assumptions and
> blockers to the lead. Leave delegation, decisions, VCS writes (including
> commits), external actions, user communication and durable lessons to the
> lead.

Reuse the worker for in-scope follow-ups. Keep large handoffs in `$TMPDIR`.

## Authority and isolation

- The lead reads applicable guidance, splits and integrates the work,
  decides on destructive actions and checks evidence against current state.
- A CLI starts a separate session that may load project instructions and
  hooks. Share only necessary context. Never pass credentials.
- Workers report before expanding scope. They receive no authority beyond
  the lead's. Keep sandbox and approval protections on.
- Concurrent writable workers need separate working copies, even with disjoint
  file lists. For jj see the [workspaces reference](../jj/references/workspaces.md).
  One writable worker may use the lead's working copy while the lead does
  not edit.
- The lead supervises waits and bounds wall-clock time.

## Verification

Check acceptance with relevant commands and direct read-back. If a required
independent review is unavailable, report the gap. The lead owns final
acceptance and persists lessons through the `learn` skill.
