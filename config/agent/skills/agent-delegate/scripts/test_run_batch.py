#!/usr/bin/env python3
"""Automated tests for config/agent/skills/agent-delegate/scripts/run-batch.sh."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from unittest import mock


SCRIPT = Path(__file__).with_name("run-batch.sh")


def _reset_signals() -> None:
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, signal.SIG_DFL)


class RunBatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.job = self.make_job()

    def make_job(self) -> Path:
        temp = tempfile.TemporaryDirectory(prefix="run-batch-test-")
        self.addCleanup(temp.cleanup)
        job = Path(temp.name).resolve()
        (job / "todo").mkdir()
        return job

    def add_task(
        self,
        name: str,
        body: str | None = None,
        *,
        owner: str | None = None,
        job: Path | None = None,
    ) -> Path:
        base = (job or self.job) / "todo"
        if owner is not None:
            base = base / owner
            base.mkdir(parents=True, exist_ok=True)
        path = base / f"{name}.md"
        path.write_text(body if body is not None else f"Brief for {name}\n", encoding="utf-8")
        return path

    def add_launcher(
        self,
        account: str,
        body: str,
        *,
        role: str = "run",
        executable: bool = True,
        job: Path | None = None,
    ) -> Path:
        path = (job or self.job) / f"{role}-{account}"
        path.write_text("#!/bin/sh\nset -eu\n" + body.lstrip("\n"), encoding="utf-8")
        path.chmod(0o755 if executable else 0o644)
        return path

    def add_diff(
        self,
        body: str,
        *,
        executable: bool = True,
        job: Path | None = None,
    ) -> Path:
        path = (job or self.job) / "diff"
        path.write_text("#!/bin/sh\nset -eu\n" + body.lstrip("\n"), encoding="utf-8")
        path.chmod(0o755 if executable else 0o644)
        return path

    def run_batch(
        self,
        *args: str,
        raw_args: list[str] | None = None,
        job: Path | None = None,
        input_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [str(SCRIPT)]
        if raw_args is not None:
            cmd.extend(raw_args)
        else:
            cmd.append(str(job or self.job))
            cmd.extend(args)
        return subprocess.run(
            cmd,
            input=input_text,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )

    def wait_for_path(self, path: Path, timeout: float = 3.0) -> None:
        deadline = time.monotonic() + timeout
        while not path.exists():
            if time.monotonic() >= deadline:
                self.fail(f"timed out waiting for {path}")
            time.sleep(0.02)

    def test_four_slots_thirty_tasks_run_once_respect_caps_and_list_not_started(self) -> None:
        caps = {"alpha": 5, "beta": 6, "gamma": 4, "delta": 7}
        expected_tasks = {f"task-{i:02d}" for i in range(1, 31)}
        for name in sorted(expected_tasks):
            self.add_task(name)

        for account in caps:
            self.add_launcher(
                account,
                f"""
dir=$1
name=$(basename "$dir")
printf '%s\\n' "{account}" >>"$dir/runs"
printf '%s\\n' "$name" >>"{self.job}/calls-{account}.log"
sleep 0.01
printf 'Completed %s by %s\\n' "$name" "{account}" >"$dir/report.md"
printf 'sess-%s-%s\\n' "{account}" "$name" >"$dir/session"
""",
            )

        proc = self.run_batch(*(f"{acct}:{cap}" for acct, cap in caps.items()))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        done_pattern = re.compile(
            rf"^- (task-\d\d) \((\w+)\): DONE, see {re.escape(str(self.job))}/(task-\d\d)/report\.md$"
        )
        not_started_pattern = re.compile(
            rf"^- not started: {re.escape(str(self.job))}/todo/(task-\d\d)\.md$"
        )

        done_by_task: dict[str, str] = {}
        not_started: list[str] = []
        for line in proc.stdout.splitlines():
            if m := done_pattern.match(line):
                task_name, acct, report_task = m.groups()
                self.assertEqual(task_name, report_task)
                self.assertNotIn(task_name, done_by_task, f"duplicate completion for {task_name}")
                done_by_task[task_name] = acct
            elif m := not_started_pattern.match(line):
                not_started.append(m.group(1))
            else:
                self.fail(f"unexpected stdout line: {line!r}")

        self.assertEqual(len(done_by_task), sum(caps.values()))
        self.assertEqual(len(not_started), 30 - sum(caps.values()))
        self.assertEqual(len(set(not_started)), len(not_started))
        self.assertTrue(set(done_by_task).isdisjoint(not_started))
        self.assertEqual(set(done_by_task) | set(not_started), expected_tasks)

        for task_name, acct in done_by_task.items():
            runs = (self.job / task_name / "runs").read_text(encoding="utf-8").splitlines()
            self.assertEqual(runs, [acct], f"{task_name} ran multiple times: {runs}")

        for acct, cap in caps.items():
            calls = (self.job / f"calls-{acct}.log").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(calls), cap, f"{acct} cap {cap}, ran {len(calls)}")
            board_count = sum(1 for owner in done_by_task.values() if owner == acct)
            self.assertEqual(board_count, cap)

        board_lines = (self.job / "board.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(board_lines), sum(caps.values()))

    def test_claim_is_exclusive_when_mkdir_succeeds_for_both_racers(self) -> None:
        # uutils mkdir, the default on Ubuntu 26.04, can report success to both
        # callers that create one directory at the same time. This stand-in holds
        # the two slots until they meet, then does the same.
        real_mkdir = shutil.which("mkdir")
        shim = self.job / "bin" / "mkdir"
        shim.parent.mkdir()
        shim.write_text(
            f"""#!/bin/sh
echo x >>"{self.job}/arrivals"
i=0
while [ "$(wc -l <"{self.job}/arrivals")" -lt 2 ] && [ "$i" -lt 100 ]; do
    sleep 0.05
    i=$((i + 1))
