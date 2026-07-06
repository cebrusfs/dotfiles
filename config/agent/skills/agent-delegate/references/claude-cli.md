# Claude Code CLI worker

Use a trusted directory. Print mode skips the trust dialog and may load
project instructions and hooks. Use `claude auth status` when plan login
needs verification. Avoid [`--bare`](https://code.claude.com/docs/en/headless#start-faster-with-bare-mode)
because it skips claude.ai login. API keys and provider settings can take
precedence. Plan limits and usage credits still apply. See [authentication
precedence](https://code.claude.com/docs/en/authentication#authentication-precedence)
and [plan usage](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).

## Expired login

A local login check can pass while the API rejects an expired token.
For an explicit expiry error from Codex, check the
[active profile and refresh restrictions](../../../../../docs/agent-config.md#codex-permission-posture).
If the sandbox blocked refresh, request native review for just the
[Claude usage check](plan-limits.md#claude-code) in an empty trusted
directory. Keep the task and its data out of the recovery command.
Let Claude manage its credentials and lock. Never copy tokens, clear
locks or grant its whole configuration directory.

Require fresh usage data before retrying the worker in the original
sandbox. Check for partial results first. If access still fails or the
check returns no limits, use the [fallback route](../SKILL.md#routes).
Request interactive sign-in only if Claude cannot renew its own session.

## Launch

Set `model` and `effort` from [Model selection](../SKILL.md#model-selection).
Put the [worker brief](../SKILL.md#handoff) in `$dir/brief.md`. For a
self-contained batch or blind review, include all inputs in the brief
and set `workdir` to an empty trusted directory. Use absolute paths for
both directories.

Claude Code 2.1.347 accepts `--effort <level>` (`--help`, 2026-12-17).
For comparisons, check [effort overrides](https://code.claude.com/docs/en/model-config#adjust-effort-level).
[Native subagents](https://code.claude.com/docs/en/sub-agents#choose-an-effort-level)
on another model do not automatically inherit the lead's session effort.

```bash
cd "${workdir:?set the worker directory}" &&
    AGENT_DELEGATE_WORKER=1 claude -p --model "${model:?select a worker model}" \
        --effort "${effort:?select a worker effort}" \
        --tools '' --disallowedTools 'mcp__*' --strict-mcp-config \
        --permission-mode dontAsk \
        --output-format json <"${dir:?set the brief directory}/brief.md" \
        >"$dir/result.json" 2>"$dir/stderr.log"
```

For repository inspection, use the verified workspace as `workdir` and
`--tools Read,Glob,Grep`. For an authorized edit to one existing file,
replace `--tools ''` with these arguments, adapting the example path:

```bash
--tools Read,Edit --allowedTools 'Edit(/task.txt)'
```

The [CLI rule](https://code.claude.com/docs/en/permissions#how-path-patterns-match)
anchors `/task.txt` at the primary working directory. It adds an approval
without revoking other grants. Keep `dontAsk` and verify the outer boundary.
Claude Edit can fail with EPERM when only the file is writable. Use a
verified isolated workspace with room for temporary writes and protect
unrelated paths. Check the actual diff even after a successful result.

## Worker brief notes

| Worker | Watch for |
|---|---|
| [Opus 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6) | May treat another agent's warning as a rule and leave work unfinished. Can spend long on tests and builds. State which rules bind and how much testing is wanted. |
| [Sonnet 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6) | Checks less at lower effort, sometimes omits details from reports or makes unrequested changes. Ask for every change, failure and untested part, and inspect the diff. |
| [Haiku 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-haiku-5-5) | At low and medium, sometimes reports code as done without running a check. Name the required check. |
| [Fable 5.2](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2) | Plans and orchestrates well in early tests. Stops early more often at low and medium. At levels such as xhigh and max it can start subagents to review its own work. |

## Plan for follow-ups before launch

For a one-off run, add `--no-session-persistence`.

### Same process

For immediate follow-ups with a bidirectional job handle, replace
`--output-format json` and the file redirections with
`--input-format stream-json --output-format stream-json --verbose --no-session-persistence`.
Keep stdin open, drain stdout separately from stderr and send one JSON
line per turn. Put the brief in `content`, encoded as a JSON string.

```json
{"type":"user","message":{"role":"user","content":"<brief>"},"parent_tool_use_id":null,"session_id":""}
```

Wait for a successful `result` event with the same session ID before
sending the next delta. Bound the wait. Close stdin and check exit status
when finished. This avoids a transcript grant but cannot survive a restart.

### Across processes

Plan [transcript access](https://code.claude.com/docs/en/agent-sdk/sessions)
from the first turn. A returned ID alone does not prove the session was saved.

For resume under the Codex [daily profile](../../../../../docs/agent-config.md#codex-permission-posture),
request native approval for just the new transcript.

1. Generate a fresh UUID and pass `--session-id <uuid>` on launch. For the
   standard local store, verify the existing project directory under
   `~/.claude/projects/<encoded-cwd>/` and an unused `<uuid>.jsonl` path.
   Reject symlinks. Never open the whole history directory for writes.
2. For an approved host invocation, scope the **additional** grant to
   that file. This example keeps all existing daily writes:
   `codex sandbox --include-managed-config -P my-default -c 'permissions.my-default.filesystem={"<transcript-path>"="write"}' -- claude …`.
   For bounded edits, use the [read-only parent and Git reset](codex-cli.md#read-only-review)
   with API networking retained. In one filesystem table grant writes to
   the isolated directory and transcript, and mark `.jj`, `.claude` and
   unrelated files read-only. Retain the launch flags and worker prefix.
   An inner sandbox cannot widen a restricted parent.
3. Check the returned ID and that the file exists without reading history.
   Repeat the same grant on resume. If persistence is unavailable, use
   a fresh worker with the necessary evidence and only the remaining work.

For other access failures use the host's native review for that invocation
or another authorized route. Check for partial results before retrying.

## Report and resume

Use the host job handle for progress. JSON mode returns the result at the
end. Check the process exit status and inspect the result before accepting
the evidence. An empty or interrupted run may have no session ID.

```bash
jq -e 'select(.type == "result" and .subtype == "success" and
    .is_error == false and .num_turns > 0 and (.result | strings | test("\\S"))) |
    {session_id, result}' "$dir/result.json"
```

For automated batch checks, pass [`--json-schema`](https://code.claude.com/docs/en/headless)
with the schema as JSON. Require a successful result with `structured_output`
in place of the text check above and reconcile its IDs against the input.

For cost comparisons, include error results too. Since Claude Code 2.1.277,
[resumed totals](https://code.claude.com/docs/en/agent-sdk/cost-tracking#accumulate-costs-across-multiple-calls)
include earlier spend. Use the latest intact totals per session, or their
delta for a follow-up. The dollar figure is an estimate.

```bash
jq -c '{session_id, modelUsage, total_cost_usd}' "$dir/result.json"
```

On failure inspect stderr and any error result. For a saved follow-up,
use `--resume "${session_id:?missing worker ID}"` with the returned
`.session_id`. Omit `--session-id` and avoid `--continue`. Keep `workdir`, model,
effort, restrictions and `AGENT_DELEGATE_WORKER=1` prefix. Use a fresh `dir` for
the new brief and outputs. The prefix skips the optional commit reminder
for this invocation only. See the [CLI reference](https://code.claude.com/docs/en/cli-reference)
and [print mode](https://code.claude.com/docs/en/headless). Verified
2026-12-14 with Codex CLI 0.177.4 and Claude Code 2.1.346 on macOS: multi-turn
input in one process, and resume by ID across processes with one writable
transcript and an isolated jj directory.
