# Codex CLI Worker

Local fixture checked with codex-cli 0.177.1 on 2026-12-12 for approval and
sandbox on launch and resume. Verify live tools separately.

## Launch

Check `codex login status` for ChatGPT sign-in. Set `model` and `effort`
from [Model selection](../SKILL.md#model-selection). When checking the
catalog, filter `codex debug models` to the selected slug and efforts.
Set `repo` to the trusted checkout and `dir` to a private directory under
`$TMPDIR` with the [worker brief](../SKILL.md#handoff) in `brief.md`.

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
  `exec` and verify availability. On this version the interactive flags
  `-a` and `--search` do not reliably configure `exec`.
  `--strict-config` fails fast on an unknown config key.
- `-` reads the brief from stdin. Say in the brief that the final message is
  the deliverable.
- `:read-only` restricts sandboxed commands. Separately approved commands,
  hooks and tools can have different access. For a bounded write set select
  `default_permissions="workspace-tool-caches"`, the profile described in
  [agent-config.md](../../../../../docs/agent-config.md#codex-permission-posture),
  and name the write set in the brief.
- If Claude's Bash sandbox blocks Codex login access, use the host's native
  approval flow for that invocation. Keep the worker's own profile in place.
- Run in the background and communicate any real deadline. Check for partial
  writes before retrying a failed write task.

## Report and resume

- For follow-ups take `thread_id` from `thread.started`. In the launch command
  replace `exec` with `exec resume` and the final `-` with `"$thread_id" -`.
  Keep the directory, explicit settings, model and `AGENT_DELEGATE_WORKER=1`
  prefix. It skips the optional commit reminder for this invocation only.
  Use fresh output paths to retain the earlier report and events.
- Check the exit status and read `last-message.md`. If a Stop hook triggers
  a short follow-up that replaces the report, recover the `agent_message`
  items from `events.jsonl`.
- The `turn.completed` event reports token usage.
- In a jj workspace without a colocated `.git`, add `--skip-git-repo-check`.
