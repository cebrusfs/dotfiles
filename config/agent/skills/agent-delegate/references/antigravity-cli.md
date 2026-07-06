# Antigravity CLI worker

## Before launch

Check `agy login --status` and confirm the selected model uses included
[Antigravity quota](plan-limits.md#antigravity). Exclude API keys, custom
endpoints and separately billed projects. If the host blocks a check, use
its native review for that command without the brief. If access or billing
remains uncertain, follow [Routes](../SKILL.md#routes).

Set `model` per [Model selection](../SKILL.md#model-selection). If the
selected model supports adjustable effort and the slug lacks a tier,
add `--effort` with a supported level.

## Self-contained review

Put the [handoff](../SKILL.md#handoff) and all inputs in `$dir/brief.md`.
Use a separate empty trusted directory as `workdir`. Both paths must be
absolute. Send one JSON message on stdin to keep the brief out of the
process arguments. This example disables credit overages and denies file,
shell, MCP and URL actions for this invocation.

```bash
cd "${workdir:?set the worker directory}" &&
    jq -Rsec 'select(test("\\S")) | {event:"user", message:{content:.}}' \
        "${dir:?set the brief directory}/brief.md" >"$dir/input.jsonl" &&
    AGENT_DELEGATE_WORKER=1 agy --model "${model:?select a worker model}" \
        --input-format stream-json --output-format stream-json \
        --print-timeout 10m --disable-slash-commands --sandbox \
        --settings '{"useG1Credits":false,"permissions":{"deny":[
            "read_file(*)","write_file(*)","command(*)","mcp(*)",
            "read_url(*)","execute_url(*)"]}}' \
        <"$dir/input.jsonl" >"$dir/events.jsonl" 2>"$dir/stderr.log"
```

For repository access, use a verified workspace and preserve existing
[permission restrictions](../../../../../docs/agent-config.md#antigravity-permissions).
Allow only the access required for the assignment. `--mode plan` cannot
enforce read-only access and `--sandbox` covers terminal commands. If the
available controls cannot enforce the scope, send a self-contained brief
or choose another route.

## Report and resume

Require exit zero and a successful final result. Check stderr and compare
`init.model`, when reported, with the requested model before accepting
the work. Tool denials can still produce exit zero and `SUCCESS`.

```bash
jq -ne 'last(inputs) | select(.event == "result") | .result |
    select(.status == "SUCCESS" and (.denied_actions // [] | length) == 0 and
        (.response | strings | test("\\S"))) |
    {conversation_id, response}' "$dir/events.jsonl"
```

For an in-scope follow-up, add `--conversation "${conversation_id:?missing ID}"`
using the returned ID. Keep the same workspace, model, effort, worker
prefix and all restrictions. Session settings expire on exit. Send only
the delta in a fresh `dir`. Avoid `--continue`.

See the [local runtime checks](../../../../../docs/antigravity-cli-verification.md)
for `agy 1.6.0`. Checked `agy --help` on 1.6.1 and the
[headless protocol](https://antigravity.google/docs/cli/headless/),
[settings](https://antigravity.google/docs/cli/reference/) and
[permissions](https://antigravity.google/docs/permissions/) on 2026-12-19.
