# Claude Code CLI worker

Use a trusted directory. Print mode skips the trust dialog and may load
project instructions and hooks. Use `claude auth status` when plan login
needs verification. Avoid [`--bare`](https://code.claude.com/docs/en/headless#start-faster-with-bare-mode)
because it skips claude.ai login. API keys and provider settings can take
precedence. Plan limits and usage credits still apply. See [authentication
precedence](https://code.claude.com/docs/en/authentication#authentication-precedence)
and [plan usage](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).

## Launch

Set `model` from [Model selection](../SKILL.md#model-selection). Put the
[worker brief](../SKILL.md#handoff) in `$dir/brief.md`. For a self-contained
batch or blind review, include all inputs in the brief and set `workdir`
to an empty trusted directory.
Use absolute paths for both directories.

Claude Code 2.1.346 accepts `--effort <level>` (`--help`, 2026-12-13).
For comparisons, check [effort overrides](https://code.claude.com/docs/en/model-config#adjust-effort-level).
[Native subagents](https://code.claude.com/docs/en/sub-agents#choose-an-effort-level)
on another model do not automatically inherit the lead's session effort.

```bash
cd "${workdir:?set the worker directory}" &&
    AGENT_DELEGATE_WORKER=1 claude -p --model "${model:?select a worker model}" \
        --tools '' --strict-mcp-config --permission-mode dontAsk \
        --output-format json <"${dir:?set the brief directory}/brief.md" \
        >"$dir/result.json" 2>"$dir/stderr.log"
```

For repository inspection, set `workdir` to the verified workspace and
use `--tools Read,Glob,Grep`.
For a bounded edit, include only the required file tools. `--tools` exposes
capabilities. It does not authorize writes or enforce file scope. Check the
existing permissions for the named files before dispatch. `dontAsk` denies
calls needing a prompt. If the CLI lacks access, return the gap or use an
authorized native worker. Keep the write set in the brief.

The outer sandbox can block login, network access or session storage.
Use the host's native review for that invocation or another authorized
route. Check for partial results before retrying.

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

On failure inspect stderr and any error result. For an in-scope follow-up,
add `--resume "${session_id:?missing worker ID}"` after `-p` using the
returned `.session_id`. Avoid `--continue`. Keep `workdir`, the model,
restrictions and `AGENT_DELEGATE_WORKER=1` prefix. Use a fresh `dir` for
the new brief and outputs. The prefix skips the optional commit reminder
for this invocation only. See the [CLI reference](https://code.claude.com/docs/en/cli-reference)
and [print mode](https://code.claude.com/docs/en/headless). Verified
a text-only batch and a follow-up with Claude Code 2.1.346 on
2026-12-13. Repository tool access remains unverified.
