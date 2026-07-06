#!/usr/bin/env python3
"""Only the lead consumes the shared commit reminder for a given diff."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HOOK = Path(__file__).with_name("commit-nudge.sh")


class CommitNudge(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        jj = self.root / "jj"
        jj.write_text(
            r"""#!/bin/sh
touch jj-called
case "$1" in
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
        env = {
            "HOME": str(self.root),
            "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
            "AGENT_HOOK_STATE_HOME": str(self.root / "state"),
            "TEST_DIFF": diff,
        }
        if marker:
            env["AGENT_DELEGATE_WORKER"] = marker
        return subprocess.run(
            ["bash", str(HOOK)],
            cwd=self.root,
            env=env,
            input=json.dumps({"hook_event_name": "Stop", "stop_hook_active": active}),
            capture_output=True,
            text=True,
            check=True,
        ).stdout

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
        self.assertEqual(json.loads(self.stop("0"))["decision"], "block")


if __name__ == "__main__":
    unittest.main()