done
"{real_mkdir}" "$1" 2>/dev/null || [ -d "$1" ]
""",
            encoding="utf-8",
        )
        shim.chmod(0o755)

        cases = {
            "same brief": (None, None),
            "same name in two queues": ("alpha", None),
        }
        for label, owners in cases.items():
            with self.subTest(label):
                (self.job / "arrivals").unlink(missing_ok=True)
                job = self.make_job()
                for owner in set(owners):
                    self.add_task("only", owner=owner, job=job)
                for account in ("alpha", "beta"):
                    self.add_launcher(
                        account,
                        """
echo run >>"$1/runs"
echo done >"$1/report.md"
echo sess >"$1/session"
""",
                        job=job,
                    )

                path = f"{shim.parent}{os.pathsep}{os.environ['PATH']}"
                with mock.patch.dict(os.environ, {"PATH": path}):
                    proc = self.run_batch("alpha:1", "beta:1", job=job)

                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual((job / "only" / "runs").read_text(encoding="utf-8"), "run\n")
                # A brief that lost the race stays queued instead of vanishing.
                left = len(list((job / "todo").rglob("*.md")))
                self.assertEqual(left, len(set(owners)) - 1)

    def test_owner_scoped_brief_goes_only_to_that_owner(self) -> None:
        with self.subTest("other account cannot claim owner-scoped brief"):
            job = self.make_job()
            only_alpha = self.add_task("only-alpha", owner="alpha", job=job)
            self.add_task("only-beta", owner="beta", job=job)
            self.add_task("shared", job=job)
            self.add_launcher(
                "beta",
                """
dir=$1
printf 'done by beta\\n' >"$dir/report.md"
printf 'sess-beta\\n' >"$dir/session"
""",
                job=job,
            )

            proc = self.run_batch("beta:5", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.splitlines()
            self.assertIn(f"- only-beta (beta): DONE, see {job}/only-beta/report.md", lines)
            self.assertIn(f"- shared (beta): DONE, see {job}/shared/report.md", lines)
            self.assertIn(f"- not started: {only_alpha}", lines)
            self.assertTrue(only_alpha.exists())
            self.assertFalse((job / "only-alpha").exists())

        with self.subTest("concurrent slots respect owner-scoped briefs"):
            job = self.make_job()
            self.add_task("a1", owner="alpha", job=job)
            self.add_task("a2", owner="alpha", job=job)
            self.add_task("shared", job=job)
            for account in ("alpha", "beta"):
                self.add_launcher(
                    account,
                    f"""
dir=$1
sleep 0.01
printf 'done by {account}\\n' >"$dir/report.md"
printf 'sess-{account}\\n' >"$dir/session"
""",
                    job=job,
                )

            proc = self.run_batch("alpha:2", "beta:2", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.splitlines()
            self.assertIn(f"- a1 (alpha): DONE, see {job}/a1/report.md", lines)
            self.assertIn(f"- a2 (alpha): DONE, see {job}/a2/report.md", lines)
            self.assertIn(f"- shared (beta): DONE, see {job}/shared/report.md", lines)
            self.assertFalse(any("not started" in line for line in lines))

    def test_separate_owner_and_reviewer_launchers_with_review_prefixed_task(self) -> None:
        with self.subTest("todo/review-config.md uses owner launcher, not reviewer launcher"):
            job = self.make_job()
            self.add_task("review-config", "Audit review settings.\n", job=job)
            self.add_launcher(
                "acct",
                f"""
printf 'run:%s\\n' "$1" >>"{job}/calls.log"
printf 'Owner handled review-config.\\n' >"$1/report.md"
printf 'sess-acct\\n' >"$1/session"
""",
                role="run",
                job=job,
            )
            self.add_launcher(
                "acct",
                f"""
printf 'review:%s\\n' "$1" >>"{job}/calls.log"
printf 'OK\\n' >"$1/report.md"
""",
                role="review",
                job=job,
            )

            proc = self.run_batch("acct:1", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [f"- review-config (acct): DONE, see {job}/review-config/report.md"],
            )
            self.assertEqual(
                (job / "calls.log").read_text(encoding="utf-8").splitlines(),
                [f"run:{job}/review-config"],
            )

        with self.subTest("same account as owner and reviewer invokes each role launcher"):
            job = self.make_job()
            self.add_task("review-config", "Audit review settings.\n", job=job)
            self.add_launcher(
                "acct",
                f"""
printf 'run:%s|%s\\n' "$1" "${{2-}}" >>"{job}/calls.log"
printf 'Owner report.\\n' >"$1/report.md"
printf 'sess-acct\\n' >"$1/session"
""",
                role="run",
                job=job,
            )
            self.add_launcher(
                "acct",
                f"""
printf 'review:%s|%s\\n' "$1" "${{2-}}" >>"{job}/calls.log"
case "$(basename "$1")" in
    review-1) printf 'Finding 1\\n' >"$1/report.md" ;;
    review-2) printf 'OK\\n' >"$1/report.md" ;;
esac
""",
                role="review",
                job=job,
            )

            proc = self.run_batch("acct+acct:1", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [f"- review-config (acct+acct): DONE after review 2, see {job}/review-config/fix-1/report.md"],
            )
            self.assertEqual(
                (job / "calls.log").read_text(encoding="utf-8").splitlines(),
                [
                    f"run:{job}/review-config|",
                    f"review:{job}/review-config/review-1|",
                    f"run:{job}/review-config/fix-1|sess-acct",
                    f"review:{job}/review-config/review-2|",
                ],
            )

        with self.subTest("reviewer-only account does not need run-<account>"):
            job = self.make_job()
            self.add_task("t1", job=job)
            self.add_launcher(
                "owner",
                """
printf 'done\\n' >"$1/report.md"
printf 'sess-owner\\n' >"$1/session"
""",
                role="run",
                job=job,
            )
            self.add_launcher(
                "rev",
                """
