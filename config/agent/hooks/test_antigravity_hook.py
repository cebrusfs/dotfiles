#!/usr/bin/env python3
"""Unit tests for the Antigravity (Jetski) hook adapter."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import textwrap
import unittest
from unittest import mock
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "antigravity_hook",
    Path(__file__).with_name("antigravity-hook.py"),
)
assert _spec and _spec.loader
adapter = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(adapter)


def run_main(argv: list[str], stdin: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        with mock.patch("sys.stdin", io.StringIO(stdin)):
            code = adapter.main(argv)
    return code, out.getvalue()


def tool_call(command: str, workspace: str, **args: str) -> dict:
    return {
        "toolCall": {"name": "run_command", "args": {"CommandLine": command, **args}},
        "workspacePaths": [workspace],
    }


class AdapterTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.workspace = self.tmp / "workspace"
        self.workspace.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def fake_hook(self, body: str) -> str:
        """Write a Python hook that reads the payload into `data`, then runs body."""
        path = self.tmp / f"hook_{len(list(self.tmp.iterdir()))}.py"
        path.write_text(
            "import json, os, sys\ndata = json.load(sys.stdin)\n" + textwrap.dedent(body),
            encoding="utf-8",
        )
        return str(path)


class PreToolUse(AdapterTestCase):
    def test_real_jj_guard_denies_ignore_immutable(self) -> None:
        verdict = adapter.pre_tool_use(
            tool_call("jj rebase -d main --ignore-immutable", str(self.workspace)),
            "jj-guard.py",
        )
        self.assertEqual(verdict["decision"], "deny")
        self.assertIn("--ignore-immutable", verdict["reason"])

    def test_real_jj_guard_enforces_deny_and_force_ask_tiers(self) -> None:
        for command in (
            "jj op abandon old",
            "jj util gc",
            "git push --force origin main",
            "git push origin :old",
            "git push origin +main",
        ):
            with self.subTest(deny=command):
                verdict = adapter.pre_tool_use(
                    tool_call(command, str(self.workspace)),
                    "jj-guard.py",
                    ["--report-ask"],
                )
                self.assertEqual(verdict["decision"], "deny")

        for command in (
            "jj git push --all",
            "git push origin feat",
            "git push --force-with-lease origin feat",
            "jj op restore abc",
            "jj op revert abc",
            "jj op integrate abc",
            "jj git remote add origin url",
        ):
            with self.subTest(ask=command):
                verdict = adapter.pre_tool_use(
                    tool_call(command, str(self.workspace)),
                    "jj-guard.py",
                    ["--report-ask"],
                )
                self.assertEqual(verdict["decision"], "force_ask")
                self.assertTrue(verdict["reason"])

        for command in ("jj git push --dry-run", "git push --dry-run origin main"):
            with self.subTest(allow=command):
                self.assertIsNone(
                    adapter.pre_tool_use(
                        tool_call(command, str(self.workspace)),
                        "jj-guard.py",
                        ["--report-ask"],
                    )
                )

    def test_real_jj_guard_allows_routine_command(self) -> None:
        self.assertIsNone(
            adapter.pre_tool_use(
                tool_call("jj st", str(self.workspace)),
                "jj-guard.py",
                ["--report-ask"],
            )
        )

    def test_translates_payload_and_runs_in_workspace(self) -> None:
        hook = self.fake_hook(
            """
            assert data["tool_name"] == "Bash"
            print(data["tool_input"]["command"] + "@" + os.getcwd(), file=sys.stderr)
            sys.exit(2)
            """
        )
        verdict = adapter.pre_tool_use(tool_call("ls -la", str(self.workspace)), hook)
        self.assertEqual(
            verdict, {"decision": "deny", "reason": f"ls -la@{self.workspace.resolve()}"}
        )

    def test_prefers_the_tool_call_cwd(self) -> None:
        other = self.tmp / "other"
        other.mkdir()
        top_cwd = self.tmp / "top"
        top_cwd.mkdir()
        hook = self.fake_hook("print(os.getcwd(), file=sys.stderr); sys.exit(2)")
        payload = {**tool_call("ls", str(self.workspace), Cwd=str(other)), "cwd": str(top_cwd)}
        verdict = adapter.pre_tool_use(payload, hook)
        self.assertEqual(verdict["reason"], str(other.resolve()))

    def test_uses_common_cwd_before_workspace_paths(self) -> None:
        top_cwd = self.tmp / "top"
        top_cwd.mkdir()
        hook = self.fake_hook("print(os.getcwd(), file=sys.stderr); sys.exit(2)")
        payload = {**tool_call("ls", str(self.workspace)), "cwd": str(top_cwd)}
        verdict = adapter.pre_tool_use(payload, hook)
        self.assertEqual(verdict["reason"], str(top_cwd.resolve()))

    def test_accepts_arguments_key(self) -> None:
        hook = self.fake_hook("sys.exit(2)")
        data = {
            "toolCall": {"name": "run_command", "arguments": {"CommandLine": "ls"}},
            "workspacePaths": [str(self.workspace)],
        }
        self.assertEqual(adapter.pre_tool_use(data, hook)["decision"], "deny")

    def test_other_exit_codes_are_no_opinion(self) -> None:
        for code in (0, 1):
            with self.subTest(code=code):
                hook = self.fake_hook(f"sys.exit({code})")
                self.assertIsNone(
                    adapter.pre_tool_use(tool_call("ls", str(self.workspace)), hook)
                )

    def test_skips_other_tools_and_empty_commands(self) -> None:
        marker = self.tmp / "ran"
        hook = self.fake_hook(f"open({str(marker)!r}, 'w').close(); sys.exit(2)")
        view = {"toolCall": {"name": "view_file", "args": {"AbsolutePath": "/x"}}}
        self.assertIsNone(adapter.pre_tool_use(view, hook))
        self.assertIsNone(adapter.pre_tool_use(tool_call("  ", str(self.workspace)), hook))
        self.assertFalse(marker.exists())


class Stop(AdapterTestCase):
    def stop_payload(self, **fields: object) -> dict:
        return {"workspacePaths": [str(self.workspace)], **fields}

    def test_block_becomes_continue(self) -> None:
        hook = self.fake_hook(
            """
            assert data["stop_hook_active"] is False
            print(json.dumps({"decision": "block", "reason": "commit " + os.getcwd()}))
            """
        )
        verdict = adapter.stop(self.stop_payload(terminationReason="NO_TOOL_CALL"), hook)
        self.assertEqual(
            verdict, {"decision": "continue", "reason": f"commit {self.workspace.resolve()}"}
        )

    def test_forwards_continuation_active_to_stop_hook_active(self) -> None:
        hook = self.fake_hook(
            """
            if data["stop_hook_active"]:
                sys.exit(0)
            print(json.dumps({"decision": "block", "reason": "nudge"}))
            """
        )
        for field in ("continuationActive", "continuation_active"):
            with self.subTest(field=field):
                self.assertIsNone(adapter.stop(self.stop_payload(**{field: True}), hook))
        self.assertEqual(
            adapter.stop(self.stop_payload(continuationActive=False), hook),
            {"decision": "continue", "reason": "nudge"},
        )

    def test_uses_common_cwd_for_stop_hooks(self) -> None:
        top_cwd = self.tmp / "top"
        top_cwd.mkdir()
        hook = self.fake_hook(
            """
            print(json.dumps({"decision": "block", "reason": os.getcwd()}))
            """
        )
        verdict = adapter.stop({"cwd": str(top_cwd), "workspacePaths": []}, hook)
        self.assertEqual(verdict, {"decision": "continue", "reason": str(top_cwd.resolve())})

    def test_marks_subagent_invocations_as_workers(self) -> None:
        hook = self.fake_hook(
            """
            worker = os.environ.get("AGENT_DELEGATE_WORKER", "")
            print(json.dumps({"decision": "block", "reason": f"worker={worker}"}))
            """
        )
        subagent = self.stop_payload(
            conversationId="sub-1", rootConversationId="root-1"
        )
        top_level = self.stop_payload(
            conversationId="root-1", rootConversationId="root-1"
        )
        with mock.patch.dict(os.environ):
            os.environ.pop("AGENT_DELEGATE_WORKER", None)
            self.assertEqual(
                adapter.stop(subagent, hook),
                {"decision": "continue", "reason": "worker=1"},
            )
            self.assertEqual(
                adapter.stop(top_level, hook),
                {"decision": "continue", "reason": "worker="},
            )

    def test_silent_hook_lets_the_turn_end(self) -> None:
        self.assertIsNone(adapter.stop(self.stop_payload(), self.fake_hook("pass")))

    def test_skips_abnormal_termination_non_idle_and_missing_workspace(self) -> None:
        marker = self.tmp / "ran"
        hook = self.fake_hook(f"open({str(marker)!r}, 'w').close()")
        cancelled = self.stop_payload(terminationReason="USER_CANCELED")
        busy = self.stop_payload(terminationReason="NO_TOOL_CALL", fullyIdle=False)
        self.assertIsNone(adapter.stop(cancelled, hook))
        self.assertIsNone(adapter.stop(busy, hook))
        self.assertIsNone(adapter.stop({"workspacePaths": []}, hook))
        self.assertFalse(marker.exists())


class PreInvocation(AdapterTestCase):
    def test_injects_context_on_first_invocation(self) -> None:
        hook = self.fake_hook(
            """
            assert data["hook_event_name"] == "UserPromptSubmit"
            assert data["session_id"] == "conv-1"
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": "Plan headroom (1m ago): claude 7d 40%."
                }
            }))
            """
        )
        verdict = adapter.pre_invocation(
            {
                "invocationNum": 0,
                "conversationId": "conv-1",
                "rootConversationId": "conv-1",
                "workspacePaths": [str(self.workspace)],
            },
            hook,
        )
        self.assertEqual(
            verdict,
            {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": "Plan headroom (1m ago): claude 7d 40%."
                        }
                    }
                ]
            },
        )

    def test_skips_followup_invocations_and_subagents(self) -> None:
        marker = self.tmp / "ran"
        hook = self.fake_hook(f"open({str(marker)!r}, 'w').close()")
        self.assertIsNone(
            adapter.pre_invocation(
                {"invocationNum": 1, "conversationId": "c1", "rootConversationId": "c1"},
                hook,
            )
        )
        self.assertIsNone(
            adapter.pre_invocation(
                {"invocationNum": 0, "conversationId": "sub", "rootConversationId": "root"},
                hook,
            )
        )
        self.assertFalse(marker.exists())

    def test_silent_hook_returns_none(self) -> None:
        self.assertIsNone(
            adapter.pre_invocation(
                {"invocationNum": 0, "conversationId": "c1", "rootConversationId": "c1"},
                self.fake_hook("pass"),
            )
        )


class Main(AdapterTestCase):
    def test_prints_the_verdict_as_json(self) -> None:
        hook = self.fake_hook("print('no', file=sys.stderr); sys.exit(2)")
        code, out = run_main(
            ["pre-tool-use", hook], json.dumps(tool_call("ls", str(self.workspace)))
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"decision": "deny", "reason": "no"})

    def test_fails_open(self) -> None:
        cases = {
            "invalid JSON": (["pre-tool-use", "jj-guard.py"], "not json"),
            "missing hook": (
                ["pre-tool-use", str(self.tmp / "missing.sh")],
                json.dumps(tool_call("ls", str(self.workspace))),
            ),
            "bad usage": (["nope"], "{}"),
        }
        for name, (argv, stdin) in cases.items():
            with self.subTest(name):
                self.assertEqual(run_main(argv, stdin), (0, ""))


if __name__ == "__main__":
    unittest.main()
