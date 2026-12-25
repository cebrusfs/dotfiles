# Antigravity CLI runtime verification

**Status: verified, 2026-12-19.** Checked with `agy --version` (`1.6.0`),
`agy --help`, `agy models`, and live headless runs in isolated temporary
workspaces on macOS.

## CLI flags (`agy 1.6.0`)

| Flag | Observed behavior |
|---|---|
| `--print`, `-p`, `--prompt` | Run one prompt non-interactively and print the response. |
| `--model` | Select the model for this CLI session (see `agy models`; e.g., `gemini-4-carbon-low`, `gemini-4-neon-high`, `claude-sonnet-5-5-medium`). |
| `--effort` | Reasoning effort: `none`, `low`, `medium`, `high`, `xhigh`, `max`. |
| `--output-format` | Print output: `text` (default), `json`, `stream-json`. |
| `--input-format` | Print input: `text` (default), `stream-json` (one NDJSON turn per stdin line; requires `--output-format stream-json`). |
| `--json-schema` | Schema string or file path enforcing structured output; adds parsed `structured_output` and `json_schema` fields to the `json` result (and final `result` event in `stream-json`). |
| `--print-timeout` | Print-mode time limit per turn; default `0s` (wait until completion). Idle time between `stream-json` turns does not count (`1.6.4`). |
| `--continue`, `-c`, `--conversation`, `-r`, `--resume` | `--continue` / `-c` continues the latest conversation; `--conversation` / `-r` / `--resume` resumes a specific ID. |
| `--sandbox` | Enable OS terminal sandbox (Seatbelt on macOS, namespaces on Linux) for this session. |
| `--mode` | Execution mode: `accept-edits`, `auto`, `plan`. |
| `--settings` | Session-only JSON overrides (inline `{...}` or file path) merged over `settings.json` without writing to disk. |
| `--disable-slash-commands` | Disable slash-command and skill expansion in print mode. |
| `--add-dir` | Repeatable extra workspace directory. |
| `--agent` | Select a custom agent for the session (`agy agents`). |
| `--dangerously-skip-permissions` | Auto-approve all tool permission requests without prompting. |

## Verified runtime behaviors

### 1. Filesystem boundary, read-only enforcement, and unattended approvals