printf 'OK\\n' >"$1/report.md"
""",
                role="review",
                job=job,
            )

            proc = self.run_batch("owner+rev:1", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [f"- t1 (owner+rev): DONE after review 1, see {job}/t1/report.md"],
            )

    def test_review_approves_at_once(self) -> None:
        self.add_task("t1", "Check acceptance criterion A.\n")
        self.add_launcher(
            "owner",
            """
dir=$1
printf 'Implemented criterion A.\\n' >"$dir/report.md"
printf 'sess-owner-1\\n' >"$dir/session"
""",
        )
        self.add_launcher(
            "reviewer",
            """
dir=$1
printf 'OK\\n' >"$dir/report.md"
printf 'sess-rev-1\\n' >"$dir/session"
""",
            role="review",
        )

        proc = self.run_batch("owner+reviewer:1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.splitlines(),
            [f"- t1 (owner+reviewer): DONE after review 1, see {self.job}/t1/report.md"],
        )

        review_brief = (self.job / "t1" / "review-1" / "brief.md").read_text(encoding="utf-8")
        self.assertIn("# Brief", review_brief)
        self.assertIn("Check acceptance criterion A.", review_brief)
        self.assertIn("# Report", review_brief)
        self.assertIn("Implemented criterion A.", review_brief)
        self.assertFalse((self.job / "t1" / "fix-1").exists())
        self.assertFalse((self.job / "t1" / "review-2").exists())

    def test_findings_fix_resumes_saved_session_then_approval(self) -> None:
        self.add_task("t1", "Deliver clean module.\n")
        self.add_launcher(
            "owner",
            f"""
dir=$1
session=${{2-}}
printf '%s|%s\\n' "$dir" "$session" >>"{self.job}/owner-calls.log"
if [ -z "$session" ]; then
    printf 'Initial draft report.\\n' >"$dir/report.md"
    printf 'sess-owner-42\\n' >"$dir/session"
else
    [ "$session" = "sess-owner-42" ] || exit 9
    printf 'Revised report fixing finding 1.\\n' >"$dir/report.md"
    printf '%s\\n' "$session" >"$dir/session"
fi
""",
        )
        self.add_launcher(
            "reviewer",
            """
dir=$1
case "$(basename "$dir")" in
    review-1) printf 'Finding 1: edge case missing.\\n' >"$dir/report.md" ;;
    review-2) printf 'OK\\n' >"$dir/report.md" ;;
    *) exit 9 ;;
esac
printf 'sess-rev\\n' >"$dir/session"
""",
            role="review",
        )

        proc = self.run_batch("owner+reviewer:1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.splitlines(),
            [f"- t1 (owner+reviewer): DONE after review 2, see {self.job}/t1/fix-1/report.md"],
        )

        owner_calls = (self.job / "owner-calls.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            owner_calls,
            [
                f"{self.job}/t1|",
                f"{self.job}/t1/fix-1|sess-owner-42",
            ],
        )

        fix_brief = (self.job / "t1" / "fix-1" / "brief.md").read_text(encoding="utf-8")
        self.assertIn("Finding 1: edge case missing.", fix_brief)

        review2_brief = (self.job / "t1" / "review-2" / "brief.md").read_text(encoding="utf-8")
        self.assertIn("Deliver clean module.", review2_brief)
        self.assertIn("Revised report fixing finding 1.", review2_brief)

    def test_findings_twice_gives_unresolved(self) -> None:
        self.add_task("t1")
        self.add_launcher(
            "owner",
            """
dir=$1
printf 'Attempt from owner.\\n' >"$dir/report.md"
printf 'sess-owner-99\\n' >"$dir/session"
""",
        )
        self.add_launcher(
            "reviewer",
            """
dir=$1
printf 'Still broken in %s.\\n' "$(basename "$dir")" >"$dir/report.md"
printf 'sess-rev\\n' >"$dir/session"
""",
            role="review",
        )

        proc = self.run_batch("owner+reviewer:1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.splitlines(),
            [f"- t1 (owner+reviewer): UNRESOLVED, see {self.job}/t1/review-2/report.md"],
        )
        self.assertTrue((self.job / "t1" / "fix-1").is_dir())
        self.assertTrue((self.job / "t1" / "review-2").is_dir())
        self.assertFalse((self.job / "t1" / "fix-2").exists())
        self.assertFalse((self.job / "t1" / "review-3").exists())

    def test_question_from_owner_and_reviewer_gives_asks_plain_and_bold(self) -> None:
        cases = [
            ("owner plain", "owner", "Context line.\nQUESTION: Which target?\n"),
            ("owner bold label", "owner", "Context line.\n**QUESTION:** Which target?\n"),
            ("owner bold line", "owner", "Context line.\n**QUESTION: Which target?**\n"),
            ("reviewer plain", "reviewer", "Checked brief.\nQUESTION: Is X allowed?\n"),
            ("reviewer bold label", "reviewer", "Checked brief.\n**QUESTION:** Is X allowed?\n"),
            ("reviewer bold line", "reviewer", "Checked brief.\n**QUESTION: Is X allowed?**\n"),
        ]

        for label, speaker, report_text in cases:
            with self.subTest(label):
                job = self.make_job()
                self.add_task("t1", job=job)
                if speaker == "owner":
                    self.add_launcher(
                        "owner",
                        f"""
dir=$1
cat <<'EOF' >"$dir/report.md"
{report_text}EOF
printf 'sess-owner\\n' >"$dir/session"
""",
                        job=job,
                    )
                    self.add_launcher(
                        "reviewer",
                        f"""
printf 'called\\n' >>"{job}/reviewer-called.log"
printf 'OK\\n' >"$1/report.md"
""",
                        role="review",
                        job=job,
                    )
                else:
                    self.add_launcher(
                        "owner",
                        """
dir=$1
printf 'Owner finished.\\n' >"$dir/report.md"
printf 'sess-owner\\n' >"$dir/session"
""",
                        job=job,
                    )
                    self.add_launcher(
                        "reviewer",
                        f"""
