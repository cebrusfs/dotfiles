#!/usr/bin/env python3
"""Enforce jj VCS safety boundaries in agent PreToolUse hooks.

Hard-blocks `--ignore-immutable`, irreversible/outward jj commands
(`jj git push`, `jj op abandon`, `jj util gc`), and `jj workspace add`
destinations under dot-prefixed segments or inside a jj working tree across
Claude Code, Codex, and Antigravity/Jetski — closing gaps that prefix-based
permission rules miss (such as `jj -R <repo> git push` or `bash -c '...'`).

When invoked with `--report-ask` (used by the Antigravity/Jetski hook adapter),
also emits a JSON `force_ask` verdict on stdout for reversible repo-wide
rollbacks (`jj op integrate`, `jj op restore`, `jj op revert`) and remote
configuration (`jj git remote`), letting Antigravity CLI, App, IDE, and Jetski
enforce the shared tiers without a separate settings sync script.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from typing import Any

BLOCKED_FLAGS = {"--ignore-immutable"}
# Options whose next token is a value jj will not parse as a flag.
VALUE_OPTIONS = {"-m", "--message"}
# Global and common jj options that take a separate value argument before or
# around subcommands, so they are skipped when locating `<sub1> <sub2>`.
JJ_VALUE_OPTIONS = {
    "-m",
    "--message",
    "-R",
    "--repository",
    "--at-operation",
    "--at-op",
    "--color",
    "--config",
    "--config-file",
}
WORKSPACE_ADD_VALUE_OPTIONS = {
    "-r",
    "--revision",
    "--name",
    "--sparse-patterns",
}
WORKSPACE_ADD_BLOCK_MSG = (
    "BLOCKED: `jj workspace add` destination must not contain dot-prefixed "
    "segments or sit inside a jj repository working tree. Use the shared "
    "non-hidden parent `~/working/jj-workspaces/<repo>-<name>` instead."
)
DENIED_SUBCOMMANDS: dict[tuple[str, str], str] = {
    (
        "git",
        "push",
    ): "BLOCKED: `jj git push` publishes to a remote. Publishing is the user's job; never push from an agent.",
    (
        "op",
        "abandon",
    ): "BLOCKED: `jj op abandon` permanently discards operation history. Never run it from an agent.",
    (
        "util",
        "gc",
    ): "BLOCKED: `jj util gc` permanently deletes unreachable commits and operations. Never run it from an agent.",
}
ASK_SUBCOMMANDS: dict[tuple[str, str], str] = {
    (
        "op",
        "integrate",
    ): "Deep jj operation rollback (`jj op integrate`) needs explicit user confirmation naming the target operation.",
    (
        "op",
        "restore",
    ): "Deep jj operation rollback (`jj op restore`) needs explicit user confirmation naming the target operation.",
    (
        "op",
        "revert",
    ): "Deep jj operation rollback (`jj op revert`) needs explicit user confirmation naming the target operation.",
    (
        "git",
        "remote",
    ): "Configuring jj Git remotes (`jj git remote`) needs explicit user confirmation.",
}
# Shell control operators, including forms glued to neighboring tokens.
OPERATOR_RE = re.compile(r"(?:&&|\|\||[;|&()\n])")
VAR_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SHELL_NAMES = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
MAX_NESTING = 4


def hook_string(data: dict[str, Any], *paths: tuple[str, ...]) -> str:
    for path in paths:
        value: Any = data
        for key in path:
            if not isinstance(value, dict):
                value = None
                break
            value = value.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def explode_segments(tokens: list[str]) -> list[list[str]]:
    """Split a token stream into simple-command segments, honoring operators
    even when quoting glued them to a word (e.g. `true&&jj`)."""
    segments: list[list[str]] = [[]]
    for token in tokens:
        pieces = OPERATOR_RE.split(token)
        if len(pieces) == 1:
            segments[-1].append(token)
            continue
        for index, piece in enumerate(pieces):
            if index and segments[-1]:
                segments.append([])
            if piece:
                segments[-1].append(piece)
    return [segment for segment in segments if segment]


def skip_wrappers(segment: list[str]) -> int:
    """Return the index of the effective command after assignments and wrappers."""
    index = 0
    while index < len(segment):
        token = segment[index]
        if VAR_ASSIGN_RE.match(token):
            index += 1
            continue
        base = token.rsplit("/", 1)[-1]
        if base in ("command", "exec", "nohup", "builtin"):
            index += 1
            while index < len(segment) and segment[index].startswith("-"):
                flag = segment[index]
                index += 1
                if flag == "--":
                    break
            continue
        if base == "env":
            index += 1
            while index < len(segment):
                arg = segment[index]
                if arg == "--":
                    index += 1
                    break
                if arg in ("-u", "--unset", "-C", "--chdir", "-P", "-S", "--split-string"):
                    index += 2
                    continue
                if arg.startswith("-") or VAR_ASSIGN_RE.match(arg):
                    index += 1
                    continue
                break
            continue
        if base == "sudo":
            index += 1
            while index < len(segment):
                arg = segment[index]
                if arg == "--":
                    index += 1
                    break
                if arg in ("-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U", "--user", "--group"):
                    index += 2
                    continue
                if arg.startswith("-") or VAR_ASSIGN_RE.match(arg):
                    index += 1
                    continue
                break
            continue
        if base == "timeout":
            index += 1
            while index < len(segment):
                arg = segment[index]
                if arg == "--":
                    index += 1
                    break
                if arg in ("-k", "--kill-after", "-s", "--signal"):
                    index += 2
                    continue
                if arg.startswith("-"):
                    index += 1
                    continue
                break
            if index < len(segment):
                index += 1
            continue
        if base == "nice":
            index += 1
            while index < len(segment):
                arg = segment[index]
                if arg == "--":
                    index += 1
                    break
                if arg in ("-n", "--adjustment"):
                    index += 2
                    continue
                if arg.startswith("-"):
                    index += 1
                    continue
                break
            continue
        if base == "xargs":
            index += 1
            while index < len(segment):
                arg = segment[index]
                if arg == "--":
                    index += 1
                    break
                if arg in (
                    "-I",
                    "-J",
                    "-L",
                    "-n",
                    "-P",
                    "-d",
                    "-E",
                    "-s",
                    "--replace",
                    "--max-args",
                    "--max-procs",
                    "--delimiter",
                    "--eof",
                ):
                    index += 2
                    continue
                if arg.startswith("-"):
                    index += 1
                    continue
                break
            continue
        return index
    return len(segment)


def extract_shell_script(segment: list[str], cmd_index: int) -> str:
    """Return the inline command string for `sh -c '...'` / `eval ...`, else ''."""
    base = segment[cmd_index].rsplit("/", 1)[-1]
    args = segment[cmd_index + 1 :]
    if base == "eval":
        if args and args[0] == "--":
            args = args[1:]
        return " ".join(args)
    if base not in SHELL_NAMES:
        return ""
    saw_c = False
    index = 0
    while index < len(args):
        token = args[index]
        if token == "--":
            index += 1
            break
        if token == "-o" or token == "+o":
            index += 2
            continue
        if token.startswith("-") and not token.startswith("--") and "c" in token[1:]:
            saw_c = True
            index += 1
            continue
        if token.startswith("-") or token.startswith("+"):
            index += 1
            continue
        break
    if saw_c and index < len(args):
        return args[index]
    return ""


def _expand_home_and_tilde(path: str) -> str:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    if path == "$HOME":
        return home
    if path.startswith("$HOME/"):
        return home + path[5:]
    if path == "${HOME}":
        return home
    if path.startswith("${HOME}/"):
        return home + path[7:]
    if path == "~" or path.startswith("~/"):
        return os.path.expanduser(path)
    return path


def has_hidden_segment(path: str) -> bool:
    normalized = os.path.normpath(path)
    return any(
        part.startswith(".") and part not in (".", "..")
        for part in normalized.split("/")
        if part
    )


def find_jj_repo_root(path: str) -> str:
    if not path or not os.path.isabs(path):
        return ""
    cur = os.path.realpath(path)
    while True:
        if os.path.exists(os.path.join(cur, ".jj")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return ""
        cur = parent


def _is_inside(candidate: str, root: str) -> bool:
    try:
        return os.path.commonpath([candidate, root]) == root
    except ValueError:
        return False


def check_workspace_add_dest(dest: str, cwd: str = "", repo_arg: str = "") -> str:
    expanded = _expand_home_and_tilde(dest)
    # Skip unexpanded shell variables such as `"$ws"` or `"$workspace_parent/a"`.
    if "$" in expanded:
        return ""

    expanded_cwd = _expand_home_and_tilde(cwd) if cwd else ""
    if expanded_cwd and "$" in expanded_cwd:
        expanded_cwd = ""

    if os.path.isabs(expanded):
        resolved = os.path.normpath(expanded)
    elif expanded_cwd and os.path.isabs(expanded_cwd):
        resolved = os.path.normpath(os.path.join(expanded_cwd, expanded))
    else:
        resolved = os.path.normpath(expanded)

    if has_hidden_segment(resolved):
        return WORKSPACE_ADD_BLOCK_MSG

    if os.path.isabs(resolved):
        real_dest = os.path.realpath(resolved)
        if find_jj_repo_root(real_dest):
            return WORKSPACE_ADD_BLOCK_MSG

        if repo_arg:
            expanded_repo = _expand_home_and_tilde(repo_arg)
            if "$" not in expanded_repo:
                if (
                    not os.path.isabs(expanded_repo)
                    and expanded_cwd
                    and os.path.isabs(expanded_cwd)
                ):
                    expanded_repo = os.path.join(expanded_cwd, expanded_repo)
                repo_root = find_jj_repo_root(expanded_repo)
                if repo_root and _is_inside(real_dest, repo_root):
                    return WORKSPACE_ADD_BLOCK_MSG

    return ""


def scan_jj_args(args: list[str], cwd: str = "") -> tuple[str, str]:
    """Return `(decision, reason)` for the tokens following a `jj` command."""
    # Always block `--ignore-immutable`, even alongside `--help`.
    index = 0
    while index < len(args):
        token = args[index]
        if token == "--":
            break
        if token in VALUE_OPTIONS:
            index += 2
            continue
        flag = token.split("=", 1)[0]
        if flag in BLOCKED_FLAGS:
            return (
                "deny",
                f"BLOCKED: `{flag}` bypasses jj's immutability protection and "
                "can rewrite pushed history. Never use it. If the rewrite is "
                "genuinely needed, ask the user to run it themselves.",
            )
        index += 1

    positionals: list[str] = []
    help_requested = False
    after_double_dash = False
    repo_arg = ""
    index = 0
    while index < len(args):
        token = args[index]
        if after_double_dash:
            positionals.append(token)
            index += 1
            continue
        if token == "--":
            after_double_dash = True
            index += 1
            continue
        if token in ("-h", "--help"):
            help_requested = True
            index += 1
            continue
        if token in ("-R", "--repository"):
            if index + 1 < len(args):
                repo_arg = args[index + 1]
            index += 2
            continue
        if token.startswith("--repository="):
            repo_arg = token.split("=", 1)[1]
            index += 1
            continue
        if token in JJ_VALUE_OPTIONS:
            index += 2
            continue
        if (
            len(positionals) >= 2
            and positionals[0] == "workspace"
            and positionals[1] == "add"
            and token in WORKSPACE_ADD_VALUE_OPTIONS
        ):
            index += 2
            continue
        if token.startswith("-"):
            index += 1
            continue
        positionals.append(token)
        index += 1

    if help_requested or len(positionals) < 2:
        return ("", "")

    sub1 = "op" if positionals[0] == "operation" else positionals[0]
    pair = (sub1, positionals[1])
    if pair in DENIED_SUBCOMMANDS:
        return ("deny", DENIED_SUBCOMMANDS[pair])
    if pair in ASK_SUBCOMMANDS:
        return ("ask", ASK_SUBCOMMANDS[pair])
    if pair == ("workspace", "add") and len(positionals) >= 3:
        reason = check_workspace_add_dest(positionals[2], cwd=cwd, repo_arg=repo_arg)
        if reason:
            return ("deny", reason)
    return ("", "")


def evaluate_command(command: str, depth: int = 0, cwd: str = "") -> tuple[str, str]:
    if depth > MAX_NESTING:
        return ("", "")
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError:
        # Unparseable quoting: fall back to whitespace tokens and keep scanning
        # rather than silently allowing.
        tokens = command.split()

    pending_ask: tuple[str, str] = ("", "")
    for segment in explode_segments(tokens):
        cmd_index = skip_wrappers(segment)
        if cmd_index >= len(segment):
            continue
        base = segment[cmd_index].rsplit("/", 1)[-1]
        if base == "jj":
            decision, reason = scan_jj_args(segment[cmd_index + 1 :], cwd=cwd)
        else:
            nested = extract_shell_script(segment, cmd_index)
            decision, reason = (
                evaluate_command(nested, depth + 1, cwd=cwd) if nested else ("", "")
            )
        if decision == "deny":
            return (decision, reason)
        if decision == "ask" and not pending_ask[0]:
            pending_ask = (decision, reason)

    return pending_ask


def validate_command(command: str, cwd: str = "") -> int:
    decision, reason = evaluate_command(command, cwd=cwd)
    if decision == "deny":
        print(reason, file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    report_ask = "--report-ask" in args

    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0

    tool = hook_string(
        data,
        ("tool_name",),
        ("tool",),
        ("toolName",),
        ("tool_call", "tool_name"),
        ("toolCall", "name"),
        ("name",),
    )
    if tool not in ("Bash", "run_command"):
        return 0

    command = hook_string(
        data,
        ("tool_input", "command"),
        ("input", "command"),
        ("arguments", "command"),
        ("tool_call", "input", "command"),
        ("toolCall", "args", "CommandLine"),
        ("toolCall", "arguments", "CommandLine"),
        ("arguments", "CommandLine"),
    )
    if not command:
        return 0

    cwd = hook_string(data, ("cwd",), ("toolCall", "args", "Cwd"))
    decision, reason = evaluate_command(command, cwd=cwd)
    if decision == "deny":
        print(reason, file=sys.stderr)
        return 2
    if decision == "ask" and report_ask:
        print(json.dumps({"decision": "force_ask", "reason": reason}, ensure_ascii=False))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
