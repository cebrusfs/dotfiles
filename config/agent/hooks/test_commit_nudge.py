#!/usr/bin/env python3
"""Only the lead can consume a reminder for an unnamed jj change."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HOOK = Path(__file__).with_name("commit-nudge.sh")


class CommitNudge(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.env = {
            "HOME": str(self.root),
            "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
            "AGENT_HOOK_STATE_HOME": str(self.root / "state"),
            "TEST_LOG": "unnamed",
        }
        jj = self.root / "jj"
        jj.write_text(
            r"""#!/bin/sh
printf '%s\n' "$1" >> "$HOME/jj-called"
case "$1" in
    --ignore-working-copy)
        [ "$2" = log ] || exit 1
        printf '%s\n' "$TEST_LOG"
        exit "${TEST_LOG_EXIT:-0}" ;;
    root) pwd ;;
    st) printf 'M a/file\nM b/file\n' ;;
    diff) echo "$TEST_DIFF" ;;
    *) exit 1 ;;
esac
""",
            encoding="utf-8",
        )
        jj.chmod(0o755)

    def stop(
        self, marker: str = "", *, diff: str = "first", active: bool = False
    ) -> str:
        env = {**self.env, "TEST_DIFF": diff}
        if marker:
            env["AGENT_DELEGATE_WORKER"] = marker
        return subprocess.run(
            ["bash", str(HOOK)],
            cwd=self.repo,
            env=env,
            input=json.dumps({"hook_event_name": "Stop", "stop_hook_active": active}),
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    def test_named_or_uncertain_skips_status_diff_and_fingerprint(self) -> None:
        calls = self.root / "jj-called"
        cases = [("named", "0"), ("", "0"), ("unknown", "0"), ("unnamed", "1")]
        for output, code in cases:
            with self.subTest(output=output, code=code):
                self.env.update(TEST_LOG=output, TEST_LOG_EXIT=code)
                calls.write_text("")
                self.assertEqual(self.stop(), "")
                self.assertEqual(calls.read_text(), "--ignore-working-copy\n")
                self.assertFalse((self.root / "state").exists())

    def test_unnamed_respects_threshold_ignore_and_deduplication(self) -> None:
        self.env["AGENT_COMMIT_NUDGE_MIN_PATHS"] = "3"
        self.assertEqual(self.stop(), "")
        del self.env["AGENT_COMMIT_NUDGE_MIN_PATHS"]
        ignore = self.repo / ".agents" / "commit-nudge-ignore"
        ignore.parent.mkdir()
        ignore.write_text("a/\n")
        self.assertEqual(self.stop(), "")
        self.assertFalse((self.root / "state").exists())
        ignore.write_text("")
        self.assertEqual(json.loads(self.stop())["decision"], "block")
        self.assertEqual(self.stop(), "")
        self.assertEqual(json.loads(self.stop(diff="other"))["decision"], "block")

    @unittest.skipUnless(shutil.which("jj"), "requires jj")
    def test_real_jj_description_and_unsnapshotted_edits(self) -> None:
        self.env.update(
            PATH=os.environ["PATH"], JJ_USER="Hook test", JJ_EMAIL="hook@example.invalid"
        )

        def jj(*args: str) -> str:
            return subprocess.run(
                ["jj", *args], cwd=self.repo, env=self.env, check=True,
                text=True, capture_output=True,
            ).stdout

        jj("git", "init", "--colocate")
        for name in ("a", "b"):
            (self.repo / name).write_text("initial\n")
        probe = ("--ignore-working-copy", "log", "-r", "@", "--no-graph", "-T", "commit_id")
        for title in ("app: update files", "WIP", "private: local-only"):
            jj("describe", "-m", title)
            before = jj(*probe)
            (self.repo / "a").write_text(title)
            self.assertEqual(self.stop(), "")
            self.assertEqual(jj(*probe), before)
            self.assertFalse((self.root / "state").exists())
        jj("describe", "-m", "  \t ")
        self.assertEqual(json.loads(self.stop())["decision"], "block")
        self.assertEqual(self.stop(), "")

    def test_worker_leaves_lead_reminder_available(self) -> None:
        self.assertEqual(self.stop("1"), "")
        self.assertFalse((self.root / "jj-called").exists())
        self.assertFalse((self.root / "state").exists())
        self.assertEqual(json.loads(self.stop())["decision"], "block")
        self.assertEqual(self.stop("1", diff="other"), "")
        self.assertEqual(self.stop(), "")
        self.assertEqual(json.loads(self.stop(diff="other"))["decision"], "block")

    def test_reentry_and_exact_worker_marker(self) -> None:
        self.assertEqual(self.stop(active=True), "")
        self.assertFalse((self.root / "jj-called").exists())
        self.assertFalse((self.root / "state").exists())
        self.assertEqual(json.loads(self.stop("0"))["decision"], "block")


if __name__ == "__main__":
    unittest.main()