dir=$1
cat <<'EOF' >"$dir/report.md"
{report_text}EOF
printf 'sess-rev\\n' >"$dir/session"
""",
                        role="review",
                        job=job,
                    )

                proc = self.run_batch("owner+reviewer:1", job=job)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                if speaker == "owner":
                    self.assertEqual(
                        proc.stdout.splitlines(),
                        [f"- t1 (owner): ASKS, see {job}/t1/report.md"],
                    )
                    self.assertFalse((job / "reviewer-called.log").exists())
                    self.assertFalse((job / "t1" / "review-1").exists())
                else:
                    self.assertEqual(
                        proc.stdout.splitlines(),
                        [f"- t1 (owner+reviewer): ASKS, see {job}/t1/review-1/report.md"],
                    )
                    self.assertFalse((job / "t1" / "fix-1").exists())

    def test_mentioned_question_and_notes_below_ok_do_not_stop_the_review(self) -> None:
        self.add_task("t1")
        self.add_launcher(
            "owner",
            """
printf 'Covered:\\n- `QUESTION:` lines from both sides\\n' >"$1/report.md"
printf 'sess-owner\\n' >"$1/session"
""",
        )
        self.add_launcher(
            "reviewer",
            "printf '\\n**OK**\\n\\nCould not run the suite here.\\n' >\"$1/report.md\"\n",
            role="review",
        )

        proc = self.run_batch("owner+reviewer:1")
        self.assertEqual(
            proc.stdout.splitlines(),
            [f"- t1 (owner+reviewer): DONE after review 1, see {self.job}/t1/report.md"],
        )

    def test_failing_reviewer_gives_unreviewed_and_slot_continues(self) -> None:
        self.add_task("t1")
        self.add_task("t2")
        self.add_launcher(
            "owner",
            """
dir=$1
printf 'Owner done for %s.\\n' "$(basename "$dir")" >"$dir/report.md"
printf 'sess-owner\\n' >"$dir/session"
""",
        )
        self.add_launcher(
            "reviewer",
            """
dir=$1
task=$(basename "$(dirname "$dir")")
if [ "$task" = "t1" ]; then
    printf 'reviewer crashed\\n' >&2
    exit 1
fi
printf 'OK\\n' >"$dir/report.md"
printf 'sess-rev\\n' >"$dir/session"
""",
            role="review",
        )

        proc = self.run_batch("owner+reviewer:2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.splitlines(),
            [
                f"- t1 (owner+reviewer): UNREVIEWED, see {self.job}/t1/review-1",
                f"- t2 (owner+reviewer): DONE after review 1, see {self.job}/t2/report.md",
            ],
        )

    def test_failing_owner_without_retry_closes_slot_and_does_not_return_task(self) -> None:
        self.add_task("t1", "Original brief for t1.\n")
        self.add_task("t2", "Original brief for t2.\n")
        self.add_task("hold", "Hold task for good slot.\n", owner="good")

        self.add_launcher(
            "bad",
            f"""
dir=$1
printf '%s\\n' "$(basename "$dir")" >>"{self.job}/bad-calls.log"
exit 1
""",
        )
        self.add_launcher(
            "good",
            f"""
dir=$1
name=$(basename "$dir")
if [ "$name" = "hold" ]; then
    i=0
    while ! grep -q 'slot closed' "{self.job}/board.md" 2>/dev/null && [ "$i" -lt 200 ]; do
        sleep 0.01
        i=$((i + 1))
    done
fi
printf 'good finished %s\\n' "$name" >"$dir/report.md"
printf 'sess-good\\n' >"$dir/session"
""",
        )

        proc = self.run_batch("bad:2", "good:3")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()

        bad_calls = (self.job / "bad-calls.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(bad_calls, ["t1"], "failing owner slot should close after first failure")
        self.assertIn(f"- t1 (bad): FAILED, slot closed, see {self.job}/t1", lines)
        self.assertIn(f"- hold (good): DONE, see {self.job}/hold/report.md", lines)
        self.assertIn(f"- t2 (good): DONE, see {self.job}/t2/report.md", lines)
        self.assertFalse(any("t1-retry" in line for line in lines))
        self.assertFalse((self.job / "t1-retry").exists())
        self.assertFalse((self.job / "todo" / "t1-retry.md").exists())

    def test_failing_owner_with_retry_returns_task_once_and_another_slot_finishes_it(self) -> None:
        with self.subTest("returned task is picked up and finished by another slot"):
            job = self.make_job()
            self.add_task("t1", "Original brief for t1.\n", job=job)
            self.add_task("t2", "Original brief for t2.\n", job=job)
            self.add_task("hold", "Hold task for good slot.\n", owner="good", job=job)

            self.add_launcher(
                "bad",
                f"""
dir=$1
printf '%s\\n' "$(basename "$dir")" >>"{job}/bad-calls.log"
exit 1
""",
                job=job,
            )
            self.add_launcher(
                "good",
                f"""
dir=$1
name=$(basename "$dir")
if [ "$name" = "hold" ]; then
    i=0
    while [ ! -e "{job}/todo/t1-retry.md" ] && [ "$i" -lt 200 ]; do
        sleep 0.01
        i=$((i + 1))
    done
fi
printf 'good finished %s\\n' "$name" >"$dir/report.md"
printf 'sess-good\\n' >"$dir/session"
""",
                job=job,
            )

            proc = self.run_batch(raw_args=["-r", str(job), "bad:2", "good:3"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.splitlines()

            bad_calls = (job / "bad-calls.log").read_text(encoding="utf-8").splitlines()
            self.assertEqual(bad_calls, ["t1"], "failing owner slot should close after first failure")
            self.assertIn(f"- t1 (bad): FAILED, slot closed, see {job}/t1", lines)
            self.assertIn(f"- hold (good): DONE, see {job}/hold/report.md", lines)
            self.assertIn(f"- t1-retry (good): DONE, see {job}/t1-retry/report.md", lines)
            self.assertIn(f"- t2 (good): DONE, see {job}/t2/report.md", lines)
            self.assertFalse(any("not started" in line for line in lines))
            self.assertEqual(
                (job / "t1-retry" / "brief.md").read_text(encoding="utf-8"),
                "Original brief for t1.\n",
            )

        with self.subTest("retried task does not return a second time"):
            job = self.make_job()
            self.add_task("t1", "Original brief for t1.\n", job=job)
            self.add_task("hold", "Hold task for bad2 slot.\n", owner="bad2", job=job)

            self.add_launcher("bad1", "exit 1\n", job=job)
            self.add_launcher(
                "bad2",
                f"""
