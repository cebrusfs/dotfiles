# Codex CLI Worker

## Launch

Use the login evidence from a [limits check](plan-limits.md#codex) when
available. For login alone, `codex login status` can confirm ChatGPT sign-in.
Set `model` and `effort` from [Model selection](../SKILL.md#model-selection).
If needed, filter `codex debug models` to the selected slug and efforts.
Set `repo` to the trusted, verified workspace. Confirm the synced
[`my-default` profile](../../../../../docs/agent-config.md#codex-permission-posture)
is available before relying on its read denies. Put the
[worker brief](../SKILL.md#handoff) in `$dir/brief.md`. Use absolute paths.

For a fresh native subagent, set `fork_turns` to `"none"` and supply both
`model` and `reasoning_effort`. A full fork inherits the lead's model and
accepts neither override. Fork only when shared history is necessary, in
scope and compatible with the worker's model, tools and budget.

A finished subagent does not restart a lead whose turn has ended. While
results are outstanding, keep the turn open with bounded `wait_agent` calls.
Each returns on the first message from any agent, so questions arrive early
([0.180.0 source](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/agent/control/completion.rs#L122),
read 2026-12-26).

### Read-only review

```bash
cd "${repo:?set the repository path}" &&
    AGENT_DELEGATE_WORKER=1 codex --strict-config \
        -c 'approval_policy="never"' \
        -c "model_reasoning_effort=\"${effort:?select a worker effort}\"" \
        -c 'web_search="disabled"' \
        -c 'default_permissions="my-default"' \
        -c 'permissions.my-default.extends=":read-only"' \
        -c 'permissions.my-default.filesystem={":workspace_roots"={".git"="read"}}' \
        -c 'permissions.my-default.network.enabled=false' \
        exec --json --model "${model:?select a worker model}" \
        -o "${dir:?set the brief directory}/last-message.md" - \
        <"$dir/brief.md" >"$dir/events.jsonl" 2>"$dir/stderr.log"
```

The overrides [merge](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/config/src/merge.rs#L144-L155)
into the daily profile for this invocation. The read-only parent removes
inherited workspace, cache and temp writes. Reset the explicit Git grant
too. Selecting `:read-only` directly loses the daily read denies. Other
readable paths remain visible. Hooks, MCP and hosted tools have separate
[controls](https://learn.chatgpt.com/docs/permissions#scope-and-enforcement).

- For authorized hosted research replace `disabled` with `live` and verify
  availability. Keep shell networking off for local reviews.
- `-` reads the brief from stdin. Say in the brief that the final message is
  the deliverable. For automated batch checks, add
  [`--output-schema <path>`](https://learn.chatgpt.com/docs/non-interactive-mode)
  to `exec` and validate the final JSON against the input IDs.
- In a verified jj workspace without a colocated `.git`, add
  `--skip-git-repo-check` after `exec` or `exec resume`.

### Bounded edits

For an existing regular file in a verified worker workspace, replace only
the filesystem argument above. Substitute the exact canonical absolute path
as a quoted TOML key. Avoid symlinks, globs and relative path ambiguity.

```bash
-c 'permissions.my-default.filesystem={":workspace_roots"={".git"="read"},"<absolute-file>"="write"}'
```

Keep the same overrides on resume. A tool that writes a temporary sibling
may need an isolated writable directory. Confirm the scope first. Check
the base, actual file contents and full diff before accepting results.

### Claude as lead

- For a network-only denial in Claude Auto mode, request the specific host
  via Bash's [`allowed_domains`](https://code.claude.com/docs/en/sandbox-reference#new-hosts-and-unsandboxed-commands-by-permission-mode).
- When this environment already blocked Codex login, state or startup,
  request native review for the exact launcher up front. Keep the inner
  restrictions. Use absolute paths and one launch per command. Inspect
  events and output before retrying. Never pre-approve all Codex commands.

## Report and resume

Use the [event stream](https://learn.chatgpt.com/docs/non-interactive-mode#make-output-machine-readable)
to check a long run without loading tool output into the lead's context:

```bash
jq -r 'select(.type == "thread.started") | .thread_id' "$dir/events.jsonl"
tail -n 5 "$dir/events.jsonl" | jq -r '.type'
```

Check the actual process exit status. Look for `turn.completed` and read
`last-message.md`. On `turn.failed`, interruption or missing output, inspect
the events and stderr. If a Stop hook replaced the report, recover the
`item.completed` entries with `item.type == "agent_message"`.

For cost comparisons, group runs by `thread_id`. In
[0.177.4](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/exec/src/event_processor_with_jsonl_output.rs#L115-L125)
`turn.completed.usage` reports thread totals, including prior turns on
resume. Use the latest intact total or subtract the previous one for a
follow-up. Missing or regressing counters cannot establish a delta.
Token counts do not measure remaining subscription capacity.

```bash
jq -c 'select(.type == "turn.completed") | .usage' "$dir/events.jsonl"
```

For an in-scope follow-up, take `thread_id` from the original
`thread.started` event. Replace `exec` above with `exec resume` and the final
`-` with `"${thread_id:?missing worker ID}" -`. Avoid `--last`. Keep `repo`,
the explicit settings, model and `AGENT_DELEGATE_WORKER=1` prefix. It skips
the optional commit reminder for this invocation only. Use a new `dir` for
the follow-up brief and outputs. A stopped run also keeps its context
(0.180.0, 2026-12-26).

Verified 2026-12-14 on macOS with Claude Code 2.1.346 and Codex CLI 0.177.4:
launch and resume on an isolated jj workspace. Writes to a control file and
access to a synthetic sensitive path were denied. `rg` and read-only jj
inspection work.