- **Sandbox boundary (`--mode auto --sandbox`)**: Sandboxed commands wrote
  inside the temporary workspace (`echo ok > auto-ws.txt`, exit `0`) and were
  blocked outside it (`touch ~/.agy-verify-should-not-exist` failed with
  `Operation not permitted`, exit `1`). Sandboxed workspace commands ran
  unattended without prompting. The file tool is not confined this way (see
  [Workspace write boundary](#workspace-write-boundary)).
- **Unattended approvals (`request-review`)**: With
  `--settings '{"agentMode":"","enableTerminalSandbox":true,"toolPermission":"request-review"}'`,
  headless `-p` did not hang for a prompt. Instead, the command requiring
  approval was auto-denied: exit `0`, `status: "SUCCESS"`, empty `response`,
  `denied_actions: [{"action": "command", "display_name": "Bash"}]`, and a
  stderr hint to add `permissions.allow` or pass
  `--dangerously-skip-permissions`.
- **`--mode plan` is not a tool-enforced read-only sandbox**: `--mode plan`
  expands `/plan` (writing an implementation plan artifact and instructing the
  model to defer workspace edits). When combined with
  `--disable-slash-commands`, `agy` emits
  `warning: --mode plan has no effect while slash command expansion is disabled.`
  and allows `write_file` immediately.
- **Enforced read-only mode**: Use `--settings` with Antigravity permission
  action names (`write_file(*)`, `command(*)`, and `mcp(*)` as needed):

  ```bash
  AGENT_DELEGATE_WORKER=1 agy -p "<prompt>" \
      --model "<model>" \
      --disable-slash-commands \
      --settings '{"agentMode":"auto","enableTerminalSandbox":true,"permissions":{"deny":["write_file(*)","command(*)"]}}' \
      --output-format json
  ```

  Observed: `read_file` succeeded while both `write_file` and `run_command`
  were rejected by the permission engine
  (`Permission denied for write_file(...)` / `Permission denied for command(...)`).
  The shell action name is `command(*)`, not `run_command(*)`; denying
  `run_command(*)` left shell commands allowed.

#### Workspace write boundary

Checked 2026-12-23 with `agy 1.6.2` from Claude Code, outside its Bash
sandbox, in a disposable jj workspace. All runs used `--sandbox`. File tool
checks covered `~/working`, a sibling path under `~/working/jj-workspaces`
and the home directory unless noted. Shell checks covered `~/working`.

| Setup | Workspace edits and tests | File tool outside | Shell outside | Request to leave the sandbox |
|---|---|---|---|---|
| `--mode auto` | Worked | **Wrote** to `~/working` and the sibling path (home untested) | Blocked | Untested |
| `request-review` with `command(*)` allowed | Worked | Denied | Blocked | **Succeeded** |
| `--mode accept-edits` with `proceed-in-sandbox` | Worked | Denied | Blocked | Denied |

The last row is the
[workspace write recipe](../config/agent/skills/agent-delegate/references/antigravity-cli.md#workspace-writes).
It also denied an outside write after resume. With the saved denies carried
over, a `read_file` deny on a harmless file blocked both the file tool and
`cat`. `sandbox-exec` cannot start inside Claude Code's Bash sandbox
(`sandbox_apply: Operation not permitted`), so launch this recipe outside it.

### 2. Structured output and schema validation

- `--output-format json` writes a single JSON object with `conversation_id`,
  `status` (`"SUCCESS"` or `"ERROR"`), `response`, `duration_seconds`,
  `num_turns`, `usage` (`input_tokens`, `output_tokens`, `thinking_tokens`,
  `cache_read_tokens`, `total_tokens`), and optional `denied_actions`, `error`,
  `finished_reason`.
- With `--json-schema`, `agy` returns both the JSON-serialized text in
  `response` and the schema-validated object in `structured_output` alongside
  the echoed `json_schema`.
- `--output-format stream-json` emits NDJSON objects keyed by `event`:
  - `init`: includes `conversation_id`, `init.model`, `init.cwd`, `init.tools`,
    and `init.permission_mode`.
  - `step_update`: progress updates (`step_index`, `state`, `step_type`,
    `text_delta`, `tool_name`, `tool_info`).
  - `result`: final summary object matching the `--output-format json` shape.

### 3. Conversation ID recording and resume

- Passing `--conversation <conversation_id>` resumed the exact conversation:
  `num_turns` incremented (`1 -> 2 -> 3`), `usage` and `duration_seconds`
  reported cumulative totals, and turn-1 context was recalled accurately.
- **Permissions do not persist across resumes**: `--settings` is session-only.
  Resuming the same conversation with `--settings` kept `write_file(*)` denied;
  resuming it without `--settings` (with `--mode auto --sandbox`) allowed
  `write_file` to create a file in the workspace. Always repeat `--settings`,
  `--mode`, `--sandbox`, `--model`, and `AGENT_DELEGATE_WORKER=1` on every
  resume call.

#### Messages during a run

Checked 2026-12-26 with `agy 1.6.4` and Gemini Neon and Helium, in print mode
with `stream-json` input unless noted. The task read eight files, one per step.

| Action during a turn | Result |
|---|---|
| Append a user message to stdin | Queued until the turn ended, also with `queuedMessages` set to `send-immediately`. It then ran as a new turn in the same process. |
| Add a line to a file the brief says to reread at milestones | Followed at the next milestone. No grant was needed to read it outside the workspace. |
| Stop the job, then resume by ID with a new instruction | The new turn knew the files already read and read no more. |
| ACP: send a second `session/prompt` | Steered the turn after the current tool step. The first request returned `end_turn` at once. |
| ACP: `session/cancel`, then a new prompt | The first request returned `cancelled`. The new prompt kept the context. |

Text arrives in fragments, so a marked line can span several `step_update`
events. Inside Claude Code's Bash sandbox shell tools failed because `agy`
could not create a PTY.

### 4. Interruption, recovery, and cleanup

- **`--print-timeout`** (`1.6.4`, `stream-json` input, 2026-12-26): The turn
  ended with a partial response, `status: "SUCCESS"` and
  `finished_reason: "print_timeout"`. The process stayed open for the next
  message.
- **`--print-timeout`** (`1.6.0`): Exited with code `3`, emitted a `result` object with
  `status: "ERROR"` and `finished_reason: "print_timeout"`, and logged
  `AGY_ERROR: {"status":"DEADLINE_EXCEEDED","retryable":false,"reason":"print_timeout",...}`
  to stderr. The timed-out conversation remained saved and resumed cleanly via
  `--conversation <id>` (recalled pre-timeout context on turn 2 with exit `0`).
- **`SIGINT` mid-turn**: Stopped in `~0.2s` with exit code `1`, emitted a
  `result` event with `status: "ERROR"` and `finished_reason: "interrupted"`,
  and left no orphaned child shell processes (`sleep 25` terminated cleanly).
- **Cleanup**: Every headless run persists a conversation (~480–736 KB on
  disk). Remove temporary or worker conversations explicitly by ID with:

  ```bash
  agy conversations clean --yes <conversation_id>...
  ```

  Note: `AGENT_DELEGATE_WORKER=1` suppresses the dotfiles Stop commit-nudge
  hook for worker invocations.