dir=$1
name=$(basename "$dir")
if [ "$name" = "hold" ]; then
    i=0
    while [ ! -e "{job}/todo/t1-retry.md" ] && [ "$i" -lt 200 ]; do
        sleep 0.01
        i=$((i + 1))
    done
    printf 'hold done\\n' >"$dir/report.md"
    printf 'sess-bad2\\n' >"$dir/session"
    exit 0
fi
exit 1
""",
                job=job,
            )

            proc = self.run_batch(raw_args=["-r", str(job), "bad1:2", "bad2:2"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.splitlines()
            self.assertIn(f"- t1 (bad1): FAILED, slot closed, see {job}/t1", lines)
            self.assertIn(f"- hold (bad2): DONE, see {job}/hold/report.md", lines)
            self.assertIn(f"- t1-retry (bad2): FAILED, slot closed, see {job}/t1-retry", lines)
            self.assertFalse(any("not started" in line for line in lines))
            self.assertEqual(list((job / "todo").rglob("*.md")), [])

    def test_retry_returns_account_scoped_task_to_its_own_queue(self) -> None:
        with self.subTest("other account never sees returned account-only brief"):
            job = self.make_job()
            self.add_task("secret", "Alpha-only brief.\n", owner="alpha", job=job)
            self.add_task("hold", "Hold beta until alpha fails.\n", owner="beta", job=job)

            self.add_launcher("alpha", "exit 1\n", job=job)
            self.add_launcher(
                "beta",
                f"""
dir=$1
name=$(basename "$dir")
if [ "$name" = "hold" ]; then
    i=0
    while [ ! -e "{job}/todo/alpha/secret-retry.md" ] && [ "$i" -lt 200 ]; do
        sleep 0.01
        i=$((i + 1))
    done
fi
printf 'beta finished %s\\n' "$name" >"$dir/report.md"
printf 'sess-beta\\n' >"$dir/session"
""",
                job=job,
            )

            proc = self.run_batch(raw_args=["-r", str(job), "alpha:1", "beta:2"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.splitlines()
            retry_path = job / "todo" / "alpha" / "secret-retry.md"
            self.assertTrue(retry_path.exists())
            self.assertEqual(retry_path.read_text(encoding="utf-8"), "Alpha-only brief.\n")
            self.assertFalse((job / "todo" / "secret-retry.md").exists())
            self.assertFalse((job / "secret-retry").exists())
            self.assertIn(f"- secret (alpha): FAILED, slot closed, see {job}/secret", lines)
            self.assertIn(f"- hold (beta): DONE, see {job}/hold/report.md", lines)
            self.assertIn(f"- not started: {retry_path}", lines)

        with self.subTest("second slot for same account picks up returned account-only brief"):
            job = self.make_job()
            self.add_task("a-hold", "Hold second alpha slot.\n", owner="alpha", job=job)
            self.add_task("z-task", "Alpha-only brief.\n", owner="alpha", job=job)

            self.add_launcher(
                "alpha",
                f"""
dir=$1
name=$(basename "$dir")
if [ "$name" = "z-task" ]; then
    exit 1
fi
if [ "$name" = "a-hold" ]; then
    i=0
    while [ ! -e "{job}/todo/alpha/z-task-retry.md" ] && [ "$i" -lt 200 ]; do
        sleep 0.01
        i=$((i + 1))
    done
fi
printf 'alpha finished %s\\n' "$name" >"$dir/report.md"
printf 'sess-alpha\\n' >"$dir/session"
""",
                job=job,
            )

            proc = self.run_batch(raw_args=["-r", str(job), "alpha:2", "alpha:2"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.splitlines()
            self.assertIn(f"- z-task (alpha): FAILED, slot closed, see {job}/z-task", lines)
            self.assertIn(f"- a-hold (alpha): DONE, see {job}/a-hold/report.md", lines)
            self.assertIn(f"- z-task-retry (alpha): DONE, see {job}/z-task-retry/report.md", lines)
            self.assertEqual(
                (job / "z-task-retry" / "brief.md").read_text(encoding="utf-8"),
                "Alpha-only brief.\n",
            )

        with self.subTest("owner failing on fix resume closes slot and returns task to origin queue"):
            job = self.make_job()
            self.add_task("t1", "Alpha-only brief.\n", owner="alpha", job=job)
            t2 = self.add_task("t2", "Second task.\n", owner="alpha", job=job)
            self.add_launcher(
                "alpha",
                """
dir=$1
session=${2-}
if [ -n "$session" ]; then
    exit 1
fi
printf 'Initial draft.\\n' >"$dir/report.md"
printf 'sess-alpha\\n' >"$dir/session"
""",
                role="run",
                job=job,
            )
            self.add_launcher(
                "reviewer",
                """
printf 'Finding 1: fix needed.\\n' >"$1/report.md"
""",
                role="review",
                job=job,
            )

            proc = self.run_batch(raw_args=["-r", str(job), "alpha+reviewer:2"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            retry_path = job / "todo" / "alpha" / "t1-retry.md"
            self.assertTrue(retry_path.exists())
            self.assertEqual(retry_path.read_text(encoding="utf-8"), "Alpha-only brief.\n")
            self.assertFalse((job / "todo" / "t1-retry.md").exists())
            self.assertFalse((job / "t1-retry").exists())
            self.assertFalse((job / "t2").exists())
            lines = proc.stdout.splitlines()
            self.assertIn(f"- t1 (alpha+reviewer): FAILED, slot closed, see {job}/t1/fix-1", lines)
            self.assertIn(f"- not started: {retry_path}", lines)
            self.assertIn(f"- not started: {t2}", lines)

    def test_retry_never_overwrites_existing_retry_file(self) -> None:
        with self.subTest("existing queued t1-retry.md in shared queue is not overwritten"):
            job = self.make_job()
            self.add_task("t1", "Original t1 brief.\n", job=job)
            self.add_launcher(
                "bad",
                f"""
