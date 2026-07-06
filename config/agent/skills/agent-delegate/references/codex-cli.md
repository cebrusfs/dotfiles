# Codex CLI Worker

## Launch

Use the login evidence from a [limits check](plan-limits.md#codex) when
available. For login alone, `codex login status` can confirm ChatGPT sign-in.
Set `model` and `effort` from [Model selection](../SKILL.md#model-selection).
If needed, filter `codex debug models` to the selected slug and efforts.
Set `repo` to the trusted, verified workspace. Put the
[worker brief](../SKILL.md#handoff) in `$dir/brief.md`. Use absolute paths.

```bash
cd "${repo:?set the repository path}" &&
    AGENT_DELEGATE_WORKER=1 codex --strict-config \
        -c 'approval_policy="never"' \
        -c "model_reasoning_effort=\"${effort:?select a worker effort}\"" \
        -c 'default_permissions=":read-only"' \
        exec --json --model "${model:?select a worker model}" \
        -o "${dir:?set the brief directory}/last-message.md" - \
        <"$dir/brief.md" >"$dir/events.jsonl" 2>"$dir/stderr.log"
```

- For authorized live research request `-c 'web_search="live"'` before
  `exec` and verify availability. In 0.177.1 the interactive flags
  `-a` and `--search` do not reliably configure `exec`.
  `--strict-config` fails fast on an unknown config key.
- `-` reads the brief from stdin. Say in the brief that the final message is
  the deliverable. For automated batch checks, add
  [`--output-schema <path>`](https://learn.chatgpt.com/docs/non-interactive-mode)
  to `exec` and validate the final JSON against the input IDs.
- `:read-only` restricts sandboxed commands. Separately approved commands,
  hooks and tools can have different access. For a bounded write set select
  `default_permissions="workspace-tool-caches"`, the profile described in
  [agent-config.md](../../../../../docs/agent-config.md#codex-permission-posture),
  and name the write set in the brief.
- For a network-only denial in Claude Auto mode, request the specific host
  via Bash's [`allowed_domains`](https://code.claude.com/docs/en/sandbox-reference#new-hosts-and-unsandboxed-commands-by-permission-mode).
  If the outer sandbox blocks Codex authentication, state or startup, use
  native review for that invocation only. Keep the worker's restrictions.
  Inspect existing events and output before retrying to avoid duplicate work.
- In a verified jj workspace without a colocated `.git`, add
  `--skip-git-repo-check` after `exec` or `exec resume`.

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
the follow-up brief and outputs.

Verified 2026-12-13 with Claude Code 2.1.346 leading codex-cli 0.177.4.
A text-only follow-up retained the thread ID and recalled a value present
only in the initial brief. The 0.177.1 fixture checked sandbox and approval
settings (2026-12-12). Worker access to repository tools remains unverified.
