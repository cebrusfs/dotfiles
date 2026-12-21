#!/usr/bin/env python3
"""Exercise the Claude workspace hooks in a disposable home."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

CREATE = Path(__file__).resolve().with_name("jj-workspace-create.sh")
REMOVE = CREATE.with_name("jj-workspace-remove.sh")


class HookCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "working" / "jj-workspaces"
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.home),
            "TMPDIR": str(self.home),
            "JJ_USER": "Hook test",
            "JJ_EMAIL": "hook@example.invalid",
        }

    def hook(self, script: Path, **payload: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(script)], input=json.dumps(payload), cwd=self.home,
            capture_output=True, text=True, env=self.env,
        )

    def assert_kept(self, path: Path, reason: str = "") -> None:
        result = self.hook(REMOVE, worktree_path=str(path))
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn(reason, result.stderr)
        self.assertTrue(path.exists())


class WorkspaceGuards(HookCase):
    """Run even on CI hosts without jj. Never let the fake remove a file."""

    def setUp(self) -> None:
        super().setUp()
        self.ws = self.root / "worker"
        self.ws.mkdir(parents=True)
        self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]
        self.calls = self.home / "calls"
        fake = self.home / "jj"
        fake.write_text(
            r'''#!/bin/sh
echo "$*" >>"$HOME/calls"
case "$*" in
    *"workspace list"*) echo "worker $HOME/working/jj-workspaces/worker" ;;
    *" log "*) echo abcd ;;
    *"file list"*) exit "$LIST_STATUS" ;;
    *"workspace remove"*) exit "$REMOVE_STATUS" ;;
    *) exit 99 ;;
esac
'''
        )
        fake.chmod(0o755)
        self.env.update(LIST_STATUS="0", REMOVE_STATUS="0")

    def record(self) -> None:
        (self.ws / ".jj").mkdir()
        (self.ws / ".jj/claude-worktree.json").write_text(json.dumps(
            {"name": "worker", "path": str(self.ws), "initial": "abcd"}
        ))

    def test_foreign_nested_and_symlink_paths(self) -> None:
        other = self.home / "repo/working/jj-workspaces/worker"
        other.mkdir(parents=True)
        link = self.root / "link"
        link.symlink_to(other)
        for path in (other, link, self.ws / "../worker", self.root / "..", self.ws):
            with self.subTest(path=path):
                self.assert_kept(path)
        (self.ws / ".jj").mkdir()
        self.assert_kept(self.ws, "missing creation record")
        self.assertFalse(self.calls.exists())

    def test_symlinked_parent(self) -> None:
        self.record()
        self.root.rename(self.home / "other")
        self.root.symlink_to(self.home / "other")
        self.assert_kept(self.ws)
        result = self.hook(CREATE, cwd=str(self.home), name="worker")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_symlinked_working_parent(self) -> None:
        self.record()
        working = self.home / "working"
        working.rename(self.home / "other-working")
        working.symlink_to(self.home / "other-working")
        self.assert_kept(self.ws)
        result = self.hook(CREATE, cwd=str(self.home), name="worker")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_bad_record_or_changed_git_pointer(self) -> None:
        self.record()
        (self.ws / ".git").write_text("gitdir: elsewhere")
        self.assert_kept(self.ws, "changed Git metadata")
        (self.ws / ".jj/claude-worktree.json").write_text("{}")
        self.assert_kept(self.ws, "invalid creation record")
        self.assertFalse(self.calls.exists())

    def test_failed_inventory_does_not_look_like_an_empty_tree(self) -> None:
        self.record()
        self.env["LIST_STATUS"] = "1"
        self.assert_kept(self.ws)
        self.assertNotIn("workspace remove", self.calls.read_text())

    def test_failed_or_incomplete_removal_has_no_fallback(self) -> None:
        self.record()
        self.env["REMOVE_STATUS"] = "1"
        self.assert_kept(self.ws)
        self.assertIn("workspace remove -- worker", self.calls.read_text())
        self.env["REMOVE_STATUS"] = "0"
        self.assert_kept(self.ws, "jj did not remove")


@unittest.skipUnless(shutil.which("jj"), "requires jj")
class WorkspaceLifecycle(HookCase):
    def setUp(self) -> None:
        super().setUp()
        self.repo = self.home / "main repo"
        self.repo.mkdir()
        self.jj(self.repo, "git", "init", "--colocate")
        self.jj(self.repo, "config", "set", "--repo", "revsets.workspace-add", "@-")
        (self.repo / ".gitignore").write_text("ignored*\n")
        (self.repo / "tracked").write_text("base\n")
        self.jj(self.repo, "commit", "-m", "test: baseline")
        self.ws = self.create()

    def jj(self, cwd: Path, *args: str) -> str:
        result = subprocess.run(
            ["jj", *args], cwd=cwd, env=self.env, text=True, capture_output=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def create(self) -> Path:
        result = self.hook(CREATE, cwd=str(self.repo), name="worker")
        self.assertEqual(result.returncode, 0, result.stderr)
        ws = Path(result.stdout.strip())
        self.assertEqual(ws.parent, self.root)
        self.assertEqual((ws / "tracked").read_text(), "base\n")
        return ws

    def test_clean_removal_and_delayed_duplicate(self) -> None:
        result = self.hook(REMOVE, worktree_path=str(self.ws))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.ws.exists())
        self.assertNotIn("worker", self.jj(self.repo, "workspace", "list", "-T", "name"))
        new = self.create()
        self.assertNotEqual(new, self.ws)
        self.assertEqual(self.hook(REMOVE, worktree_path=str(self.ws)).returncode, 0)
        self.assertTrue(new.is_dir())

    def test_ignored_file_and_empty_directory(self) -> None:
        ignored = self.ws / "ignored\nsecond line"
        ignored.write_text("local only")
        self.assert_kept(self.ws, "extra or missing files")
        self.assertEqual(ignored.read_text(), "local only")
        ignored.unlink()
        (self.ws / ".hidden").mkdir()
        self.assert_kept(self.ws, "extra or missing files")

    def test_edit_and_empty_tip_after_commit(self) -> None:
        (self.ws / "tracked").write_text("worker result")
        self.assert_kept(self.ws, "changed revision")
        self.jj(self.ws, "commit", "-m", "test: keep worker result")
        self.assert_kept(self.ws, "changed revision")
        self.assertEqual((self.ws / "tracked").read_text(), "worker result")

    def test_stale_checkout_is_not_updated_for_cleanup(self) -> None:
        self.jj(self.repo, "config", "set", "--repo", "snapshot.auto-update-stale", "true")
        (self.repo / "tracked").write_text("new baseline")
        self.jj(self.repo, "commit", "-m", "test: change base")
        self.jj(self.repo, "rebase", "-r", "worker@", "-o", "@-")
        self.assert_kept(self.ws)
        self.assertEqual((self.ws / "tracked").read_text(), "base\n")

    def test_copied_checkout_cannot_remove_original(self) -> None:
        copied = self.root / "copy"
        shutil.copytree(self.ws, copied, symlinks=True)
        self.assert_kept(copied, "invalid creation record")
        record = copied / ".jj/claude-worktree.json"
        data = json.loads(record.read_text())
        data["path"] = str(copied)
        record.write_text(json.dumps(data))
        self.assert_kept(copied, "workspace registration changed")
        self.assertTrue(self.ws.is_dir())


if __name__ == "__main__":
    unittest.main()
