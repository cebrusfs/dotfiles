#!/usr/bin/env python3
"""Unit tests for the jj safety-flag guard hook."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_spec = importlib.util.spec_from_file_location(
    "jj_guard",
    Path(__file__).with_name("jj-guard.py"),
)
assert _spec and _spec.loader
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def check(command: str, cwd: str = "") -> int:
    with contextlib.redirect_stderr(io.StringIO()):
        return hook.validate_command(command, cwd=cwd)


def invoke_main(
    command: str, argv: list[str] | None = None, cwd: str = ""
) -> tuple[int, str, str]:
    body: dict[str, object] = {"tool_name": "Bash", "tool_input": {"command": command}}
    if cwd:
        body["cwd"] = cwd
    payload = json.dumps(body)
    out = io.StringIO()
    err = io.StringIO()
    with (
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
        mock.patch("sys.stdin", io.StringIO(payload)),
    ):
        code = hook.main(argv or [])
    return code, out.getvalue(), err.getvalue()


class BlocksIgnoreImmutable(unittest.TestCase):
    def test_flag_positions(self) -> None:
        for command in (
            "jj rebase -r abc -d main --ignore-immutable",
            "jj --ignore-immutable describe -m 'x: y' abc",
            "jj squash --ignore-immutable=true",
            "jj st && jj rebase --ignore-immutable -d main",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)

    def test_wrapper_prefixes(self) -> None:
        for command in (
            "env FOO=1 jj rebase --ignore-immutable -d main",
            "FOO=1 jj rebase --ignore-immutable -d main",
            "command jj rebase --ignore-immutable -d main",
            "timeout 5 jj rebase --ignore-immutable -d main",
            "xargs jj rebase --ignore-immutable",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)

    def test_glued_operators_and_subshells(self) -> None:
        for command in (
            "true&&jj rebase --ignore-immutable -d main",
            "echo ok;jj rebase --ignore-immutable -d main",
            "(jj rebase --ignore-immutable -d main)",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)

    def test_nested_shell(self) -> None:
        for command in (
            "bash -c 'jj rebase --ignore-immutable -d main'",
            "sh -lc 'git push --force origin main'",
            "eval 'jj util gc --expire now'",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)

    def test_multiline_and_compound_nested_commands(self) -> None:
        for command in (
            "cd repo\ngit push --force origin main",
            "git push \\\n  --force origin main",
            "bash -c 'cd repo && git push --force origin main'",
            "if true; then git push --force origin main; fi",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)

    def test_help_is_not_an_exemption(self) -> None:
        for command in (
            "jj rebase --ignore-immutable --help",
            "jj describe -m '-h' --ignore-immutable",
            "jj describe -m x --ignore-immutable -h",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)


class BlocksForbiddenSubcommands(unittest.TestCase):
    def test_blocks_abandon_and_gc_including_global_flags(self) -> None:
        for command in (
            "jj op abandon old-op",
            "jj operation abandon ..old-op",
            "jj --repository /tmp/repo op abandon old-op",
            "jj util gc",
            "jj util gc --expire now",
            "env FOO=1 jj util gc",
            "jj git remote list && jj op abandon old-op",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)

    def test_blocks_destructive_git_push(self) -> None:
        for command in (
            "git push --force",
            "git push --force=true origin main",
            "git push -f origin main",
            "git push -uf origin main",
            "git push -fu origin main",
            "git push -ufo origin main",
            "git push --delete origin old-branch",
            "git push -d origin old-branch",
            "git push -dv origin old-branch",
            "git push --mirror origin",
            "git push --prune origin",
            "git push origin +main",
            "git push origin +HEAD:main",
            "git push origin +:",
            "git push origin :old-branch",
            "git push origin :refs/heads/old",
            "git push --repo=origin +main",
            "git push --repo=origin :old",
            "git push -- +main",
            "git push -- :old",
            "git -C /tmp/repo push --force",
            "git -c user.name=test push origin :old",
            "/usr/bin/git push --force",
            "git push --dry-run --force origin main",
            "git push --force --help",
            "git push origin feat && git push --force origin main",
            "bash -c 'git push -f origin main'",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 2)


class PromptsReversibleGlobalAndRemoteSubcommands(unittest.TestCase):
    def test_ask_subcommands_only_emit_json_with_report_ask(self) -> None:
        for command in (
            "jj git push",
            "jj git push --all",
            "jj -R /tmp/repo git push --bookmark main",
            "jj --config=ui.color=never --no-pager git push",
            "/opt/homebrew/bin/jj git push",
            "sh -lc 'jj git push --all'",
            "jj git push -b --dry-run",
            "git push",
            "git push origin main",
            "git push --force-with-lease origin feat",
            "git push --force-with-lease=feat:abc origin feat",
            "git push --force-if-includes origin feat",
            "git push --no-force origin feat",
            "git push -u origin feat",
            "git push -o force origin feat",
            "git push -oforce origin feat",
            "git push --push-option delete origin feat",
            "git push origin main:feat",
            "git push origin :",
            "git -C /tmp/repo push origin feat",
            "git push git@github.com:user/repo.git feat",
            "jj op integrate old-op",
            "jj operation restore abc123",
            "jj -R /tmp/repo op revert abc123",
            "jj --at-op @- op restore abc123",
            "jj git remote add origin git@github.com:user/repo.git",
            "jj git remote set-url origin git@github.com:user/repo.git",
            "bash -c 'jj git remote list'",
        ):
            with self.subTest(command=command):
                code, out, err = invoke_main(command)
                self.assertEqual((code, out, err), (0, "", ""))

                code, out, err = invoke_main(command, ["--report-ask"])
                self.assertEqual(code, 0)
                self.assertEqual(err, "")
                verdict = json.loads(out)
                self.assertEqual(verdict["decision"], "force_ask")
                self.assertTrue(verdict["reason"])

    def test_deny_beats_ask_in_compound_commands(self) -> None:
        code, out, err = invoke_main(
            "jj git push && jj op abandon old", ["--report-ask"]
        )
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("jj op abandon", err)

        code, out, err = invoke_main(
            "git push origin feat && git push --force origin main", ["--report-ask"]
        )
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("BLOCKED:", err)


class GuidesWorkspaceAddDestinations(unittest.TestCase):
    def test_blocks_hidden_ancestor_segments(self) -> None:
        for command in (
            "jj workspace add --name a /tmp/working/.repo-ws/a",
            "jj workspace add -r main --name a -- $HOME/.claude/worktrees/a",
            "jj workspace add --name a ~/.worktrees/a",
            "jj workspace add --name a ../.worktrees/a",
            "bash -c 'jj workspace add --name a /tmp/repo/.ws/a'",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command, cwd="/tmp/working/repo"), 2)

    def test_blocks_destination_inside_jj_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            (repo / ".jj").mkdir(parents=True)
            sibling = Path(tmp) / "jj-workspaces" / "repo-ci"
            for command, cwd in (
                (f"jj workspace add --name a {repo / 'ws' / 'a'}", ""),
                (f"jj -R {repo} workspace add --name a ws/a", str(repo)),
                (f"jj --repository={repo} workspace add -r main --name a -- ws-a", str(repo)),
            ):
                with self.subTest(command=command):
                    self.assertEqual(check(command, cwd=cwd), 2)

            self.assertEqual(
                check(f"jj -R {repo} workspace add -r main --name ci -- {sibling}", cwd=str(repo)),
                0,
            )

    def test_allows_shared_parent_vars_help_and_messages(self) -> None:
        for command in (
            "jj workspace add -r main --name ci -- ~/working/jj-workspaces/repo-ci",
            "jj workspace add -r main --name ci -- ../repo-ci",
            'jj workspace add -r main --name "$name" -- "$ws"',
            "jj workspace add --help",
            "jj describe -m 'docs: jj workspace add /tmp/.ws/a is blocked'",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command, cwd="/tmp/working/repo"), 0)
                self.assertEqual(
                    invoke_main(command, ["--report-ask"], cwd="/tmp/working/repo"),
                    (0, "", ""),
                )


class AllowsSafeCommands(unittest.TestCase):
    def test_plain_jj_commands(self) -> None:
        for command in (
            "jj st",
            "jj rebase -r abc -d main",
            "jj describe -m 'core: title'",
            "jj rebase --help",
            "jj git fetch",
            "jj git push --dry-run",
            "jj git push --help",
            "jj op log -n 5",
            "jj op restore --help",
            "jj help git push",
            "git push --dry-run origin main",
            "git push -n origin main",
            "git push -nv origin main",
            "git push --help",
            "git push -h",
            "git help push",
            "git pull",
            "git fetch",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 0)
                self.assertEqual(invoke_main(command, ["--report-ask"]), (0, "", ""))

    def test_flag_as_message_value(self) -> None:
        for command in (
            "jj describe -m '--ignore-immutable'",
            "jj describe --message --ignore-immutable",
            "jj describe -m 'docs: note that --ignore-immutable is banned'",
            "jj commit -m 'agent: block jj git push and jj op abandon in hook'",
            "jj commit -m 'agent: prompt for jj op restore and jj git remote'",
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 0)
                self.assertEqual(invoke_main(command, ["--report-ask"]), (0, "", ""))

    def test_flag_after_end_of_options(self) -> None:
        self.assertEqual(check("jj file show -- --ignore-immutable"), 0)

    def test_flag_or_subcommand_in_non_jj_command(self) -> None:
        for command in (
            "rg -- --ignore-immutable config",
            "grep -r ignore-immutable docs/",
            "echo 'jj git push'",
            "echo 'git push --force'",
            "rg 'jj op restore' config/agent",
            "git commit -m 'antigravity: enforce jj git push in hook'",
            "git commit -m 'git push --force'",
            'echo "hello\ngit push --force"',
        ):
            with self.subTest(command=command):
                self.assertEqual(check(command), 0)
                self.assertEqual(invoke_main(command, ["--report-ask"]), (0, "", ""))

    def test_unparseable_command_without_flag(self) -> None:
        self.assertEqual(check("jj describe -m 'unclosed"), 0)

    def test_unparseable_command_with_flag_still_blocks(self) -> None:
        self.assertEqual(check("jj rebase --ignore-immutable -m 'unclosed"), 2)
        self.assertEqual(check("git push --force 'unclosed"), 2)


if __name__ == "__main__":
    unittest.main()
