# Subscription capacity

Reuse recent readings for the applicable model and task. The shared
`plan-headroom` hook caches these zero-turn lookups and injects a compact
one-line note when fresh. Each plan has its own limits. Equal percentages
can represent different amounts of work. A failed lookup says nothing
about available capacity.

## Codex

Prefer the Codex app's `get_usage_limits` or an existing initialized
[app server](https://learn.chatgpt.com/docs/app-server#auth-endpoints).
From Claude Code, use one `codex app-server --stdio` connection for both
login and limits. No separate login command, thread or model turn is needed.
If this launch environment already blocked App Server startup, request
[native review](codex-cli.md#launch) for the lookup directly. An early EOF
is a failed check, even if a wrapper exits successfully.

Use a bounded, bidirectional JSONL exchange. Wait for success on ID 1
before sending `initialized` and ID 2. Keep only `result.account.type`
from reply 2. Stop unless it is `chatgpt`. Send ID 3 only if limits matter.
Match replies by ID, ignore notifications and keep stdin open until the
last reply. Close the connection you started and wait for exit.

```jsonl
{"id":1,"method":"initialize","params":{"clientInfo":{"name":"plan_check","version":"1.0"}}}
{"method":"initialized"}
{"id":2,"method":"account/read","params":{"refreshToken":false}}
{"id":3,"method":"account/rateLimits/read","params":{"excludeResetCreditDetails":true}}
```

From reply 3, prefer the applicable
`rateLimitsByLimitId` bucket, falling back to `rateLimits`. Read each
window's `windowDurationMins`, `usedPercent` and `resetsAt` (Unix seconds).
Use [`ordinaryUsageAllowed`](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server-protocol/src/protocol/v2/account.rs#L373-L380)
on `result` for availability. Missing values are unknown. A reset time alone
cannot confirm recovery. Discard identifiers and raw replies.

## Claude Code

In Claude Desktop, call `mcp__ccd_session_mgmt__get_usage` directly to
avoid Bash sandbox restrictions (verified 2026-12-23 in Claude Desktop).
In the CLI, use `/usage`. For a headless check, verify
[plan login](claude-cli.md) and run in an empty trusted directory with
shell `pipefail` enabled.

```bash
AGENT_DELEGATE_WORKER=1 DISABLE_TELEMETRY=1 claude -p '/usage' \
    --safe-mode --no-session-persistence --tools '' \
    --strict-mcp-config --no-chrome --permission-mode dontAsk \
    --output-format stream-json --verbose </dev/null |
    jq -ce 'select(.type == "assistant") |
        select(all(.message.content[]?.text? // "";
            test("last-known|cached|stale"; "i") | not)) |
        .usage_report.rate_limits.limits | arrays |
        map({kind, scope, percent, resets_at}) | select(length > 0)'
```

`--safe-mode` keeps claude.ai login while skipping `CLAUDE.md`, skills,
hooks, MCP servers and plugins (verified 2026-12-24 with Claude Code
2.1.357: `0.33s`, 0 turns, 0 tokens, 0 hooks). Scope
[`DISABLE_TELEMETRY`](https://code.claude.com/docs/en/env-vars) to this
lookup. It avoids a blocked telemetry request under the Codex daily proxy
and also disables feature-flag fetching. Inside Claude Code's Bash
sandbox, request `api.anthropic.com` in `allowed_domains` (verified
2026-12-23).

The [experimental report](https://code.claude.com/docs/en/agent-sdk/typescript#sdkusagereport)
gives percent used and an optional ISO 8601 reset time. This built-in
command can succeed with zero model turns. Ignore empty results and
[last-known readings](https://code.claude.com/docs/en/costs#when-the-usage-request-fails).
The filtered output alone cannot establish freshness.

Verified 2026-12-13 with Claude Code 2.1.346 and codex-cli 0.177.4. Claude's
Bash sandbox blocks App Server startup for the combined login and limits
lookup, so that command needs approval. The scoped Claude lookup works inside
the Codex daily profile (verified 2026-12-14).

## Antigravity

Use `AGY_CLI_DISABLE_AUTO_UPDATE=true agy --no-server usage --json 2>/dev/null`
(or the CLI's `/usage`, see [docs](https://antigravity.google/docs/cli/commands/usage/)).
Discarding stderr keeps sandbox log lines out of `jq`. In a successful JSON
response, match the selected model to its group in `.command.data.groups[]`.
Read each `.buckets[]` entry's `remaining_fraction` or `remaining_amount`
and `reset_time`. Models in one group share capacity. Count a partner model
run through `agy` against that group, even if another plan offers the same
model.

Missing amounts are unknown. A login alone cannot distinguish included
quota from [separate billing](https://antigravity.google/docs/plans/).
The usage command is unavailable with a Gemini API key. Check the
[worker's billing route](antigravity-cli.md#before-launch) before dispatch.

Verified 2026-12-24 with `agy 1.6.3`: `agy --no-server usage --json`
reported five-hour and weekly fractions in `3.37s` with zero model turns,
zero tokens and `agy server status` still `inactive`.
