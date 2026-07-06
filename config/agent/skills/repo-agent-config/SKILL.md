---
name: repo-agent-config
description: >-
  Use when setting up, editing, migrating or reviewing project instructions,
  skills, hooks, MCP or other repository configuration for Claude Code,
  Codex and Antigravity, or when a repository appears to follow an outdated
  agent layout.
allowed-tools:
  - Read(~/.claude/skills/dotfiles/skills/repo-agent-config/**)
  - Read(~/**/config/agent/skills/repo-agent-config/**)
---

# Build Repo Agent Config

Keep shared instructions in one `AGENTS.md` at the repository root.
Use a nested `AGENTS.md` only for rules specific to that subtree. Add
tool-specific files only for required discovery or runtime behavior.

## Default Layout

For a new project, start with `AGENTS.md` alone. Add other files as needed.

| Path | Add when | Notes |
|---|---|---|
| `.agents/skills/<name>` | A workflow belongs to the repository | Keep its source here. |
| `.claude/skills/<name>` | Claude Code must discover a repo-local skill | Use a per-skill adapter to the canonical source; see [Repo Skills](#repo-skills). |
| `.codex/config.toml` | The repo needs Codex-specific settings, MCP, sandbox, fallback instruction filenames, or project hooks | Keep personal model/provider choices out of shared repo config. |
| `.codex/hooks.json` or `.codex/rules/*.rules` | The repo needs Codex lifecycle enforcement or exec-policy rules | Hooks/rules load only for trusted Codex projects. Prefer repo-relative scripts. |
| `.agents/mcp_config.json` | Antigravity workspace MCP servers are needed | Keep secrets in environment variables, not committed JSON. |
| `.agents/rules/*.md` | Antigravity workspace rules need activation metadata or behavior that should not always load | Keep durable cross-agent repo rules in `AGENTS.md`; use Antigravity rules for tool-specific activation. |
| `.claude/settings.local.json` | A developer needs local Claude permissions or experiments | Usually do not commit; prefer user-local state. |

## Outdated Layouts

This layout changes over time, and a repository can still follow an older
version. Judge by the files in the scope you are working in:

| Sign | Migration to propose |
|---|---|
| Shared rules in `CLAUDE.md`, `GEMINI.md`, `.claude/` or `.agents/` instead of `AGENTS.md` | [Move them](#migration-workflow) into `AGENTS.md`. |
| Repo skills kept only in a client directory such as `.claude/skills` | Move the source to `.agents/skills` and add the [per-skill link](#repo-skills). |
| A vendored shared hook or skill that is behind its source in the [dotfiles checkout](../agent-learn/SKILL.md#routing) | Update the copy from the source. Keep project-specific behavior outside it, as `agent-learn` describes. |
| Paths, links or adapters that this skill or current client docs say to avoid | Replace them with the current path. |

When the task edits project instructions, or the user asked for a migration,
handle legacy instruction files directly through the
[Migration Workflow](#migration-workflow). For any other sign or task, finish
the current work, then propose the migration once: the sign you found, the
files that would change and the clients affected. Start only after the user
agrees. If they want to keep the older layout, offer to record that exception
in the repository's `AGENTS.md` so later sessions don't raise it again.

## Migration Workflow

When creating or updating project instructions (including via `agent-learn`),
migrate safe legacy files in the same scope as part of the edit. Scan the
whole repository only for a requested migration or audit. Reviews and
audits only report findings. During other work, [propose](#outdated-layouts)
instead of migrating.

1. Check VCS status, file types, link targets and references first. Inspect
   `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md`, `GEMINI.md` and legacy
   instruction files under `.agents/` or `.claude/`. In dotfiles, distinguish
   repository instructions from managed user files and install mappings.
2. Check [discovery](#instruction-discovery) for the project's supported
   clients. Preserve documented exceptions, necessary adapters and deliberate
   host-specific rules. Leave `CLAUDE.local.md`, other private files and
   unrelated edits alone. Never migrate a link target outside the repository.
3. Move shared rules into the same scope's `AGENTS.md`. Merge complementary
   text once, preserving meaning, relative links and import behavior. If
   rules conflict, ownership is unclear or scope would change, leave the
   affected files intact and ask about that decision.
4. Update references. Remove redundant links, pure `@AGENTS.md` imports and
   duplicate copies only after verifying the surviving file and client
   compatibility. When `AGENTS.md` itself is a link, preserve its contents
   before removing any target. Never write through a link by accident.
5. Check the diff, link targets and remaining consumers. Verify the intended
   instructions still load where feasible and report untested clients. A
   second pass should find nothing else to migrate.

## Instruction Discovery

Verified 2026-12-12 against the linked client documentation.

- [Claude Code](https://code.claude.com/docs/en/memory#agentsmd) supports
  `AGENTS.md` from v2.1.277 with the built-in plugin available. By default,
  `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the working
  directory or an ancestor suppress direct loading. The user's global
  `~/.claude/CLAUDE.md` is exempt. The `claude-md-and-agents-md` mode reads
  both. Don't assume other users share your settings. For clients requiring
  `CLAUDE.md`, retain a relative symlink or an `@AGENTS.md` import.
- [Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
  prefers `AGENTS.override.md` over `AGENTS.md` in the same directory.
- [Antigravity](https://antigravity.google/docs/rules/) discovers
  `AGENTS.md` at the workspace and up to the repository root. Check the
  workspace opened in the IDE before relying on nested instructions.

## Repo Skills

Use `.agents/skills/<name>/SKILL.md` as the canonical repo-scoped skills path
for normal app, library, and tooling repos. These skills travel with the
codebase and intentionally load only when working in that repo.

Keep user-global skills in user-level locations such as `~/.agents/skills` or
`~/.gemini/config/skills`, or in a dotfiles-managed source that links there.
Avoid `~/.gemini/antigravity-cli/skills` for shared global skills: in
Antigravity CLI it overrides workspace `.agents/skills` and ignores
`skills.json` `exclude` rules. Do not symlink a user-global source back into
a repo's `.agents/skills` unless duplicate workspace visibility is intentional.

Codex and Antigravity discover workspace skills in `.agents/skills`.
Claude Code discovers `.claude/skills/<name>/SKILL.md`; add a per-skill
symlink `.claude/skills/<name> -> ../../.agents/skills/<name>` so it reads the
same source. Claude documents symlinked skill folders, not direct discovery
from `.agents/skills` (verified 2026-11-16, [skills docs][claude-skills]).
A symlink for the entire `.claude/skills` directory is unverified; no custom
skill-search-path setting was found in those docs. Check permissions for
both the link and its target ([permission docs][claude-permissions]).

[claude-skills]: https://code.claude.com/docs/en/skills
[claude-permissions]: https://code.claude.com/docs/en/permissions#symlinks

Keep skills focused on reusable workflows. Do not turn `AGENTS.md` into a large
skill catalog; if a workflow has steps, references, scripts, or decision rules,
make it a skill.

## Tool-Specific Dirs

Use hidden tool directories for runtime behavior, not shared instruction prose:

- `.codex/`: Codex project config, hooks, rules, MCP, and Codex-only settings.
- `.claude/`: usually local Claude state; commit only deliberate shared Claude
  settings after checking they contain no personal paths or permissions.
- `.agents/`: cross-agent workspace skills, Antigravity workspace rules, and
  Antigravity workspace MCP config.

When a setting affects all agents, put it in `AGENTS.md`. When it mechanically
enforces behavior for one tool, put it under that tool's directory.

Before renaming or deleting a live hook target, update its adapters first.
Check for stale references and account for sessions using cached settings.

## Review Checklist

1. Is there exactly one canonical repo instruction file?
2. Does each remaining adapter have a verified consumer or compatibility
   requirement?
3. Are repo skills under `.agents/skills`, with native discovery adapters
   verified for every target host, and are user-global skill sources kept out
   of repo-local `.agents/skills`?
4. Are secrets, auth, trust state, generated files, logs, and personal UI prefs
   excluded?
5. Are tool-specific configs justified by actual behavior, not created for
   symmetry?
6. Are verification commands and project-specific workflow rules in `AGENTS.md`?
7. In dotfiles or agent-config repos, did the review include the managed source
   files and install mappings, not just root adapters?
8. After migration, are obsolete tool-specific directories removed or ignored
   when they no longer contain required runtime adapters?

Agent path support changes. Before changing claims about Claude, Codex, or
Antigravity discovery paths, verify current official docs first.