printf 'Different queued retry brief.\\n' >"{job}/todo/t1-retry.md"
exit 1
""",
                job=job,
            )

            proc = self.run_batch(raw_args=["-r", str(job), "bad:1"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            retry_path = job / "todo" / "t1-retry.md"
            self.assertEqual(
                retry_path.read_text(encoding="utf-8"),
                "Different queued retry brief.\n",
            )
            self.assertIn(f"- t1 (bad): FAILED, slot closed, see {job}/t1", proc.stdout.splitlines())
            self.assertIn(f"- not started: {retry_path}", proc.stdout.splitlines())

        with self.subTest("existing queued t1-retry.md in account queue is not overwritten"):
            job = self.make_job()
            self.add_task("t1", "Original t1 brief.\n", owner="bad", job=job)
            self.add_launcher(
                "bad",
                f"""
printf 'Different account retry brief.\\n' >"{job}/todo/bad/t1-retry.md"
exit 1
""",
                job=job,
            )

            proc = self.run_batch(raw_args=["-r", str(job), "bad:1"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            retry_path = job / "todo" / "bad" / "t1-retry.md"
            self.assertEqual(
                retry_path.read_text(encoding="utf-8"),
                "Different account retry brief.\n",
            )
            self.assertIn(f"- not started: {retry_path}", proc.stdout.splitlines())

    def test_empty_report_counts_as_failure(self) -> None:
        with self.subTest("empty owner report fails and closes slot"):
            job = self.make_job()
            self.add_task("t1", job=job)
            t2 = self.add_task("t2", job=job)
            self.add_launcher(
                "owner",
                """
dir=$1
: >"$dir/report.md"
printf 'sess-owner\\n' >"$dir/session"
""",
                job=job,
            )

            proc = self.run_batch("owner:2", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [
                    f"- t1 (owner): FAILED, slot closed, see {job}/t1",
                    f"- not started: {t2}",
                ],
            )

        with self.subTest("empty reviewer report gives UNREVIEWED and slot continues"):
            job = self.make_job()
            self.add_task("t1", job=job)
            self.add_task("t2", job=job)
            self.add_launcher(
                "owner",
                """
dir=$1
printf 'owner output\\n' >"$dir/report.md"
printf 'sess-owner\\n' >"$dir/session"
""",
                job=job,
            )
            self.add_launcher(
                "reviewer",
                """
dir=$1
task=$(basename "$(dirname "$dir")")
if [ "$task" = "t1" ]; then
    : >"$dir/report.md"
else
    printf 'OK\\n' >"$dir/report.md"
fi
printf 'sess-rev\\n' >"$dir/session"
""",
                role="review",
                job=job,
            )

            proc = self.run_batch("owner+reviewer:2", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [
                    f"- t1 (owner+reviewer): UNREVIEWED, see {job}/t1/review-1",
                    f"- t2 (owner+reviewer): DONE after review 1, see {job}/t2/report.md",
                ],
            )

    def test_wrong_arguments_and_missing_launcher_exit_2(self) -> None:
        self.add_launcher("owner", "printf 'ok\\n' >\"$1/report.md\"\n", role="run")
        self.add_launcher("revonly", "printf 'OK\\n' >\"$1/report.md\"\n", role="review")
        self.add_launcher("nonexec", "printf 'ok\\n' >\"$1/report.md\"\n", role="run", executable=False)
        self.add_launcher("nonexecrev", "printf 'OK\\n' >\"$1/report.md\"\n", role="review", executable=False)
        # Account with only run-<account> cannot be used as reviewer.
        self.add_launcher("owneronly", "printf 'ok\\n' >\"$1/report.md\"\n", role="run")
        (self.job / "run-dirowner").mkdir()
        (self.job / "review-dirrev").mkdir()

        bad_cases = [
            ("no args", [], "usage:"),
            ("missing slot spec", [str(self.job)], "usage:"),
            ("retry flag with missing slot spec", ["-r", str(self.job)], "usage:"),
            ("nonexistent job dir", [str(self.job / "does-not-exist"), "owner:1"], ""),
            ("slot missing colon", [str(self.job), "owner"], "usage:"),
            ("non-numeric cap", [str(self.job), "owner:abc"], "usage:"),
            ("negative cap", [str(self.job), "owner:-1"], "usage:"),
            ("empty cap", [str(self.job), "owner:"], "usage:"),
            ("missing owner launcher", [str(self.job), "missing:1"], f"missing launcher: {self.job}/run-missing"),
            (
                "reviewer-only launcher used as owner",
                [str(self.job), "revonly:1"],
                f"missing launcher: {self.job}/run-revonly",
            ),
            (
                "missing reviewer launcher",
                [str(self.job), "owner+missing:1"],
                f"missing launcher: {self.job}/review-missing",
            ),
            (
                "owner-only launcher used as reviewer",
                [str(self.job), "owner+owneronly:1"],
                f"missing launcher: {self.job}/review-owneronly",
            ),
            (
                "non-executable owner launcher",
                [str(self.job), "nonexec:1"],
                f"missing launcher: {self.job}/run-nonexec",
            ),
            (
                "non-executable reviewer launcher",
                [str(self.job), "owner+nonexecrev:1"],
                f"missing launcher: {self.job}/review-nonexecrev",
            ),
            (
                "directory as owner launcher",
                [str(self.job), "dirowner:1"],
                f"missing launcher: {self.job}/run-dirowner",
            ),
            (
                "directory as reviewer launcher",
                [str(self.job), "owner+dirrev:1"],
                f"missing launcher: {self.job}/review-dirrev",
            ),
        ]

        for label, raw_args, expected_err in bad_cases:
            with self.subTest(label):
                proc = self.run_batch(raw_args=raw_args)
                self.assertEqual(proc.returncode, 2, f"{label}: stderr={proc.stderr!r}")
                if expected_err:
                    self.assertIn(expected_err, proc.stderr)

    def test_malformed_slot_spec_exits_2(self) -> None:
        self.add_launcher("owner", "printf 'ok\\n' >\"$1/report.md\"\n", role="run")
        self.add_launcher("reviewer", "printf 'OK\\n' >\"$1/report.md\"\n", role="review")

        for spec in (":1", "+reviewer:1", "owner+:1", "owner+reviewer+reviewer:1", "owner:0"):
            proc = self.run_batch(spec)
            self.assertEqual(proc.returncode, 2, f"{spec}: stdout={proc.stdout!r} stderr={proc.stderr!r}")

    def test_executable_diff_reaches_reviewer_brief(self) -> None:
        with self.subTest("executable diff output is included under Changes"):
            job = self.make_job()
            self.add_task("t1", "Update config.\n", job=job)
            self.add_launcher(
                "owner",
                """
