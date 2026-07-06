#!/usr/bin/env python3
"""Run a shared Claude/Codex-format hook from an Antigravity (Jetski) plugin.

Antigravity hooks differ from Claude Code and Codex hooks where it matters here:
the payload is camelCase with the shell command under
`toolCall.args.CommandLine`; the command runs in the directory that holds the
plugin's hooks.json instead of the workspace; and the verdict is a JSON object
on stdout, where empty output means no opinion and user/workspace hooks fail
open on non-zero exit (so blocking requires exit 0 with `{"decision": "deny"}`).
This adapter translates the payload (including `cwd`, `continuationActive`,
`fullyIdle`, and subagent `rootConversationId` detection), runs the shared hook
from the workspace, and translates its verdict, so the shared hooks keep a
single format.

Run antigravity-hook.py <pre-tool-use|pre-invocation|stop> <hook> [hook-args...] with a script
path relative to this directory. Adapter errors fail open, matching the Claude
and Codex adapters, which skip the hooks when python3 is missing.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable

HOOKS_DIR = Path(__file__).resolve().parent
# Antigravity's default hook timeout is 30s; leave headroom for the adapter.
HOOK_TIMEOUT_SECONDS = 25


def hook_command(hook: str, hook_args: list[str] | None = None) -> list[str]:
    path = Path(hook)
    if not path.is_absolute():
        path = HOOKS_DIR / path
    extra = list(hook_args or [])
    if path.suffix == ".py":
        return [sys.executable, str(path), *extra]
    return [str(path), *extra]


def is_subagent(data: dict[str, Any]) -> bool:
    conv_id = data.get("conversationId")
    root_id = data.get("rootConversationId")
    return (
        isinstance(conv_id, str)
        and isinstance(root_id, str)
        and bool(conv_id)
        and bool(root_id)
        and conv_id != root_id
    )


def run_hook(
    hook: str,
    payload: dict[str, Any],
    cwd: str,
    *,
    hook_args: list[str] | None = None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **extra_env} if extra_env else None
    return subprocess.run(
        hook_command(hook, hook_args),
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=cwd,
        env=env,
        timeout=HOOK_TIMEOUT_SECONDS,
        check=False,
    )


def resolve_cwd(data: dict[str, Any], *preferred: Any) -> str | None:
    workspaces = data.get("workspacePaths") or []
    for path in (*preferred, data.get("cwd"), *workspaces):
        if isinstance(path, str) and os.path.isdir(path):
            return path
    return None


def parse_object(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def pre_tool_use(
    data: dict[str, Any], hook: str, hook_args: list[str] | None = None
) -> dict[str, Any] | None:
    call = data.get("toolCall") or {}
    if call.get("name") != "run_command":
        return None
    args = call.get("args") or call.get("arguments") or {}
    command = args.get("CommandLine")
    if not isinstance(command, str) or not command.strip():
        return None
    cwd = resolve_cwd(data, args.get("Cwd")) or os.getcwd()
    extra_env = {"AGENT_DELEGATE_WORKER": "1"} if is_subagent(data) else None

    result = run_hook(
        hook,
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "cwd": cwd,
        },
        cwd,
        hook_args=hook_args,
        extra_env=extra_env,
    )
    # Shared PreToolUse hooks block with exit code 2 and explain on stderr.
    if result.returncode == 2:
        reason = result.stderr.strip() or f"Blocked by {Path(hook).name}."
        return {"decision": "deny", "reason": reason}
    if result.returncode == 0 and result.stdout.strip():
        verdict = parse_object(result.stdout)
        decision = verdict.get("decision")
        if decision in ("deny", "ask", "force_ask"):
            reason = verdict.get("reason")
            out: dict[str, Any] = {"decision": decision}
            if isinstance(reason, str) and reason:
                out["reason"] = reason
            return out
    return None


def pre_invocation(
    data: dict[str, Any], hook: str, hook_args: list[str] | None = None
) -> dict[str, Any] | None:
    # Fire only once at the start of a turn, not on every tool-result round.
    if data.get("invocationNum", 0) != 0:
        return None
    if is_subagent(data):
        return None
    cwd = resolve_cwd(data) or os.getcwd()
    result = run_hook(
        hook,
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": str(data.get("conversationId") or ""),
            "cwd": cwd,
        },
        cwd,
        hook_args=hook_args,
    )
    verdict = parse_object(result.stdout)
    specific = verdict.get("hookSpecificOutput")
    context = (
        specific.get("additionalContext")
        if isinstance(specific, dict)
        else verdict.get("additionalContext")
    )
    if isinstance(context, str) and context:
        return {"injectSteps": [{"systemMessage": {"systemMessage": context}}]}
    return None


def stop(
    data: dict[str, Any], hook: str, hook_args: list[str] | None = None
) -> dict[str, Any] | None:
    # Only nudge after a normal idle turn end, never after cancel, error, or limit.
    if data.get("terminationReason") not in (None, "", "NO_TOOL_CALL"):
        return None
    if data.get("fullyIdle") is False:
        return None
    cwd = resolve_cwd(data)
    if cwd is None:
        return None

    stop_hook_active = bool(
        data.get("continuationActive") or data.get("continuation_active")
    )
    extra_env = {"AGENT_DELEGATE_WORKER": "1"} if is_subagent(data) else None

    result = run_hook(
        hook,
        {"hook_event_name": "Stop", "stop_hook_active": stop_hook_active, "cwd": cwd},
        cwd,
        hook_args=hook_args,
        extra_env=extra_env,
    )
    verdict = parse_object(result.stdout)
    reason = verdict.get("reason")
    if verdict.get("decision") == "block" and isinstance(reason, str) and reason:
        return {"decision": "continue", "reason": reason}
    return None


HANDLERS: dict[
    str, Callable[[dict[str, Any], str, list[str] | None], dict[str, Any] | None]
] = {
    "pre-tool-use": pre_tool_use,
    "pre-invocation": pre_invocation,
    "stop": stop,
}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] not in HANDLERS:
        print(
            f"usage: antigravity-hook.py {{{'|'.join(HANDLERS)}}} <hook> [hook-args...]",
            file=sys.stderr,
        )
        return 0
    try:
        data = json.load(sys.stdin)
        verdict = (
            HANDLERS[argv[0]](data, argv[1], argv[2:])
            if isinstance(data, dict)
            else None
        )
    except Exception as error:  # noqa: BLE001 - a broken adapter must not block every tool call.
        print(f"antigravity-hook: {type(error).__name__}: {error}", file=sys.stderr)
        return 0
    if verdict:
        print(json.dumps(verdict, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
