# Agent Config

`config/agent/` is the source of truth for shared agent guidance and skills.
Tool-specific home directories are only adapters.

| Path | Purpose |
|---|---|
| `config/agent/global.md` | Shared durable guidance for personal and corp-safe use |
| `config/agent/claude/` | Claude-only settings and hook wiring |
| `config/agent/codex/` | Codex-only hooks, rules, and stable config template |
| `config/agent/antigravity/` | Antigravity and Jetski plugin wiring for shared hooks |
| `config/agent/hooks/` | Shared hook implementations used by the Claude, Codex, and Antigravity adapters |
| `config/agent/skills/` | Shared Agent Skills source |

`config/agent/skills/` is the only skill source of truth. Do not put custom
skills under `~/.codex/skills`; Codex keeps its own state, cache, and bundled
system skills there.

## Infrastructure sessions on macOS

Run `claude` directly for SSH and Tart. [Auto mode](#claude-permission-posture)
can approve individual commands outside the sandbox. Request that review
for `tart list` before relying on VM state. Without write access, Tart can
fail to [open the VM lock](https://github.com/cirruslabs/tart/blob/2.43.0/Sources/tart/PIDLock.swift#L7-L15)
and [report a running VM as stopped](https://github.com/cirruslabs/tart/blob/2.43.0/Sources/tart/VMDirectory.swift#L49-L70).

For Codex and Antigravity, run [`my-infra`](../bin/osx/my-infra) with the
client name and usual CLI arguments. Check the selected profile when resuming
a conversation. The launcher never starts a VM or grants Full access.

| Command | Extra access for this session | Limits |
|---|---|---|
| `my-infra codex` | Selects the [named profile](#local-vm-administration) with `on-request` and `auto_review`. | Sync the template first. Check approval settings separately when switching in Desktop. |
| `my-infra agy` | Adds Tart writes and [all-domain URL reads](https://antigravity.google/docs/permissions/) to the CLI's existing permissions for [one session](https://antigravity.google/docs/settings/?tab=cli). | URL reads also affect the outbound allowlist. No individual VM socket grant. Set up the [CLI baseline](#antigravity-permissions) first. |

The Antigravity CLI override preserves credential denies and leaves SSH
agent access unchanged. A network grant alone cannot make SSH aliases,
agent sockets or macOS services available.

## Local skills

Add `config/agent/skills/<name>/SKILL.md` with a name and description.
The [local manifest](../config/agent/.claude-plugin/plugin.json) names the
collection `dotfiles`. No per-skill links, marketplace install, release or
version bump is needed. Each skill remains eligible for individual automatic
selection. Keep hooks and permissions in their existing host adapters.

| Client | Discovery and refresh |
|---|---|
| Claude Code | Loads the checkout as a [skills-directory plugin](https://code.claude.com/docs/en/plugins/create#make-a-plugin-load-in-every-session). Use `/reload-plugins` after edits. Invoke `/dotfiles:jj` or `/jj` when unambiguous. |
| Codex and ChatGPT Desktop | Scan the [local skills](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) directly. Select a skill with `$` in Codex CLI or `@` in ChatGPT. Restart if the change is missing. This setup does not sync to web or mobile. |
| Antigravity and Jetski | Share `~/.gemini/config/skills` across CLI, App, IDE, and Jetski. Run `/skills reload` in CLI after edits. Avoid linking `~/.gemini/antigravity-cli/skills`, which overrides workspace `.agents/skills` and ignores `skills.json` `exclude` rules. |

Check discovery locally without a model call:

```bash
claude plugin details dotfiles
codex debug prompt-input | rg -o 'dotfiles:[a-z0-9-]+: \(file: [^)]*\)'
agy -p '/skills' --output-format json
```

Skill discovery was verified on 2026-12-12 with Claude Code 2.1.345 and Codex
0.177.1 (CLI and the binary bundled with ChatGPT Desktop), and on 2026-12-19
with Antigravity CLI 1.6.0, where workspace `.agents/skills` override
`~/.gemini/config/skills`. A running Codex app server can serve a cached list
that misses a new skill. Use a new session to verify changes to the linked tree
before diagnosing a missing skill.

For delegation maintenance, see the [model selection research](../config/agent/skills/agent-delegate/references/model-research.md).
The lead chooses the worker model for the task. Research notes load on demand.

### Outdated machine layouts

A machine can keep older links after this checkout is updated. From the linked
checkout, run the read-only `mise run check:agent-layout` before changing agent
config or when a client misses a shared skill. Exit 0 means the links are
current. Exit 2 means the check could not run. On exit 1, tell the user what
is outdated and propose the matching steps. Change links only after they agree.

`Would …` lines come from dotbot: propose the
[create and link steps](../AGENTS.md#key-commands). If those report
`already exists but is a regular file or directory`, show the user that path
and agree on where its content goes before moving it aside.

For each `Retired link`:

1. Check the target. If it is outside this checkout, ask before touching it.
   Unlink just the link.
2. If it was `~/.claude/skills` or `~/.agents/skills`, create a real directory
   in its place so client sync, trash and imports stay out of the checkout.
   Preserve client-owned data in the old target, including Claude's `synced/`
   and `.trash/`, without overwriting existing files.
3. Run the create and link steps. The
   [mappings](../install-conf/dotbot.conf.yaml) skip a child link while its
   parent is a symlink, so this comes after step 2.
4. Repeat the check until it exits 0.

For other repositories that follow an older layout, see
[outdated layouts](../config/agent/skills/repo-agent-config/SKILL.md#outdated-layouts).

## Skill Resource Reads

Each managed custom skill declares its own Claude Code `Read(...)` rules in
`allowed-tools`, covering its `~/.claude/skills/dotfiles/skills/<skill>/` path and
the matching `config/agent/skills/<skill>/` subtree in any checkout under the
home directory. This covers symlink and resolved paths without assuming the
checkout location. Other checkouts of the same skill also match; checkouts
outside the home directory need a separate read rule.

These rules pre-approve recursive reads during the turn that invokes the skill
through Claude Code's Skill tool or `/dotfiles:skill-name`. Reading `SKILL.md`
directly does not activate its frontmatter. The grant clears on the next user message;
existing deny and ask rules still apply. See Claude Code's
[skill permissions](https://code.claude.com/docs/en/skills#pre-approve-tools-for-a-skill)
and [symlink checks](https://code.claude.com/docs/en/permissions#symlinks).

## Instruction Layers

Keep always-loaded instructions in one of two places:

- `config/agent/global.md`: personal defaults for every repository and agent.
- `AGENTS.md`: instructions that only apply to this dotfiles repository.

On-demand workflows live in `config/agent/skills/`. The `agent-learn`
[routing table](../config/agent/skills/agent-learn/SKILL.md#routing) decides
which file owns a rule.

All three clients use the root `AGENTS.md` directly. Keep the user-level
links to `config/agent/global.md` separate. Follow the
[migration workflow](../config/agent/skills/repo-agent-config/SKILL.md#migration-workflow)
when editing project instructions.

Do not add `.agents/AGENTS.md`; `.agents/` is for repo-scoped skills and
Antigravity workspace MCP config, not instruction shims. Do not add
`.agents/skills -> config/agent/skills` in this repo either: `config/agent/skills`
is the source for managed user-global skills, not repo-local skills. Symlinking
it into `.agents/skills` would make the same skills appear as both user and
workspace skills.

## Adapter Map

Google-agent maintenance targets Antigravity CLI and IDE/2.0. Gemini CLI is
not supported. The remaining `~/.gemini/` adapters serve Antigravity's native
global instruction and skill discovery paths.

`install-conf/dotbot.conf.yaml` is authoritative for installed home-directory
symlink mappings, including global instruction files, skills, hooks, Codex
rules, and Antigravity plugin/skill links. This section records behavior and
rationale that are not directly readable from that file. Every adapter change
targets all three hosts with the same behavior; the `agent-learn` skill's rules
own that parity principle, and a host-only gap is recorded here rather than left
implicit.

| Agent | Auto-load behavior | Adapter decision |
|---|---|---|
| Claude Code | Loads global `~/.claude/CLAUDE.md`. See [project discovery](../config/agent/skills/repo-agent-config/SKILL.md#instruction-discovery). | The [user settings](../config/agent/claude/settings.json) enable [both instruction filenames](https://code.claude.com/docs/en/memory#choose-which-instruction-files-load) so local or ancestor Claude files cannot mask shared rules. Distinct files in older projects may both contribute instructions. |
| Codex | Reads `AGENTS.md` for global and repo-local instructions, and discovers shared skills through the cross-agent skills path. | Use Codex's native instruction filename while keeping shared skills out of Codex-owned state, cache, and bundled system skill directories. |
| Antigravity CLI / Jetski | Reads `~/.gemini/GEMINI.md`, repo-local `AGENTS.md`, shared `~/.gemini/config/skills` and plugins, plus client-owned `settings.json`. | Share `~/.gemini/config/skills` so workspace `.agents/skills` keeps precedence over global skills (unlike `~/.gemini/antigravity-cli/skills`), leave `settings.json` client-owned, and enforce jj guardrails via the `dotfiles-agent` plugin. |
| Antigravity App / IDE | Reads `~/.gemini/GEMINI.md`, repo-local `AGENTS.md`, and shared `~/.gemini/config/skills` and plugins. | Share the same `~/.gemini/config/` root across App, IDE, CLI, and Jetski. |

## Agent Hooks

Claude settings stay symlinked to the managed
[settings source](../config/agent/claude/settings.json); no separate config sync
is needed. Its iTerm2 lifecycle hooks call `$HOME/.config/iterm2/cc-status`
directly, with an executable check that quietly skips installations without
the utility. The native event payload passes through stdin. iTerm2 owns the
utility binary; the settings source owns the event wiring and guard.

iTerm2 3.7.4 only recognizes literal absolute `cc-status` paths and replaces
settings symlinks during installation, so its health check can report these
portable hooks as missing even while they work. The
[upstream installer](https://github.com/gnachman/iTerm2/blob/master/sources/ClaudeCode/ClaudeCodeOnboarding.swift)
recognizes guarded `$HOME` commands and resolves settings symlinks before
writing. Reapply the dotbot link to restore a detached settings file; dotbot
backs it up before restoring the managed symlink.

`config/agent/hooks/validate-commit-message.py` is the shared commit-message style
validator. `config/agent/hooks/jj-guard.py` is the shared guard for jj and git safety
boundaries: it blocks `--ignore-immutable`, `jj op abandon`, `jj util gc`,
literal `jj workspace add` destinations under dot-prefixed segments or inside
a jj working tree, and unguarded `git push` force/deletion forms (`--force`,
`-f`, `--delete`, `-d`, `--mirror`, `--prune`, `+ref`, `:ref`) across all three
hosts (including global flags such as `jj -R`, `git -C`, and nested `sh -c`
wrappers). It skips destinations with unexpanded shell variables such as
`"$ws"`. With `--report-ask` in Antigravity/Jetski it returns `force_ask` for
`jj git push`, non-destructive `git push` (including `--force-with-lease`),
`jj op integrate`, `jj op restore`, `jj op revert`, and `jj git remote`,
skipping `--help` and non-destructive `--dry-run`. Both are wired as
PreToolUse hooks for Claude (`config/agent/claude/settings.json`), Codex
(`config/agent/codex/hooks.json`), and Antigravity/Jetski (the plugin below).
Both accept native Claude/Codex hook JSON on stdin; only
`validate-commit-message.py` additionally supports `AGENT_COMMIT_COMMAND` for
project wrapper scripts that already extracted a shell command from hook JSON.

When a project should use the same policy, vendor a project-local copy and
register that Python script directly in each runtime adapter. Use a wrapper only
when the project has a real project-specific pre-check, and forward the native
hook payload to this validator instead of reimplementing command detection. Do
not make a shared project depend on `$HOME/.dotfiles` at runtime; sync the
standalone script manually so collaborators get the same behavior.

Keep this checker generic: it validates `<component>: <title>`, rejects common
Conventional Commit type prefixes, AI attribution and agent metadata trailers,
overlong first lines, and interactive commit-message editors. The
[shared VCS policy](../config/agent/global.md#version-control) owns which
authorship metadata belongs in commit messages. Project-specific gates such as
`make fmt`, `make lint`, or product-specific examples belong in a wrapper only
when that extra pre-check exists; otherwise keep them in project docs.

The checker intentionally stays short of being a shell parser. It validates
simple inline `-m/--message` values and allows non-inline message sources such
as `jj describe --stdin` and `git commit -F/--file`, but it does not decode
shell-specific multiline quoting such as `$'...\n...'`. For multiline commit
messages, feed the message through stdin or a temporary message file under
`$TMPDIR` instead of relying on shell escape syntax.

Run hook tests through `mise run test:hooks`, or set `PYTHONDONTWRITEBYTECODE=1`
when invoking `python3 -m unittest` directly. Bare Python test runs write
`__pycache__` into `config/agent/hooks/`.

Antigravity and Jetski run the same hooks through the `dotfiles-agent` plugin
in `config/agent/antigravity/plugin/`, which dotbot links into
`~/.gemini/config/plugins/`. Enabled plugins contribute their `hooks.json`
alongside the personal `~/.gemini/config/hooks.json`, so nothing is synced or
merged into that file. These clients differ from Claude and Codex in payload
shape (camelCase, `toolCall.args.CommandLine`), working directory (the plugin
directory rather than the workspace), and verdict format (a JSON object on
stdout; empty output means no opinion, and user/workspace `PreToolUse` hooks
fail open on non-zero exit since CLI v1.5.25, so blocking requires exit `0`
with `{"decision": "deny", "reason": "..."}`).
`config/agent/hooks/antigravity-hook.py` translates both ways, resolves the
working directory from `toolCall.args.Cwd`, `cwd`, or the first
`workspacePaths` entry, forwards `continuationActive` as `stop_hook_active`,
skips Stop nudges while `fullyIdle` is `false`, and marks subagents
(`rootConversationId != conversationId`) with `AGENT_DELEGATE_WORKER=1` so
subagent completions do not fire or consume the lead's commit nudge; its own
errors fail open like the other adapters. Plugin commands use paths relative to
the plugin directory, which resolve through the symlink to this checkout.
Validate the plugin locally with
`agy plugin validate --strict config/agent/antigravity/plugin` and inspect
active hooks without a model call via `agy -p '/hooks' --output-format json`.
Verified 2026-12-19 with Antigravity CLI 1.6.0.

## Claude Permission Posture

The [shared guidance](../config/agent/global.md) owns the daily approval
boundary. User settings keep `permissions.defaultMode = "auto"` and enable
the Bash sandbox with `autoAllowBashIfSandboxed = true`. In Claude Code
2.1.345 and later, [sandbox auto-allow](https://code.claude.com/docs/en/sandbox-setup#choose-a-sandbox-mode)
does not approve commands in Auto mode. The classifier reviews routine
commands that have no matching permission rule, usually without a human
prompt. Protected-path checks still apply.

The settings list tool cache/install directories explicitly (including
`~/.cache/gh`, aligned with Codex `my-default` and the Antigravity baseline,
so compound shell commands calling `gh` can write `gh run view --log` caches
inside the sandbox), along with the GitHub, package, agent documentation and
Antigravity hosts that Codex's [daily profile](#codex-permission-posture) also
allows. `/private/var/folders/*/*/T/tmp.**` and
`/private/var/folders/*/*/T/xcrun_db-*` are Claude-only `allowWrite`
exceptions: Claude's sandbox rewrites `$TMPDIR` while BSD `mktemp` and Apple
`xcrun` shims still target `DARWIN_USER_TEMP_DIR`, whereas Codex and
Antigravity do not hit that restriction (and Antigravity only accepts literal
paths). New network
destinations follow Claude's native Auto per-command host review. Writes
outside the allowed directories can use the native unsandboxed retry,
reviewed by the Auto classifier. Keep `allowUnsandboxedCommands = true`; do
not add a blanket Bash allow rule, excluded task runner, or a custom approval
hook. `failIfUnavailable = true` prevents a missing sandbox from silently
becoming unrestricted execution.

`enableWeakerNetworkIsolation` lets sandboxed commands reach macOS trustd;
without it, tools on the system TLS stack such as mise fail certificate
checks with `OSStatus -26276`. Codex's Seatbelt profile allows the same
service; the documented cost is a possible exfiltration path through it.
`network.allowLocalBinding` lets tests and development servers listen. Unlike
Codex, a Claude listener on a non-loopback address accepts LAN connections,
so bind development servers to loopback.

`gh` is in `excludedCommands`: it failed TLS verification under Seatbelt and
needs the authenticated session the sandbox withholds (`GH_TOKEN` is
denied), so it runs outside the sandbox through the normal permission flow
instead of failing first and retrying. The narrow inspection
allow rules approve read-only calls; other `gh` calls go to the Auto
classifier. The `gh-cli` skill adds no Bash pre-approvals.

The jj skill pre-approves only [its resource reads](#skill-resource-reads).
Leave jj commands to the host in both settings and skills. Even inspection
prefixes accept extra arguments such as `jj diff --tool` and global
`--config` overrides that can select external programs. A matching Bash
allow rule can also approve an unsandboxed retry. The sandbox keeps
`.git/hooks` and `.git/config` read-only. Old project-local Bash allow rules
are not part of the managed baseline; remove them when migrating so broad
rules such as `Bash(gh run *)` cannot skip review for mutations.

Credential file denies protect shell commands; matching `Read(...)` denies
also protect Claude's file tools. Named credential environment variables are
removed from sandboxed commands. This does not isolate MCP servers, hooks,
LSP servers, browsers, or the whole Claude process. Claude's local-address
guard is not Codex's private-network guard: an approved intranet hostname
can resolve to a private address. This native Auto setup accepts that gap and
adds no outer enforcement layer. An approved unsandboxed retry also leaves
the inner filesystem and network boundary. See [Claude sandboxing](https://code.claude.com/docs/en/sandboxing)
and [permission modes](https://code.claude.com/docs/en/permission-modes).

The `autoMode` block tunes the Auto classifier only; it does not replace the
sandbox or the deny/ask rules, which run before it. It keeps `"$defaults"` in
each list it sets, records that this repository is public, turns unguarded
force pushes and remote ref deletions into a `hard_deny`, and puts unrequested
remote publishing into `soft_deny` so pushes require explicit user
authorization in the conversation alongside `permissions.ask` rules on
`Bash(git push*)` and `Bash(jj git push*)` (without denying
`Bash(git push --force*)`, which would match `--force-with-lease`). Add
trusted orgs, domains, or buckets only when a real block needs them; do not
accept a `/auto-mode-setup` draft wholesale, since it rewrites `environment`
without `"$defaults"`. Check the merged result with `claude auto-mode config`
and wording with `claude auto-mode critique`. See
[auto mode configuration](https://code.claude.com/docs/en/auto-mode-config).

## Claude Desktop Config Template

`config/agent/claude/desktop-config.json` tracks only safe, portable Claude
Desktop preferences (currently global shortcut keys under `preferences`:
`quickEntryShortcut`, `quickEntryDictationShortcut`, and `dictationShortcut`).
It is **not** a symlink target for
`~/Library/Application Support/Claude/claude_desktop_config.json`, which mixes
those keys with local trusted folders, device names, org/account state, and
app-managed runtime notes.

Use the task runner to preview, check, or apply the managed keys (all tasks use
`--if-present`, so machines without a Claude Desktop directory skip cleanly):

```bash
mise run sync:claude-desktop:preview  # Diff only; no writes or backups.
mise run sync:claude-desktop:check    # No writes; exit 1 means managed keys differ.
mise run sync:claude-desktop          # Atomic merge with a timestamped local backup.
```

`config/agent/claude/sync-desktop-config.py` checks semantic equality on
managed keys before writing, so already-synced installs never churn formatting
or create backups. Quit Claude Desktop before applying changes so the running
Electron process does not flush stale in-memory preferences back on exit.
`./install` and `./update` run the same sync automatically, and
`mise run test:claude-desktop-config` (included in `mise run check`) verifies
merging, local-state preservation, idempotency, and malformed-JSON safety.

## Antigravity Permissions

Antigravity CLI (`~/.gemini/antigravity-cli/settings.json`), Jetski CLI
(`~/.gemini/jetski/cli/settings.json`), and Antigravity App
(`~/.gemini/config/config.json`) stay client-owned — no dotfiles symlink or
config sync script manages them. Antigravity CLI writes runtime and personal
state (`trustedWorkspaces`, `model`, `gcp`, `/config` UI preferences, and
`/permissions` allows) directly into `settings.json` (and writes through
symlinks since CLI v1.5.32), while telemetry (`Enable Telemetry` in `/config`)
is account-scoped rather than a file key (verified 2026-12-19 against
`https://antigravity.google/schemas/v1/settings.json`).

Instead of syncing `permissions.deny`/`ask` arrays into CLI-only settings files
(which Antigravity App ignores and which overwrote local `/permissions` edits),
the shared jj reversibility tiers run across Antigravity CLI, App, IDE, and
Jetski via the `dotfiles-agent` plugin's `PreToolUse` hook
(`jj-guard.py --report-ask`):

- `deny`: `--ignore-immutable`, `jj op abandon`, `jj util gc`, and unguarded
  `git push` force/deletion (`--force`, `-f`, `--delete`, `-d`, `--mirror`,
  `--prune`, `+ref`, `:ref`).
- `force_ask`: `jj git push`, non-destructive `git push` (including
  `--force-with-lease`), `jj op integrate`, `jj op restore`, `jj op revert`,
  and `jj git remote` (`--help` and non-destructive `--dry-run` exempt).

Tradeoff: user/workspace `PreToolUse` hooks in `hooks.json` fail open on
execution errors (missing `python3`, timeout, crash) since CLI v1.5.25 and stop
running if the `dotfiles-agent` plugin is disabled, whereas native
`permissions.deny` rules in `settings.json` / `config.json` are enforced
in-process. Keep any machine-specific native rules in `/permissions`.

### Sandbox parity baseline (`agy 1.6.0`)

Verified 2026-12-19 on macOS with `agy 1.6.0`:

- **Literal absolute paths only**: Outside-workspace `read_file(...)` and
  `write_file(...)` rules only match literal absolute paths (verified: `~/`,
  `$HOME`, `${HOME}`, `/Users/*`, `**/`, and bare filenames do not match
  outside-workspace paths or mount sandbox directories). Keep expanded paths in
  the local client-owned `settings.json`, never hardcoded in this repository.
- **Toolchain mounts**: On macOS, Antigravity's built-in Seatbelt sandbox
  already allows reading `~/Library/Caches/mise`, `~/.cache/uv`,
  `~/.local/share/uv`, `~/.bun/install/cache`, `~/Library/Caches/bun`,
  `~/.cargo`, and `~/.rustup`. Only `mise`'s three XDG paths
  (`~/.local/share/mise`, `~/.local/state/mise/packslip`, `~/.config/mise`,
  plus `<dotfiles>/config/mise` so symlinked `config.toml` resolves in other
  workspaces) are blocked by default. Adding `write_file(<abs>)` mounts the
  directory read-write inside the sandbox (and also pre-approves `write_file`
  on that directory).
- **Credential denies in `auto` mode**: Since CLI v1.5.14, `auto` mode allows
  the `read_file` tool to read outside-workspace files without prompting. Add
  literal `read_file(<HOME>/...)` denies for the shared credential paths
  (`~/.ssh`, `~/.aws`, `~/.oci`, `~/.kube`, `~/.codex/auth.json`,
  `~/.claude/.credentials.json`, `~/.cargo/credentials.toml`, `~/.netrc`,
  `~/.npmrc`); denying `read_file` implicitly denies `write_file` and covers
  both file tools and sandboxed commands (including `~/.cargo/credentials.toml`
  inside the mounted `~/.cargo` directory). Keeping native
  `command(jj op abandon)` and `command(jj util gc)` denies adds fail-closed
  defense-in-depth alongside the `dotfiles-agent` hook (remove any older
  `command(jj git push)` deny so authorized pushes can reach the hook's
  `force_ask` prompt).
- **Outbound network allowlist**: `read_url(<domain>)` in `permissions.allow`
  compiles into the sandbox's outbound allowlist (covering subdomains) and
  pre-approves `read_url_content` for those domains without granting browser
  `execute_url`.
- **Host gaps vs Claude Code and Codex**: Antigravity CLI `settings.json` has
  no `failIfUnavailable` hard-fail toggle (falls back to `request-review`), no
  `allowLocalBinding` toggle (local dev servers rely on unsandboxed review),
  and no shell `envVars` filter (avoid exporting long-lived API tokens in shell
  startup files). Built-in Seatbelt also blocks `bunfig.toml` by filename, so
  colocated `jj` writes inside this dotfiles checkout still require unsandboxed
  execution.

To union-merge this baseline into a new machine's local
`~/.gemini/antigravity-cli/settings.json` without clobbering local `/config` or
`/permissions` state (run from the dotfiles checkout):

```bash
cfg="$HOME/.gemini/antigravity-cli/settings.json"
[ -f "$cfg" ] || printf '{}\n' >"$cfg"
cp -p "$cfg" "${cfg}.$(date +%Y%m%d-%H%M%S).bak"
tmp="$(mktemp "${TMPDIR:-/tmp}/agy-settings.XXXXXX")"
jq --arg home "$HOME" --arg repo "$PWD" '
  def uniq_union($add): ((. // []) + $add) | reduce .[] as $x ([]; if index($x) then . else . + [$x] end);
  .permissions.deny |= uniq_union([
    "read_file(\($home)/.ssh)",
    "read_file(\($home)/.aws)",
    "read_file(\($home)/.oci)",
    "read_file(\($home)/.kube)",
    "read_file(\($home)/.codex/auth.json)",
    "read_file(\($home)/.claude/.credentials.json)",
    "read_file(\($home)/.cargo/credentials.toml)",
    "read_file(\($home)/.netrc)",
    "read_file(\($home)/.npmrc)",
    "command(jj op abandon)",
    "command(jj util gc)"
  ]) |
  .permissions.allow |= uniq_union([
    "read_file(\($home)/.config/mise)",
    "read_file(\($repo)/config/mise)",
    "write_file(\($home)/.local/share/mise)",
    "write_file(\($home)/.local/state/mise/packslip)",
    "write_file(\($home)/.cache/gh)",
    "write_file(\($home)/Library/Caches/org.swift.swiftpm/manifests)",
    "write_file(\($home)/working/jj-workspaces)",
    "read_url(cerberus.fish)",
    "read_url(github.com)",
    "read_url(githubusercontent.com)",
    "read_url(pypi.org)",
    "read_url(pythonhosted.org)",
    "read_url(npmjs.org)",
    "read_url(nodejs.org)",
    "read_url(bun.sh)",
    "read_url(mise.jdx.dev)",
    "read_url(mise-versions.jdx.dev)",
    "read_url(crates.io)",
    "read_url(rustup.rs)",
    "read_url(rust-lang.org)"
  ])
' "$cfg" >"$tmp" && chmod 600 "$tmp" && mv "$tmp" "$cfg"
```

## Codex Config Template

`config/agent/codex/config.toml` is a safe template, **not** a symlink target for
`~/.codex/config.toml`. Keep personal, runtime, and project trust state in the
local Codex config. If copying the template's permission profile into the local
config, do not mix it with legacy `sandbox_mode` / `[sandbox_workspace_write]`
settings; use one sandbox configuration model per session.

This setup targets the current user's local `~/.codex/config.toml`.
Host-wide requirements and administrator policy are outside its scope.
The permission behavior below was checked against
[Codex CLI 0.177.4](https://github.com/openai/codex/releases/tag/rust-v0.177.4).

Use the task runner to inspect or apply the template:

```bash
mise run sync:codex:preview  # Diff only; no writes or backups.
mise run sync:codex:check    # No writes; exit 1 means managed defaults differ.
mise run sync:codex         # Apply with a timestamped local backup.
```

These tasks run `config/agent/codex/sync-config.py` through `uv`; the script is
not directly executable. Source and local TOML must parse before migration,
and the generated TOML is validated before writing. A second apply makes no
change or additional backup. `mise run test:codex-config` checks migration,
local-state preservation, read-only preview/check, backups, and idempotency;
it is included in `mise run check`.

`./install` runs this sync after installing dev tools, and `./update` runs it
after updating dev tools.

| Settings | Owning source | Sync behavior |
| --- | --- | --- |
| Model and reasoning effort, including plan mode | Local Codex client | Preserve existing choices. A new install uses client defaults, so set the [lead model](../config/agent/skills/agent-delegate/references/model-research.md#tier-map) explicitly. |
| Web search, approval policy/reviewer, default permission selection | `config/agent/codex/config.toml` | Replace the managed top-level keys. |
| All `permissions.*`, `[features.network_proxy]`, shell inheritance/filters, TUI | Same template | Replace managed sections, remove retired definitions and preserve the client's local `tui.screen_reader_detection_done` flag. |
| Projects/trust, hooks state, MCP, marketplaces/plugins, apps, desktop state, other feature toggles | Local `~/.codex/config.toml` | Preserve unmanaged settings, including `[shell_environment_policy.set]`. |
| A running task's permission selection | That task's native permission controls | Observe separately; a file sync does not prove an existing task changed modes. |

The template owns every `permissions.*` table. Keep `my-default` selected
for daily work. For [read-only reviews](../config/agent/skills/agent-delegate/references/codex-cli.md#read-only-review),
narrow that profile for one invocation to preserve its sensitive-path denies.
A sync removes local-only profiles. Update worker references before renaming.

The sync removes legacy `sandbox_mode` / `[sandbox_workspace_write]` and
migrates the old `[features] network_proxy` scalar to the template's managed
table. Do not keep both proxy representations in one TOML file. The table
form is the representation this sync publishes.

New local threads use the configured default unless the client overrides it.
Check the [desktop permission control](https://learn.chatgpt.com/docs/sandboxing?surface=app)
below the composer. Choose the named or custom profile if needed. The
**Approve for me** preset uses the built-in workspace boundary. Avoid
`--sandbox` and `--approve-for-me` when the daily profile is required.
In the CLI, [`/permissions my-default --approval-policy=on-request --reviewer=auto_review`](https://learn.chatgpt.com/docs/cli/slash-commands#update-permissions-with-permissions)
selects it for the current session.

### Local VM administration

Choose `my-infra` **before the first message** in a new desktop chat or run
`my-infra codex` from the project directory. Verify `on-request` and
`auto_review`. Keep `my-default` as the global default. Check for drift
with `mise run sync:codex:check` after changing desktop presets.

The [profile](../config/agent/codex/config.toml) [extends `my-default`](https://learn.chatgpt.com/docs/permissions).
`my-default` owns everything both profiles need: workspace rules, development
tools, Git and jj configuration, skills, plugin files and build caches. Add
shared access there by name, even where its broad read already covers the path,
so `my-infra` inherits it and lists only its own differences.

On macOS, Git needs read access to `~/.config` to follow the directory link
and to both linked configuration files. This also makes other files under
`~/.config` readable, including any credentials stored there.

In `my-infra`, empty tables clear inherited rules. Replace the broad `:root`
read with `:minimal` and disable the whole Cargo root before clearing the
daily denies. Keep credential paths outside all ordinary grants and open a
narrow project workspace. Only `my-infra` adds Tart storage and allows all
proxy destinations, including private addresses. The sync expands the two VM socket directories for
[Seatbelt](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/sandboxing/src/seatbelt.rs#L243-L250).

| Operation | What to expect |
|---|---|
| Manage VM storage or use `tart exec` | The control socket is available inside the sandbox. Guest commands require a running VM and a responsive Tart Guest Agent. |
| Boot a macOS VM | Request native review for the launch if desktop services are blocked. Even [headless Tart](https://github.com/cirruslabs/tart/blob/2.43.0/Sources/tart/Commands/Run.swift#L733-L739) uses AppKit. |
| SSH from the Mac | Follow the [shared VM guidance](../config/agent/global.md#execution). Test `true` with strict host key verification. Request native review for the exact command if the alias or direct connection is unavailable. |

The [macOS proxy](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/sandboxing/src/seatbelt.rs#L285-L322)
can allow HTTPS while direct DNS and TCP remain restricted. The shell
filter excludes `SSH_AUTH_SOCK` across profiles. Name resolution precedes
authentication.

**Review boundary.** An approved escalation can give that command full
host access. This applies to other commands too. Existing command allow
rules still apply. The daily profile's explicit read denies instead keep
[approved commands sandboxed](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/core/src/tools/sandboxing.rs#L265-L280).
Switching named profiles in a running chat can
[preserve those denies](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/protocol/src/permissions.rs#L916-L945)
or leave `approval_policy = "never"` after Full access. Check the effective
settings on the next turn. Verified on 2026-12-21 with the desktop runtime
0.179.0-alpha.5.1 and CLI 0.179.0.

### Recover an existing thread after a profile rename

If the picker lists `my-default` but the selection reverts, a loaded thread
can still have the old profile list. Even an [explicit resume can rejoin the
loaded thread](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/app-server/src/request_processors/thread_processor.rs#L4966-L5021)
without applying the change. Let active work finish, fully quit the client
and reopen the thread. Select the profile again.

If the [saved name no longer exists](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server/tests/suite/v2/thread_resume.rs#L2179-L2237),
explicitly resume the unloaded daily thread with
`codex -c 'default_permissions="my-default"' resume <thread-id>`.
Keep restricted workers and other intentional selections intact. Avoid
text replacement in session logs, where the same name can occur in messages.

Verified on 2026-12-14 with isolated App Server threads on 0.177.3 and
0.177.4. After renaming `workspace-tool-caches`, a loaded thread rejected
the new name with `-32600`. A cold `thread/resume` with
`permissions: "my-default"` succeeded and the next cold resume retained
that selection without an override.

## Codex Permission Posture

Shared Codex execpolicy rules live in `config/agent/codex/rules/agent.rules`,
which dotbot links to `~/.codex/rules/agent.rules`. Keep
`~/.codex/rules/default.rules` as Codex's local mutable allow-list state.
The [shared guidance](../config/agent/global.md) owns the daily approval
boundary. Build and test runners have no outside-sandbox allow rules: their
repository-defined code runs inside the permission profile, without an extra
review. Missing access goes through native approval instead of making the
whole task runner an unrestricted host process.

An execpolicy `allow` can skip review and sandboxing. With denied reads,
[Codex keeps filesystem restrictions](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core/src/tools/sandboxing.rs#L245-L280)
even on an allow match. Keep jj inside the profile. Broad jj prefixes also
accept `--config` or `--tool` arguments that can select arbitrary programs.
Codex protects top-level `.git` under writable roots. The
profile grants workspace `.git` writes for colocated snapshots, commits, and
`jj git fetch` over HTTPS, and keeps `.git/hooks` and `.git/config` read-only
because a later unsandboxed Git run would execute them (Claude's sandbox
protects the same paths). `.jj` is not a protected name and needs no grant.
The remaining jj and push rules follow the
[shared VCS policy](../config/agent/global.md#version-control): the guidance
decides when a request authorizes a recoverable step or push; repo-wide
`jj op` rollbacks, workspace mutations, remote configuration, `jj git push`,
and `git push` prompt in `agent.rules`; `jj op abandon`, `jj util gc`, and
unguarded `git push` force/deletion (via `jj-guard.py`) are forbidden. Host
gaps vs Claude Code and Antigravity: `approvals_reviewer = "auto_review"`
routes `prompt` rules to the AI reviewer rather than guaranteeing a human
confirmation dialog (pass `-c 'approvals_reviewer="user"'` when human sign-off
is required), and `my-default`'s `~/.ssh` deny blocks SSH pushes inside the
sandbox (HTTPS via `gh auth git-credential` or native escalation is needed).
Only selected
GitHub CLI queries have shared allow rules. Keep authentication diagnostics
and shell wrappers subject to native review. The Stop hook runs through
its own declaration.
Prefix rules match trailing arguments. Keep them narrow.

Secondary jj workspaces and Git worktrees live under `~/working/jj-workspaces`
(mode `0700`, granted in `my-default` via `workspace_roots`). Shared repo
metadata lives in the primary checkout outside those roots, so jj writes there
use native approval unless a long-lived session grants only the verified
metadata directories with `--add-dir` (never a whole parent checkout).

The [daily profile](../config/agent/codex/config.toml) extends `:workspace`
with the listed cache and install directories and the Git metadata grant
above. It allows GitHub and package distribution hosts for downloads, the
agent clients' documentation sites, `api.anthropic.com` for Claude Code
requests and `platform.claude.com` for
[OAuth refresh](https://code.claude.com/docs/en/network-config#network-access-requirements).
The same profile allows individual Google hosts for Antigravity sign-in,
account lookup (including the profile photo), quota checks and
[model requests](https://antigravity.google/docs/business/networking/).
Every command using this profile can reach the listed hosts. The proxy
cannot limit a host grant to one CLI or API path. A worker's own sandbox
can further restrict its tools, but it cannot allow a host that the
outer proxy blocks.

After syncing new hosts, verify them in a fresh Codex session. A running
thread and its subagents can retain the earlier network policy. Follow
the [on-demand ACP recipe](../config/agent/skills/agent-delegate/references/antigravity-cli.md#on-demand-acp)
to test a model turn and resume in separate processes. Login and quota
checks alone do not exercise every request made during worker startup.

Claude Code also creates and removes `~/.claude/.oauth_refresh.lock` during
refresh. Keep it out of the writable roots. On macOS,
[Codex protects each writable directory root from removal](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/sandboxing/src/seatbelt.rs#L460-L465).
Granting just the lock directory can leave a stale lock. Keep the parent
directory read-only and use the [Claude worker recovery procedure](../config/agent/skills/agent-delegate/references/claude-cli.md#expired-login)
if refresh fails.

Loopback listeners and the listed loopback destinations are permitted for
local tests and development servers. Enabling `allow_local_binding` also
removes the proxy's local/private-address guard for otherwise allowlisted
hosts. The outbound domain allowlist remains active. Other destinations,
SSH-agent/Docker sockets, and additional write locations still require
native approval.
Explicit credential read denies and child-environment filters reduce
the login material available to sandboxed commands. The agent client retains
its own login, and the existing GitHub CLI inspection exception retains its
normal authenticated workflow.

Codex Desktop injects indexed Git overrides for its Sites helper. The
[default environment filters](https://github.com/openai/codex/issues/56955)
drop the keys but leave the count and values, which breaks Git and jj
even for local reads. The template drops the remaining parts too. Tool
shells therefore do not inherit indexed Git overrides, including the
Sites helper. Keep the default secret filters enabled. Revisit this
workaround when Codex handles the group together.

Access beyond this profile follows `on-request` approval with the native
`auto_review` reviewer. Full command escalation can run outside the sandbox;
it is broader than a narrow permission grant. Do not add a broad runner allow
rule to suppress that review. Read-only/headless workers keep their explicitly
selected profile and approval policy.

The approval reviewer runs when an action reaches an approval boundary;
ordinary commands already contained by the profile do not receive an extra
review. A host allowance grants connectivity, not permission to publish,
delete, send messages, or transmit project data. Those actions still require
the authorization described in the shared guidance. An allowed destination
can receive readable project data; this is not a download-only policy.

If networking fails, first check the active task's mode and run the read-only
drift check. An HTTP CONNECT 403 with `blocked-by-allowlist` is a proxy-policy
rejection, not evidence of an expired service token or an origin IP ban.
Prefer a destination-specific grant when available. A full command
escalation can expand both filesystem and network access.

The experimental proxy enforces the domain list. The
[inline host-approval callback](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core/src/session/session.rs#L1808-L1825)
requires managed network requirements. With the user proxy alone, expect
unlisted destinations to be blocked even with automatic review enabled. See
[managed configuration](https://learn.chatgpt.com/docs/enterprise/managed-configuration#configure-network-access-requirements).

To verify the default without running a model, start an ephemeral App Server
thread with experimental API support, omitting both `sandbox` and `permissions`.
Check [`activePermissionProfile.id`](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server-protocol/src/protocol/v2/thread.rs#L224-L236),
`approvalPolicy` and `approvalsReviewer`. On 2026-12-13 the CLI 0.177.4
and desktop-bundled 0.177.3 binaries both reported the configured profile.
Explicit `sandbox: "workspace-write"` dropped the profile ID while the
legacy sandbox type still read `workspaceWrite` in both cases. This probe
does not establish the selection in an existing desktop chat.

If automatic review is unavailable or times out, the action may remain
unexecuted. Use the native human-review route rather than granting full
access. For a fresh CLI invocation with the managed defaults installed,
`codex -c 'approvals_reviewer="user"'` changes only the reviewer for that run.
Desktop permission controls can also change the sandbox selection, so inspect
the resulting effective mode before relying on the named profile.

These rules cover sandboxed local commands. MCP, apps, browsers, the client's
service traffic, and approved full escalations have separate controls. Keep
MCP latency diagnosis separate from shell proxy checks. See
[Codex permissions](https://learn.chatgpt.com/docs/permissions) and
[Auto-review](https://learn.chatgpt.com/docs/sandboxing/auto-review).
`web_search = "live"` separately controls the hosted web-search tool.
