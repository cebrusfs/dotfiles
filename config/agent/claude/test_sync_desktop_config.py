#!/usr/bin/env python3
"""Regression tests for syncing managed Claude Desktop shortcut preferences."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("sync-desktop-config.py")
SOURCE = Path(__file__).with_name("desktop-config.json")


class ClaudeDesktopConfigSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="claude-desktop-sync-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = self.root / "Claude" / "claude_desktop_config.json"
        self.target.parent.mkdir(parents=True)

    def run_sync(self, *args: str, source: Path = SOURCE, target: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--source",
                str(source),
                "--target",
                str(target or self.target),
                *args,
            ],
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            check=False,
        )

    def test_merges_managed_keys_while_preserving_private_local_state(self) -> None:
        local = {
            "coworkUserFilesPath": "/Users/example/Documents/Claude",
            "mcpServers": {"local-tool": {"command": "echo"}},
            "preferences": {
                "quickEntryShortcut": "double-tap-option",
                "dictationShortcut": {"accelerator": "Alt+Space"},
                "localAgentModeTrustedFolders": ["/Users/example/work"],
                "menuBarEnabled": True,
            },
        }
        self.target.write_text(json.dumps(local), encoding="utf-8")

        result = self.run_sync("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)

        after = json.loads(self.target.read_text(encoding="utf-8"))
        source = json.loads(SOURCE.read_text(encoding="utf-8"))

        self.assertEqual(after["coworkUserFilesPath"], local["coworkUserFilesPath"])
        self.assertEqual(after["mcpServers"], local["mcpServers"])
        self.assertEqual(
            after["preferences"]["localAgentModeTrustedFolders"],
            local["preferences"]["localAgentModeTrustedFolders"],
        )
        self.assertTrue(after["preferences"]["menuBarEnabled"])
        for key, value in source["preferences"].items():
            self.assertEqual(after["preferences"][key], value)

    def test_already_in_sync_avoids_reformatting_or_backups(self) -> None:
        source = json.loads(SOURCE.read_text(encoding="utf-8"))
        compact = json.dumps(
            {
                "coworkUserFilesPath": "/Users/example/work",
                "preferences": {**source["preferences"], "menuBarEnabled": True},
            },
            separators=(",", ":"),
        )
        self.target.write_text(compact, encoding="utf-8")

        for args in (("--check",), ("--apply",)):
            with self.subTest(args=args):
                result = self.run_sync(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.target.read_text(encoding="utf-8"), compact)
                self.assertEqual(list(self.target.parent.glob("*.bak")), [])

    def test_preview_and_check_do_not_write(self) -> None:
        initial = '{"preferences":{"quickEntryShortcut":"alt+space"}}\n'
        self.target.write_text(initial, encoding="utf-8")

        for args, expected in (((), 0), (("--check",), 1)):
            with self.subTest(args=args):
                result = self.run_sync(*args)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertIn("quickEntryDictationShortcut", result.stdout)
                self.assertEqual(self.target.read_text(encoding="utf-8"), initial)
                self.assertEqual(list(self.target.parent.glob("*.bak")), [])

    def test_apply_backs_up_once_and_then_checks_clean(self) -> None:
        initial = '{"preferences":{"quickEntryShortcut":"alt+space"}}\n'
        self.target.write_text(initial, encoding="utf-8")

        result = self.run_sync("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        backups = list(self.target.parent.glob("claude_desktop_config.json.*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), initial)
        applied = self.target.read_bytes()

        for args in (("--check",), ("--apply",)):
            result = self.run_sync(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.target.read_bytes(), applied)
            self.assertEqual(list(self.target.parent.glob("*.bak")), backups)

    def test_if_present_skips_missing_app_directory(self) -> None:
        absent = self.root / "Absent" / "claude_desktop_config.json"
        result = self.run_sync("--apply", "--if-present", target=absent)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(absent.parent.exists())

    def test_fresh_apply_without_if_present_creates_file(self) -> None:
        fresh = self.root / "Fresh" / "claude_desktop_config.json"
        result = self.run_sync("--apply", target=fresh)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(fresh.read_text(encoding="utf-8")),
            json.loads(SOURCE.read_text(encoding="utf-8")),
        )

    def test_malformed_source_or_target_is_not_overwritten(self) -> None:
        for invalid in ("source", "target"):
            with self.subTest(invalid=invalid):
                source = self.root / f"{invalid}-source.json"
                source.write_text(SOURCE.read_text(encoding="utf-8"), encoding="utf-8")
                self.target.write_text('{"preferences":{}}\n', encoding="utf-8")
                bad = source if invalid == "source" else self.target
                bad.write_text("{broken json", encoding="utf-8")
                before = self.target.read_bytes()

                result = self.run_sync("--apply", source=source)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.target.read_bytes(), before)
                self.assertEqual(list(self.target.parent.glob("*.bak")), [])


if __name__ == "__main__":
    unittest.main()