dir=$1
printf 'Updated config.\\n' >"$dir/report.md"
printf 'sess-owner\\n' >"$dir/session"
""",
                job=job,
            )
            self.add_launcher(
                "reviewer",
                f"""
dir=$1
printf '%s\\n' "$dir" >>"{job}/reviewer-called.log"
printf 'OK\\n' >"$dir/report.md"
printf 'sess-rev\\n' >"$dir/session"
""",
                role="review",
                job=job,
            )
            self.add_diff(
                """
printf 'diff-for:%s\\n+added line\\n' "$1"
""",
                executable=True,
                job=job,
            )

            proc = self.run_batch("owner+reviewer:1", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [f"- t1 (owner+reviewer): DONE after review 1, see {job}/t1/report.md"],
            )
            self.assertEqual(
                (job / "reviewer-called.log").read_text(encoding="utf-8").splitlines(),
                [f"{job}/t1/review-1"],
            )
            review_brief = (job / "t1" / "review-1" / "brief.md").read_text(encoding="utf-8")
            self.assertIn("# Changes", review_brief)
            self.assertIn(f"diff-for:{job}/t1", review_brief)
            self.assertIn("+added line", review_brief)

        with self.subTest("non-executable diff is ignored"):
            job = self.make_job()
            self.add_task("t1", "Update config.\n", job=job)
            self.add_launcher(
                "owner",
                """
dir=$1
printf 'Updated config.\\n' >"$dir/report.md"
printf 'sess-owner\\n' >"$dir/session"
""",
                job=job,
            )
            self.add_launcher(
                "reviewer",
                f"""
dir=$1
printf '%s\\n' "$dir" >>"{job}/reviewer-called.log"
printf 'OK\\n' >"$dir/report.md"
printf 'sess-rev\\n' >"$dir/session"
""",
                role="review",
                job=job,
            )
            self.add_diff(
                """
printf 'should-not-run\\n'
""",
                executable=False,
                job=job,
            )

            proc = self.run_batch("owner+reviewer:1", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [f"- t1 (owner+reviewer): DONE after review 1, see {job}/t1/report.md"],
            )
            self.assertEqual(
                (job / "reviewer-called.log").read_text(encoding="utf-8").splitlines(),
                [f"{job}/t1/review-1"],
            )
            review_brief = (job / "t1" / "review-1" / "brief.md").read_text(encoding="utf-8")
            self.assertNotIn("# Changes", review_brief)
            self.assertNotIn("should-not-run", review_brief)

    def test_failing_diff_gives_unreviewed_without_starting_reviewer(self) -> None:
        self.add_task("t1", "First task.\n")
        self.add_task("t2", "Second task.\n")
        self.add_launcher(
            "owner",
            """
dir=$1
printf 'Done %s\\n' "$(basename "$dir")" >"$dir/report.md"
printf 'sess-owner\\n' >"$dir/session"
""",
        )
        self.add_launcher(
            "reviewer",
            f"""
dir=$1
printf '%s\\n' "$(basename "$(dirname "$dir")")" >>"{self.job}/reviewer-called.log"
printf 'OK\\n' >"$dir/report.md"
""",
            role="review",
        )
        self.add_diff(
            """
if [ "$(basename "$1")" = "t1" ]; then
    printf 'diff failed for t1\\n' >&2
    exit 1
fi
printf '+ok diff\\n'
""",
        )

        proc = self.run_batch("owner+reviewer:2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.splitlines(),
            [
                f"- t1 (owner+reviewer): UNREVIEWED, see {self.job}/t1/review-1",
                f"- t2 (owner+reviewer): DONE after review 1, see {self.job}/t2/report.md",
            ],
        )
        self.assertEqual(
            (self.job / "reviewer-called.log").read_text(encoding="utf-8").splitlines(),
            ["t2"],
        )

    def test_result_reporting_with_unwritable_board_and_killed_slot(self) -> None:
        with self.subTest("unwritable board is harmless and exits 0"):
            job = self.make_job()
            self.add_task("t1", job=job)
            t2 = self.add_task("t2", job=job)
            self.add_launcher(
                "owner",
                """
printf 'Completed t1.\\n' >"$1/report.md"
printf 'sess-owner\\n' >"$1/session"
""",
                job=job,
            )
            # A directory at board.md refuses appends even when running as root.
            (job / "board.md").mkdir()

            proc = self.run_batch("owner:1", job=job)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [
                    f"- t1 (owner): DONE, see {job}/t1/report.md",
                    f"- not started: {t2}",
                ],
            )

        with self.subTest("killed slot prints NO RESULT and exits 1"):
            job = self.make_job()
            self.add_task("t1", owner="doomed", job=job)
            self.add_task("t2", owner="good", job=job)
            self.add_launcher(
                "doomed",
                """
