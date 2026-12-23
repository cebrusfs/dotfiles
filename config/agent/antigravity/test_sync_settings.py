#!/usr/bin/env python3
"""Regression tests for portable Antigravity CLI settings baseline sync."""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("sync-settings.py")
SOURCE = Path(__file__).with_name("settings-baseline.json")


class AntigravitySettingsSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="agy-settings-sync-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = self.root / "antigravity-cli" / "settings.json"
        self.target.parent.mkdir(parents=True)

    def run_sync(
        self,
        *args: str,
        source: Path = SOURCE,
        target: Path | None = None,
        home: str = "/home/example",
        repo: str = "/opt/src/dotfiles",
        platform: str = "linux",
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess:
        run_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        if env is not None:
            run_env = {**env, "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--source",
                str(source),
                "--target",
                str(target or self.target),
                "--home",
                home,
                "--repo",
                repo,
                "--platform",
                platform,
                *args,
            ],
            env=run_env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_darwin_and_linux_expand_home_and_repo_placeholders(self) -> None:
        darwin_target = self.root / "darwin" / "settings.json"
        linux_target = self.root / "linux" / "settings.json"

        darwin = self.run_sync(
            "--apply",
            target=darwin_target,
            home="/Users/corp",
            repo="/Users/corp/src/dotfiles",
            platform="darwin",
        )
        linux = self.run_sync(
            "--apply",
            target=linux_target,
            home="/home/corp",
            repo="/opt/src/dotfiles",
            platform="linux",
        )
        self.assertEqual(darwin.returncode, 0, darwin.stderr)
        self.assertEqual(linux.returncode, 0, linux.stderr)

        d_allow = json.loads(darwin_target.read_text(encoding="utf-8"))["permissions"]["allow"]
        l_allow = json.loads(linux_target.read_text(encoding="utf-8"))["permissions"]["allow"]

        self.assertIn("read_file(/Users/corp/src/dotfiles/config/mise)", d_allow)
        self.assertIn("write_file(/Users/corp/.cache/gh)", d_allow)
        self.assertIn("write_file(/Users/corp/Library/Caches/org.swift.swiftpm/manifests)", d_allow)
        self.assertNotIn("write_file(/Users/corp/.cache/mise)", d_allow)

        self.assertIn("read_file(/opt/src/dotfiles/config/mise)", l_allow)
        self.assertIn("write_file(/home/corp/.cache/gh)", l_allow)
        self.assertIn("write_file(/home/corp/.cache/mise)", l_allow)
        self.assertIn("write_file(/home/corp/.cache/uv)", l_allow)
        self.assertIn("write_file(/home/corp/.cargo)", l_allow)
        self.assertNotIn("write_file(/home/corp/Library/Caches/org.swift.swiftpm/manifests)", l_allow)

        for data_text in (
            darwin_target.read_text(encoding="utf-8"),
            linux_target.read_text(encoding="utf-8"),
        ):
            self.assertNotIn("<HOME>", data_text)
            self.assertNotIn("<REPO>", data_text)

    def test_union_merge_preserves_local_state_and_retires_old_rules(self) -> None:
        local = {
            "trustedWorkspaces": ["/home/example/project"],
            "model": "gemini-4-neon-xhigh",
            "permissions": {
                "ask": ["command(jj op restore)"],
                "allow": ["read_url(internal.example)", "write_file(/home/example/.cache/gh)"],
                "deny": ["command(jj git push)", "read_file(/home/example/.secret)"],
            },
        }
        self.target.write_text(json.dumps(local), encoding="utf-8")

        result = self.run_sync("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)

        after = json.loads(self.target.read_text(encoding="utf-8"))
        self.assertEqual(after["trustedWorkspaces"], local["trustedWorkspaces"])
        self.assertEqual(after["model"], local["model"])
        self.assertEqual(after["permissions"]["ask"], local["permissions"]["ask"])
        self.assertNotIn("command(jj git push)", after["permissions"]["deny"])
        self.assertIn("read_file(/home/example/.secret)", after["permissions"]["deny"])
        self.assertIn("read_url(internal.example)", after["permissions"]["allow"])
        self.assertEqual(
            after["permissions"]["allow"].count("write_file(/home/example/.cache/gh)"), 1
        )
        self.assertEqual(after["permissions"]["allow"][0], "read_url(internal.example)")

    def test_already_in_sync_avoids_reformatting_or_backups(self) -> None:
        first = self.run_sync("--apply")
        self.assertEqual(first.returncode, 0, first.stderr)
        synced = json.loads(self.target.read_text(encoding="utf-8"))
        compact = json.dumps({**synced, "model": "keep"}, separators=(",", ":"))
        self.target.write_text(compact, encoding="utf-8")

        for args in (("--check",), ("--apply",)):
            with self.subTest(args=args):
                result = self.run_sync(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.target.read_text(encoding="utf-8"), compact)
                self.assertEqual(list(self.target.parent.glob("*.bak")), [])

    def test_preview_and_check_do_not_write(self) -> None:
        initial = '{"permissions":{"deny":["command(jj git push)"]}}\n'
        self.target.write_text(initial, encoding="utf-8")

        for args, expected in (((), 0), (("--check",), 1)):
            with self.subTest(args=args):
                result = self.run_sync(*args)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertIn("command(jj git push)", result.stdout)
                self.assertEqual(self.target.read_text(encoding="utf-8"), initial)
                self.assertEqual(list(self.target.parent.glob("*.bak")), [])

    def test_apply_backs_up_once_and_sets_0600_for_new_file(self) -> None:
        fresh = self.root / "fresh" / "settings.json"
        created = self.run_sync("--apply", target=fresh)
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertEqual(stat.S_IMODE(fresh.stat().st_mode), 0o600)

        initial = '{"permissions":{"allow":["read_url(custom.example)"]}}\n'
        self.target.write_text(initial, encoding="utf-8")
        result = self.run_sync("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        backups = list(self.target.parent.glob("settings.json.*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), initial)
        applied = self.target.read_bytes()

        for args in (("--check",), ("--apply",)):
            rerun = self.run_sync(*args)
            self.assertEqual(rerun.returncode, 0, rerun.stderr)
            self.assertEqual(self.target.read_bytes(), applied)
            self.assertEqual(list(self.target.parent.glob("*.bak")), backups)

    def test_if_present_skips_when_dir_and_cli_absent_and_runs_when_cli_present(self) -> None:
        absent = self.root / "absent" / "settings.json"
        empty_bin = self.root / "empty-bin"
        empty_bin.mkdir()
        skipped = self.run_sync(
            "--apply", "--if-present", target=absent, env={"PATH": str(empty_bin)}
        )
        self.assertEqual(skipped.returncode, 0, skipped.stderr)
        self.assertFalse(absent.parent.exists())

        fake_bin = self.root / "fake-bin"
        fake_bin.mkdir()
        agy = fake_bin / "agy"
        agy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        agy.chmod(0o755)
        ran = self.run_sync(
            "--apply", "--if-present", target=absent, env={"PATH": str(fake_bin)}
        )
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertTrue(absent.exists())

    def test_malformed_source_or_target_is_not_overwritten(self) -> None:
        for invalid in ("source", "target"):
            with self.subTest(invalid=invalid):
                source = self.root / f"{invalid}-source.json"
                source.write_text(SOURCE.read_text(encoding="utf-8"), encoding="utf-8")
                self.target.write_text('{"permissions":{"allow":[]}}\n', encoding="utf-8")
                bad = source if invalid == "source" else self.target
                bad.write_text("{broken json", encoding="utf-8")
                before = self.target.read_bytes()

                result = self.run_sync("--apply", source=source)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.target.read_bytes(), before)
                self.assertEqual(list(self.target.parent.glob("*.bak")), [])


if __name__ == "__main__":
    unittest.main()
