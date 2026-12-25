# Antigravity CLI worker

Start one `agy` process per assigned turn. Wait for it to exit, then
resume by exact ID in a fresh process only when needed. Never start a
resident service for delegation. Use [on-demand ACP](#on-demand-acp) in
Codex's daily profile and [print mode](#print-mode) where it can run
and save the conversation.

## Before launch

Check `agy login --status` and confirm the selected model uses included
[Antigravity quota](plan-limits.md#antigravity). Exclude API keys, custom
endpoints and separately billed projects. If the host blocks a check, use
its native review for that command without the brief. If access or billing
remains uncertain, follow [Routes](../SKILL.md#routes).

Set `model` per [Model selection](../SKILL.md#model-selection). Choose a
concrete slug from `agy models`, including the effort tier when listed, and
pass `--model` on launch and every resume. If the selected model supports
adjustable effort and the slug lacks a tier, add `--effort` with a supported
level.

## Self-contained review

Put the [handoff](../SKILL.md#handoff) and all inputs in `$dir/brief.md`.
Use a separate empty trusted directory as `workdir`. Both paths must be
absolute. Keep the brief off the command line. Skip the worker's
[background update check](https://antigravity.google/docs/cli/troubleshooting/)
with `AGY_CLI_DISABLE_AUTO_UPDATE=true`.

For repository access, use a verified workspace and preserve existing
[permission restrictions](../../../../../docs/agent-config.md#antigravity-permissions).
Allow only the access required for the assignment. To edit files and run
tests, follow [Workspace writes](#workspace-writes). `--mode plan` cannot
enforce read-only access and `--sandbox` covers terminal commands. If the
available controls cannot enforce the scope, send a self-contained brief
or choose another route.

## Print mode

Send one JSON message on stdin. This example disables credit overages
and denies file, shell, MCP and URL actions for this invocation.

```bash
cd "${workdir:?set the worker directory}" &&
    jq -Rsec 'select(test("\\S")) | {event:"user", message:{content:.}}' \
        "${dir:?set the brief directory}/brief.md" >"$dir/input.jsonl" &&
    AGENT_DELEGATE_WORKER=1 AGY_CLI_DISABLE_AUTO_UPDATE=true \
        agy --no-server --model "${model:?select a worker model}" \
        --log-file "$dir/agy.log" \
        --input-format stream-json --output-format stream-json \
        --print-timeout 10m --disable-slash-commands --sandbox \
        --settings '{"useG1Credits":false,"permissions":{"deny":[
            "read_file(*)","write_file(*)","command(*)","mcp(*)",
            "read_url(*)","execute_url(*)"]}}' \
        <"$dir/input.jsonl" >"$dir/events.jsonl" 2>"$dir/stderr.log"
```

### Report and resume

Require exit zero, the requested model and a successful final result for
the same conversation. Check stderr. Tool denials and a turn cut off by
`--print-timeout` can still produce exit zero and `SUCCESS`. Set that limit
above the longest turn you expect.

```bash
jq -ne --arg model "${model:?select a worker model}" '
    first(inputs) as $start |
    select($start.event == "init" and $start.init.model == $model) |
    last(inputs) | select(.event == "result") | .result |
    select((.conversation_id | strings | length > 0) and
        .conversation_id == $start.conversation_id and
        .status == "SUCCESS" and .finished_reason == null and
        (.denied_actions // [] | length) == 0 and
        (.response | strings | test("\\S"))) |
    {conversation_id, response}' "$dir/events.jsonl"
```

A stopped job fails this check but still names its conversation:

```bash
jq -nr 'first(inputs | select(.event == "init")).conversation_id' "$dir/events.jsonl"
```

For an in-scope follow-up, add `--conversation "${conversation_id:?missing ID}"`
using the returned ID. Verify the new result still identifies that session.
Keep the same workspace, model, effort, environment and restrictions.
Session settings expire on exit. Send only the delta in a fresh `dir`.
Avoid `--continue`. A run inside Claude Code's Bash sandbox cannot save its
conversation, so treat it as single use.

## Workspace writes

Set `repo` to the physical path of a
[verified workspace](../../jj/references/workspaces.md). Build the session
policy from the saved denies so credential rules stay in force, and stop
if there are none.

```bash
policy=$(jq -ce --arg repo "${repo:?set the verified workspace}" '
    (.permissions.deny // []) as $deny | select($deny | length > 0) |
    {useG1Credits: false, enableTerminalSandbox: true,
     toolPermission: "proceed-in-sandbox",
     permissions: {
         allow: ["write_file(\($repo))"],
         deny: ($deny + ["command(git)", "command(jj)", "command(gh)",
             "mcp(*)", "read_url(*)", "execute_url(*)"] | unique)}}' \
    ~/.gemini/antigravity-cli/settings.json) || exit 1
```

Run the [print mode](#print-mode) command with `workdir=$repo`, add
`--mode accept-edits` and replace its settings with `--settings "$policy"`.
Keep `--sandbox`. Repeat all of these on resume.

- Never use `--mode auto`, which let the file tool write outside the
  workspace, or allow `command(*)`, which let a worker leave the sandbox.
- Name the test command in the brief. Assume the worker has no network.
  The lead handles version control and any setup that needs network access.
- One denied action ends the turn with exit zero and an empty report. The
  [report check](#report-and-resume) rejects it. Inspect partial edits, then
  resume with instructions that avoid the denied action.
- Claude Code's Bash sandbox prevents `agy` from starting its command
  sandbox. Use the host's native review for this launch. Codex as the host
  is untested.

See the [boundary checks](../../../../../docs/antigravity-cli-verification.md#workspace-write-boundary)
from 2026-12-23. Once the worker exits, follow the workspace guide to
inspect, integrate and clean up.

## On-demand ACP

Under the [Codex daily profile](../../../../../docs/agent-config.md#codex-permission-posture),
print mode can stop after `init` on a request to `play.googleapis.com`.
Use [Antigravity ACP](https://antigravity.google/docs/ide/extensions/acp/)
over private stdin and stdout pipes. The per-process telemetry flag
leaves account settings alone.

For a self-contained task, use a private absolute `state` directory under
`$TMPDIR` to keep the conversation between turns. A separate Gemini root
can omit local settings and hooks. Use it only where the task permits
isolated state. Keep repository work under its normal controls.

```sh
cd "${workdir:?set the worker directory}" &&
    AGENT_DELEGATE_WORKER=1 AGY_CLI_DISABLE_AUTO_UPDATE=true \
        agy --model "${model:?select a worker model}" \
        --settings '{"useG1Credits":false,"permissions":{"deny":[
            "read_file(*)","write_file(*)","command(*)","mcp(*)",
            "read_url(*)","execute_url(*)"]}}' \
        acp --disable-telemetry --sandbox \
        --gemini-dir "${state:?set the private session directory}" \
        --app-data-dir antigravity-cli --log-file "${dir:?set the turn directory}/agy.log"
```

Use newline-delimited JSON-RPC 2.0 with a bounded timeout. Wait for each
matching response and handle notifications between replies.

1. `initialize` with `protocolVersion: 1` and `clientCapabilities: {}`.
   [Create a session](https://agentclientprotocol.com/protocol/v1/session-setup)
   with `session/new`, absolute `cwd` and `mcpServers: []`. Save `sessionId`.
   On follow-up, reuse the state and workspace. Check that `initialize`
   advertises `agentCapabilities.sessionCapabilities.resume`, then call
   `session/resume` with the same parameters plus that ID.
2. Before **each** prompt, use the returned
   [config options](https://agentclientprotocol.com/protocol/v1/session-config-options).
   Call `session/set_config_option` with `sessionId`, `configId` and `value`
   for `model`, then `thought_level` when offered. Verify both
   `currentValue` fields against the requested slug. Stop on a mismatch.
   With `agy 1.6.1`, both new and resumed sessions initially reported Neon
   High despite `--model gemini-4-carbon-medium`. Setting `gemini-4-carbon`
   then `medium` selected Carbon Medium on both turns.
3. Send `session/prompt` with `sessionId` and one text block in `prompt`.
   Send only the delta on resume. For this review, cancel permission
   requests and reject tool use. Do not assume ACP honors print settings.
   Collect `agent_message_chunk` text for this session, check for model
   changes and require a nonempty reply and `stopReason: end_turn`.
   To correct a running turn, send another `session/prompt` without waiting.
   The first request then ends early with `end_turn`. Keep only text that
   follows that reply and wait for the second one (`agy 1.6.4`, 2026-12-26).
4. Close stdin on every path and wait for exit. Require exit zero.
   In the 2026-12-19 test, a fresh process recalled a random marker
   omitted from the follow-up and `agy server status` remained `inactive`.

See the [print mode checks](../../../../../docs/antigravity-cli-verification.md)
for `agy 1.6.0`. Checked `agy --help` on 1.6.1 and the
[headless protocol](https://antigravity.google/docs/cli/headless/),
[settings](https://antigravity.google/docs/cli/reference/) and
[permissions](https://antigravity.google/docs/permissions/) on 2026-12-19.
