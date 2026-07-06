# Claude Code CLI worker

Use a trusted directory. Print mode skips the trust dialog and may load
project instructions and hooks. Check `claude auth status` for a Claude plan
login in the launch environment. API keys and provider settings can take
precedence. Plan limits and usage credits still apply. See [authentication
precedence](https://code.claude.com/docs/en/authentication#authentication-precedence)
and [plan usage](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).

Set `model` from [Model selection](../SKILL.md#model-selection) and `dir`
to a private directory under `$TMPDIR`. For a self-contained batch or second
opinion, include all inputs in the [worker brief](../SKILL.md#handoff)
at `$dir/brief.md` and run there.

```bash
cd "${dir:?set the brief directory}" &&
    AGENT_DELEGATE_WORKER=1 claude -p --model "${model:?select a worker model}" \
        --tools '' --strict-mcp-config --permission-mode dontAsk \
        --output-format json <brief.md >result.json 2>stderr.log
```

For repository inspection, run from the trusted checkout with
`--tools Read,Glob,Grep` and redirect all three files via `"$dir/…"`.
For a bounded edit, include only the required file tools. `--tools` exposes
capabilities. It does not authorize writes or enforce file scope. Check the
existing permissions for the named files before dispatch. `dontAsk` denies
calls needing a prompt. If the CLI lacks access, return the gap or use an
authorized native worker. Keep the write set in the brief.

The outer sandbox can also block login or network access. Use the host's
normal approval flow for that invocation or another authorized route.

Check the exit status and JSON result for errors before using `.result`.
For follow-ups, pass `--resume "$session_id"` with the returned `.session_id`.
Keep the working directory, model, restrictions and `AGENT_DELEGATE_WORKER=1`
prefix. Use fresh output paths. The prefix skips the optional commit reminder
for this invocation only. See the [CLI reference](https://code.claude.com/docs/en/cli-reference)
and [print mode](https://code.claude.com/docs/en/headless). Flags checked
with Claude Code 2.1.345 `--help` on 2026-12-12. Live dispatch remains
unverified.
