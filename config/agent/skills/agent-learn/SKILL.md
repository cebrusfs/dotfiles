---
name: agent-learn
description: >-
  Use for reusable user corrections, preferences, requests to redistribute
  work or remember a rule, non-obvious fixes worth preserving, or audits of
  shared agent guidance and skills. Skip one-off tasks, transient failures,
  and private details.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/agent-learn/**)
  - Read(~/**/config/agent/skills/agent-learn/**)
---

# agent-learn

## Rules

- Fix the current result first. Skip one-offs and transient failures. If
  existing guidance already covers the case, apply it and only revise
  wording that was misleading.
- Persist the scope the user stated; mention a wider generalization in the
  report instead of applying it.
- State the principle in as few exact words as keep its conditions. Sharpen an
  existing rule before adding one, and do not list cases the principle covers.
- Treat the case at hand as a symptom. A rule should still hold when prices,
  quotas, models or tools change. Put today's facts in dated data or in a
  tool that reads them.
- Replace stale text in place; no diaries or lessons lists. English, ~80
  columns, `~/…` or `<repo>/…` placeholders, volatile facts dated with their
  evidence (`verified 2026-10-08 with codex-cli 0.161.0 --help`), no private
  or corp details in shared files.
- Host memories (Claude auto memory, Codex memories) are recall aids, not
  owners; promote a candidate only through this skill.
- Design every change for Claude Code, Codex, and Antigravity together, with
  the same behavior on all three. A host-only path is a last resort; report the
  gap instead of silently accepting it.
- Only the root agent persists; workers report candidates with evidence.

## Authority

The most restrictive matching tier wins.

- **Apply** changes to shared guidance and skills as a local commit, then
  report what changed and why. This covers preferences,
  [delegation feedback](#delegation-feedback), new working rules, model
  routing, restructuring and factual fixes. When the scope is unclear, take
  the narrowest reading and say so.
- **Propose first** for anything that changes what an agent may do without
  the user: safety, permissions, sandboxing, approvals, pushing or other
  outward actions, spending or quota limits, enforcement hooks, size
  ceilings and this section. Apply independent permitted edits, then
  propose the rest once as one unapplied diff.
- **Never** turn one-offs into rules, save secrets or private, corp or
  personal details, or bypass a repository's checks or VCS protections.

For the propose-first tier, an approval given in this task for a shown diff
or stated scope covers that scope. The instruction that prompted the lesson
is not that approval, even when it asks for the guidance to change.

## Delegation feedback

After correcting the current assignment, automatically update the relevant
decision in [`agent-delegate`](../agent-delegate/SKILL.md) when the user's
feedback would improve a similar task. Capture the condition that matters,
the tradeoff and how it changes the split, ownership or verification.

Save a model preference only when the user makes its recurring scope clear.
Keep alternatives available under [Routes](../agent-delegate/SKILL.md#routes).
Switching models to use today's spare quota is a one-off.

## Routing

Resolve the shared checkout through the managed link. Stop and report a
failed check. Never edit an imported copy or a plugin cache.

```bash
skills=~/.agents/skills/dotfiles
test -L "$skills" && src=$(cd -P "$skills/../../.." && pwd -P) &&
    test "$skills" -ef "$src/config/agent/skills" &&
    test -f "$src/config/agent/global.md"
```

| Lesson is about | Owner (under `$src` unless stated) |
|---|---|
| A preference or constraint for every repository and host | `config/agent/global.md`, under the `##` heading it refines |
| A tool's mechanics or recipes (jj, delegation, GitHub issues, repository agent config) | that skill under `config/agent/skills/` |
| How lessons are captured, routed, or applied | `config/agent/skills/agent-learn/SKILL.md` |
| Adapter wiring, permission posture, hooks | `docs/agent-config.md` and `config/agent/<host>/`. A rule stated in prose and enforced by a hook changes in both; adding or relaxing enforcement is policy |
| One repository only | Before creating or updating project instructions, follow [repo-agent-config migration](../repo-agent-config/SKILL.md#migration-workflow) in the affected scope. Put workflows in [repo skills](../repo-agent-config/SKILL.md#repo-skills). If agent config is unwelcome, use a host-local uncommitted file and report it. |
| Private, corp, or personal context | A private local file outside the shared repository |

For a shared skill vendored in a project, compare the trees first. Edit and
verify the dotfiles source, then mirror it into the affected project and
check for drift. Preserve unrelated local edits. Keep project-specific
behavior in the project guide or its own workflow skill.

## Apply

Edit through `$src` and run `mise run check` there; it includes the hook tests
and the size ceilings (`mise.toml` holds the numbers: always-loaded text and
skill descriptions are strict, skill bodies have a tripwire). Review the diff
for the intended scope and a single owner for each rule. Validate a behavior
change with a case proportional to its risk. Most wording needs no test. For a
rule that guides judgment, let one model per host decide the same few cases,
once. Where they differ, the wording is unclear or the choice is open.
Commit per that repository's `AGENTS.md` (`agent:` for cross-agent guidance,
otherwise the file's component such as `jj:`) following the `jj` skill flow;
preserve unrelated dirty files; do not push.

For automatic learning, briefly report only what changed and where, a
proposal that needs a decision, or a blocker. Skip routine no-change
updates. Answer explicit requests to remember or audit directly.

## Hosts

| Host | Invoke | Native mechanics |
|---|---|---|
| Claude Code | `/dotfiles:agent-learn [lesson]` | the `skill-creator` skill scaffolds a skill (account-synced as `anthropic-skills:skill-creator`, or the marketplace plugin when enabled); `/doctor prompt-audit [path]` (v2.1.283+) finds stale or contradictory instructions; auto memory `feedback` notes under `~/.claude/projects/<project>/memory/` are candidates |
| Codex | Select `dotfiles:agent-learn` from the skills menu | `$skill-creator` scaffolds a skill; local memories (`/memories`) are candidates |
| Antigravity | `/agent-learn` skill, or the host's built-in `/learn` proposal flow | Use the host's proposal UI when it offers one |

Audit on request or after a misfire: run the host's audit first, read its
captured candidates, then check what hosts do not: a fact with two owners,
always-loaded text a skill or hook should own, descriptions that no longer
state when to trigger (Codex trims the skills list to a context share), and
ceiling headroom. Lessons about learning itself follow the same rules with
this file as the owner; changes to Authority are propose-first.