kill -KILL "$PPID"
""",
                job=job,
            )
            self.add_launcher(
                "good",
                """
printf 'Completed t2.\\n' >"$1/report.md"
printf 'sess-good\\n' >"$1/session"
""",
                job=job,
            )

            proc = self.run_batch("doomed:1", "good:1", job=job)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            lines = proc.stdout.splitlines()
            self.assertIn(f"- t2 (good): DONE, see {job}/t2/report.md", lines)
            self.assertIn(f"- t1: NO RESULT, inspect {job}/t1", lines)

        with self.subTest("similarly prefixed task name does not hide missing result"):
            job = self.make_job()
            self.add_task("a", owner="doomed", job=job)
            self.add_task("a (b", owner="good", job=job)
            self.add_launcher("doomed", 'kill -KILL "$PPID"\n', job=job)
            self.add_launcher(
                "good",
                """
printf 'Completed a (b.\\n' >"$1/report.md"
printf 'sess-good\\n' >"$1/session"
""",
                job=job,
            )

            proc = self.run_batch("doomed:1", "good:1", job=job)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            lines = proc.stdout.splitlines()
            self.assertIn(f"- a (b (good): DONE, see {job}/a (b/report.md", lines)
            self.assertIn(f"- a: NO RESULT, inspect {job}/a", lines)

    def test_term_stops_workers_and_children_prints_summary_and_exits_130(self) -> None:
        self.add_task("t1", "Long task.\n")
        t2 = self.add_task("t2", "Queued task.\n")
        started = self.job / "started"
        leaked = self.job / "leaked.txt"

        self.add_launcher(
            "owner",
            f"""
(printf 'ready\\n' >"{started}"; sleep 2; printf 'leaked\\n' >"{leaked}") &
sleep 10
""",
        )

        proc = subprocess.Popen(
            [str(SCRIPT), str(self.job), "owner:2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            preexec_fn=_reset_signals,
        )
        try:
            self.wait_for_path(started)
            started_at = time.monotonic()
            proc.send_signal(signal.SIGTERM)
            stdout, stderr = proc.communicate(timeout=5)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

        self.assertEqual(proc.returncode, 130, stderr)
        self.assertEqual(
            stdout.splitlines(),
            [
                f"- t1: NO RESULT, inspect {self.job}/t1",
                f"- not started: {t2}",
            ],
        )
        remaining = (started_at + 2.3) - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        self.assertFalse(leaked.exists(), "child process survived SIGTERM and wrote file")

    def test_int_and_hup_stop_workers_and_exit_130(self) -> None:
        for sig in (signal.SIGINT, signal.SIGHUP):
            with self.subTest(sig.name):
                job = self.make_job()
                self.add_task("t1", job=job)
                started = job / "started"
                self.add_launcher(
                    "owner",
                    f"""
(printf 'ready\\n' >"{started}"; sleep 10) &
wait
""",
                    job=job,
                )

                proc = subprocess.Popen(
                    [str(SCRIPT), str(job), "owner:1"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    preexec_fn=_reset_signals,
                )
                try:
                    self.wait_for_path(started)
                    proc.send_signal(sig)
                    stdout, stderr = proc.communicate(timeout=5)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()

                self.assertEqual(proc.returncode, 130, stderr)
                self.assertEqual(
                    stdout.splitlines(),
                    [f"- t1: NO RESULT, inspect {job}/t1"],
                )

    def test_stubborn_child_is_killed_after_grace_period(self) -> None:
        self.add_task("t1", "Stubborn task.\n")
        started = self.job / "started"
        child_pid_file = self.job / "child.pid"
        leaked = self.job / "leaked.txt"

        self.add_launcher(
            "owner",
            f"""
sh -c 'trap "" TERM; printf "%s\\n" "$$" >"{child_pid_file}"; printf "ready\\n" >"{started}"; sleep 10; printf "leaked\\n" >"{leaked}"' &
wait
""",
        )

        proc = subprocess.Popen(
            [str(SCRIPT), str(self.job), "owner:1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            preexec_fn=_reset_signals,
        )
        try:
            self.wait_for_path(started)
            child_pid = int(child_pid_file.read_text(encoding="utf-8").strip())
            sent_at = time.monotonic()
            proc.send_signal(signal.SIGTERM)
            stdout, stderr = proc.communicate(timeout=8)
            elapsed = time.monotonic() - sent_at
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

        self.assertEqual(proc.returncode, 130, stderr)
        self.assertGreaterEqual(elapsed, 2.5)
        self.assertLess(elapsed, 6.0)
        self.assertEqual(stdout.splitlines(), [f"- t1: NO RESULT, inspect {self.job}/t1"])
        with self.assertRaises(ProcessLookupError):
            os.kill(child_pid, 0)
        self.assertFalse(leaked.exists())

    def test_launchers_receive_dev_null_as_stdin(self) -> None:
        self.add_task("t1")
        self.add_launcher(
            "owner",
            """
cat >"$1/stdin.txt"
printf 'owner done\\n' >"$1/report.md"
printf 'sess-owner\\n' >"$1/session"
""",
            role="run",
        )
        self.add_launcher(
            "reviewer",
            """
cat >"$1/stdin.txt"
printf 'OK\\n' >"$1/report.md"
""",
            role="review",
        )

        proc = self.run_batch("owner+reviewer:1", input_text="must not reach launchers\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.splitlines(),
            [f"- t1 (owner+reviewer): DONE after review 1, see {self.job}/t1/report.md"],
        )
        self.assertEqual((self.job / "t1" / "stdin.txt").read_text(encoding="utf-8"), "")
        self.assertEqual(
            (self.job / "t1" / "review-1" / "stdin.txt").read_text(encoding="utf-8"),
            "",
        )


if __name__ == "__main__":
    unittest.main()
