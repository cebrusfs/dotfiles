# Subscription capacity

Reuse recent readings for the applicable model and task. Each plan has
its own limits. Equal percentages can represent different amounts of work.
A failed lookup says nothing about available capacity.

## Codex

Use the Codex app's read-only `get_usage_limits` tool when available.
An existing [app server](https://learn.chatgpt.com/docs/app-server)
connection also supports `account/rateLimits/read`. Prefer the applicable
bucket in `rateLimitsByLimitId`, falling back to `rateLimits` on older
clients. Check `usedPercent` and `resetsAt` (Unix seconds) for each
available window. Missing fields are unknown.

## Claude Code

Use `/usage`. For a headless check, verify [plan login](claude-cli.md)
and run in an empty trusted directory with shell `pipefail` enabled.

```bash
AGENT_DELEGATE_WORKER=1 claude -p '/usage' --no-session-persistence \
    --tools '' --strict-mcp-config --permission-mode dontAsk \
    --output-format stream-json --verbose </dev/null |
    jq -c 'select(.type == "assistant") |
        select(all(.message.content[]?.text? // "";
            test("last-known usage"; "i") | not)) |
        .usage_report.rate_limits.limits | arrays |
        map({kind, scope, percent, resets_at})'
```

The [experimental report](https://code.claude.com/docs/en/agent-sdk/typescript#sdkusagereport)
gives percent used and an optional ISO 8601 reset time. This built-in
command can succeed with zero model turns. Ignore empty results and
[last-known readings](https://code.claude.com/docs/en/costs#when-the-usage-request-fails).
The filtered output alone cannot establish freshness.

Verified the Codex app tool and Claude Code 2.1.346 report on 2026-12-13.
