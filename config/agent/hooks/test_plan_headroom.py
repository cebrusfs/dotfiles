#!/usr/bin/env python3
"""Unit tests for the shared non-blocking plan-headroom hook."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

_spec = importlib.util.spec_from_file_location(
    "plan_headroom",
    Path(__file__).with_name("plan-headroom.py"),
)
assert _spec and _spec.loader
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)

AGENT_DIR = Path(__file__).resolve().parents[1]
WEEK = 7 * 86400
HOUR = 3600


def make_plan(
    now: float,
    weekly_rem: float,
    window_left_frac: float = 0.5,
    *,
    fetched_at: float | None = None,
    short_rem: float | None = 100.0,
    short_resets_at: float | None = None,
    available: bool = True,
) -> dict:
    return {
        "fetched_at": now if fetched_at is None else fetched_at,
        "weekly": {
            "remaining_pct": weekly_rem,
            "resets_at": now + window_left_frac * WEEK,
            "window_secs": WEEK,
        },
        "short": (
            None
            if short_rem is None
            else {
                "remaining_pct": short_rem,
                "resets_at": short_resets_at,
                "window_secs": 5 * HOUR,
            }
        ),
        "available": available,
    }


def make_cache(now: float, plans: dict, *, fetched_at: float | None = None) -> dict:
    return {
        "version": 1,
        "fetched_at": now if fetched_at is None else fetched_at,
        "plans": plans,
    }


class ParsersTests(unittest.TestCase):
    def test_parse_claude_stream_ignores_stale_and_reads_limits(self) -> None:
        now = 1_800_000_000.0
        lines = [
            json.dumps(
                {
                    "type": "assistant",
                    "message": {
                        "content": [{"type": "text", "text": "Using cached last-known data"}]
                    },
                    "usage_report": {
                        "rate_limits": {
                            "limits": [
                                {"kind": "weekly_all", "percent": 99, "resets_at": "2027-01-01T00:00:00+00:00"}
                            ]
                        }
                    },
                }
            ),
            json.dumps(
                {
                    "type": "assistant",
                    "message": {"content": [{"type": "text", "text": "Current week: 63% used"}]},
                    "usage_report": {
                        "rate_limits": {
                            "limits": [
                                {"kind": "session", "percent": 12, "resets_at": None},
                                {
                                    "kind": "weekly_all",
                                    "percent": 63,
                                    "resets_at": "2026-12-27T11:00:00+00:00",
                                },
                            ]
                        }
                    },
                }
            ),
        ]
        parsed = mod.parse_claude_stream("\n".join(lines), now)
        assert parsed is not None
        self.assertEqual(parsed["weekly"]["remaining_pct"], 37.0)
        self.assertEqual(parsed["short"]["remaining_pct"], 88.0)
        self.assertTrue(parsed["available"])
        self.assertIsNotNone(parsed["weekly"]["resets_at"])

    def test_parse_codex_rate_limits_prefers_bucket_and_drops_pii(self) -> None:
        now = 1_800_000_000.0
        res = {
            "ordinaryUsageAllowed": False,
            "rateLimits": {
                "primary": {"usedPercent": 50, "windowDurationMins": 10080, "resetsAt": now + WEEK}
            },
            "rateLimitsByLimitId": {
                "codex": {
                    "primary": {
                        "usedPercent": 100,
                        "windowDurationMins": 10080,
                        "resetsAt": now + 2 * 86400,
                    },
                    "secondary": {
                        "usedPercent": 20,
                        "windowDurationMins": 300,
                        "resetsAt": now + 3 * HOUR,
                    },
                }
            },
        }
        parsed = mod.parse_codex_rate_limits(res, now)
        assert parsed is not None
        self.assertEqual(parsed["weekly"]["remaining_pct"], 0.0)
        self.assertEqual(parsed["short"]["remaining_pct"], 80.0)
        self.assertFalse(parsed["available"])

        fallback = mod.parse_codex_rate_limits(
            {
                "rateLimits": {
                    "primary": {
                        "usedPercent": 30,
                        "windowDurationMins": 10080,
                        "resetsAt": now + 4 * 86400,
                    }
                }
            },
            now,
        )
        assert fallback is not None
        self.assertEqual(fallback["weekly"]["remaining_pct"], 70.0)
        self.assertTrue(fallback["available"])

    def test_parse_agy_usage_extracts_both_groups(self) -> None:
        now = 1_800_000_000.0
        stdout = json.dumps(
            {
                "status": "SUCCESS",
                "command": {
                    "data": {
                        "groups": [
                            {
                                "name": "Gemini Models",
                                "buckets": [
                                    {
                                        "window": "weekly",
                                        "remaining_fraction": 0.413,
                                        "reset_time": "2026-12-25T17:26:19Z",
                                    },
                                    {
                                        "window": "5h",
                                        "remaining_fraction": 0.987,
                                        "reset_time": "2026-12-24T14:11:19Z",
                                    },
                                ],
                            },
                            {
                                "name": "Claude and GPT models",
                                "buckets": [
                                    {
                                        "window": "weekly",
                                        "remaining_fraction": 0.566,
                                        "reset_time": "2026-12-28T23:13:47Z",
                                    }
                                ],
                            },
                        ]
                    }
                },
            }
        )
        parsed = mod.parse_agy_usage(stdout, now)
        self.assertEqual(set(parsed.keys()), {"agy-gemini", "agy-3p"})
        self.assertAlmostEqual(parsed["agy-gemini"]["weekly"]["remaining_pct"], 41.3)
        self.assertAlmostEqual(parsed["agy-gemini"]["short"]["remaining_pct"], 98.7)
        self.assertAlmostEqual(parsed["agy-3p"]["weekly"]["remaining_pct"], 56.6)
        self.assertTrue(parsed["agy-gemini"]["available"])


class QuotaEvaluationTests(unittest.TestCase):
    NOW = 1_800_000_000.0

    def evaluate(self, plans: dict, lead: str) -> tuple[str, bool]:
        result = mod.evaluate_cache(
            make_cache(self.NOW, plans), lead, self.NOW, max_stale=3600
        )
        assert result is not None
        line, cued, _ = result
        self.assertEqual(cued, line.endswith(" " + mod.UNEVEN_CUE))
        self.assertEqual(cued, "Quota use" in line)
        return line, cued

    def plan(self, rem: float, **kwargs) -> dict:
        return make_plan(self.NOW, rem, 0.5, **kwargs)

    def test_line_format(self) -> None:
        now = self.NOW
        claude = self.plan(54.0)
        claude["weekly"]["resets_at"] = now + 22 * HOUR
        gemini = self.plan(98.0, short_rem=98.0)
        gemini["weekly"]["resets_at"] = now + 6 * 86400
        third = self.plan(40.0, short_rem=None)
        third["weekly"]["resets_at"] = None
        codex = self.plan(0.0, available=False)
        codex["weekly"]["resets_at"] = now + 3 * HOUR
        cache = make_cache(
            now - 180,
            {"claude": claude, "agy-gemini": gemini, "agy-3p": third, "codex": codex},
        )
        result = mod.evaluate_cache(cache, "claude", now, max_stale=3600)
        assert result is not None
        self.assertEqual(
            result[0],
            "Quota (3m ago): claude [lead] 54% left, resets in 22h, 5h 100% | "
            "agy-gemini 98% left, resets in 6d, 5h 98% | agy-3p 40% left | "
            "codex exhausted, resets in 3h.",
        )

    def test_reset_time_units(self) -> None:
        cases = (
            (1, "<1h"),
            (HOUR - 1, "<1h"),
            (HOUR, "1h"),
            (47 * HOUR, "47h"),
            (48 * HOUR, "2d"),
        )
        for secs, expected in cases:
            with self.subTest(secs=secs):
                entry = self.plan(50.0, short_rem=None)
                entry["weekly"]["resets_at"] = self.NOW + secs
                line, _ = self.evaluate({"claude": entry}, "claude")
                self.assertEqual(
                    line, f"Quota (<1m ago): claude [lead] 50% left, resets in {expected}."
                )

    def test_past_reset(self) -> None:
        line, cued = self.evaluate(
            {"codex": make_plan(self.NOW, 50.0, -0.1)}, "codex"
        )
        self.assertEqual(line, "Quota (<1m ago): codex [lead] just reset.")
        self.assertFalse(cued)

    def test_cue_rule(self) -> None:
        # Window left is 50%, so headroom is the remaining percentage minus 50.
        cases = (
            ("negative_lead", 40.0, 40.0, True),
            ("other_far_ahead", 55.0, 55.0 + mod.OFFLOAD_DELTA_PT, True),
            ("balanced", 55.0, 54.0 + mod.OFFLOAD_DELTA_PT, False),
            ("lead_far_ahead", 90.0, 55.0, False),
        )
        for name, lead_rem, other_rem, expected in cases:
            with self.subTest(case=name):
                _, cued = self.evaluate(
                    {"claude": self.plan(lead_rem), "codex": self.plan(other_rem)},
                    "claude",
                )
                self.assertEqual(cued, expected)

    def test_no_cue_without_another_available_plan(self) -> None:
        others = (
            ("missing", None),
            ("exhausted", self.plan(0.0, available=False)),
            ("unavailable", self.plan(90.0, available=False)),
            ("short_exhausted", self.plan(90.0, short_rem=0.0)),
            ("stale", self.plan(90.0, fetched_at=self.NOW - 4000)),
        )
        for name, other in others:
            with self.subTest(case=name):
                plans = {"claude": self.plan(10.0)}
                if other is not None:
                    plans["codex"] = other
                _, cued = self.evaluate(plans, "claude")
                self.assertFalse(cued)

    def test_swapping_two_plans_mirrors_the_result_for_each_lead(self) -> None:
        for lead, lead_key in mod.LEAD_TO_PLAN.items():
            for other in mod.PLAN_ORDER:
                if other == lead_key:
                    continue
                other_lead = next(
                    (name for name, key in mod.LEAD_TO_PLAN.items() if key == other),
                    other,
                )
                for lead_rem, other_rem in ((40.0, 70.0), (55.0, 75.0), (90.0, 55.0)):
                    with self.subTest(lead=lead, other=other, rem=(lead_rem, other_rem)):
                        _, cued = self.evaluate(
                            {lead_key: self.plan(lead_rem), other: self.plan(other_rem)},
                            lead,
                        )
                        _, mirrored = self.evaluate(
                            {lead_key: self.plan(other_rem), other: self.plan(lead_rem)},
                            other_lead,
                        )
                        self.assertEqual(cued, mirrored)
                        self.assertEqual(cued, lead_rem < other_rem)


class HookFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "plan-headroom"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cold_fresh_stale_and_expired_cache_paths(self) -> None:
        now = 1_800_000_000.0
        with mock.patch.object(mod, "_spawn_refresh") as spawn:
            # Cold cache: silent + refresh triggered.
            self.assertIsNone(
                mod.handle_hook({"session_id": "s1"}, "claude", base_dir=self.root, now=now)
            )
            self.assertEqual(spawn.call_count, 1)

            # Fresh cache: emits JSON + no refresh.
            cache_path = self.root / "cache.json"
            cache = make_cache(
                now - 60,
                {
                    "claude": make_plan(now, 60.0, 0.5, fetched_at=now - 60),
                    "agy-gemini": make_plan(now, 85.0, 0.5, fetched_at=now - 60),
                },
            )
            mod._atomic_write_json(cache_path, cache)
            spawn.reset_mock()
            verdict = mod.handle_hook(
                {"session_id": "s1"}, "claude", base_dir=self.root, now=now
            )
            assert verdict is not None
            self.assertEqual(
                verdict["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit"
            )
            self.assertIn("Quota (1m ago):", verdict["hookSpecificOutput"]["additionalContext"])
            spawn.assert_not_called()

            # Stale within max_stale: emits on new session + triggers refresh.
            stale_cache = make_cache(
                now - 1000,
                {
                    "claude": make_plan(now, 60.0, 0.5, fetched_at=now - 1000),
                    "agy-gemini": make_plan(now, 85.0, 0.5, fetched_at=now - 1000),
                },
            )
            mod._atomic_write_json(cache_path, stale_cache)
            verdict_stale = mod.handle_hook(
                {"session_id": "s2"}, "claude", base_dir=self.root, now=now
            )
            assert verdict_stale is not None
            self.assertEqual(spawn.call_count, 1)

            # Expired beyond max_stale: silent + triggers refresh.
            spawn.reset_mock()
            old_cache = make_cache(
                now - 20000,
                {"claude": make_plan(now, 60.0, 0.5, fetched_at=now - 20000)},
            )
            mod._atomic_write_json(cache_path, old_cache)
            self.assertIsNone(
                mod.handle_hook({"session_id": "s3"}, "claude", base_dir=self.root, now=now)
            )
            self.assertEqual(spawn.call_count, 1)

    def test_per_session_throttle_rules(self) -> None:
        now = 1_800_000_000.0
        cache_path = self.root / "cache.json"
        mod._atomic_write_json(
            cache_path,
            make_cache(
                now,
                {
                    "claude": make_plan(now, 60.0, 0.5),
                    "codex": make_plan(now, 65.0, 0.5),
                },
            ),
        )
        with mock.patch.object(mod, "_spawn_refresh"):
            # Turn 1 emits.
            self.assertIsNotNone(
                mod.handle_hook({"session_id": "s1"}, "claude", base_dir=self.root, now=now)
            )
            # Immediate turn 2 is silent.
            self.assertIsNone(
                mod.handle_hook(
                    {"session_id": "s1"}, "claude", base_dir=self.root, now=now + 30
                )
            )
            # Offload flipping False -> True emits immediately.
            mod._atomic_write_json(
                cache_path,
                make_cache(
                    now + 60,
                    {
                        "claude": make_plan(now + 60, 58.0, 0.5),
                        "codex": make_plan(now + 60, 82.0, 0.5),
                    },
                ),
            )
            self.assertIsNotNone(
                mod.handle_hook(
                    {"session_id": "s1"}, "claude", base_dir=self.root, now=now + 60
                )
            )
            # Reinject after interval with newer cache.
            self.assertIsNone(
                mod.handle_hook(
                    {"session_id": "s1"}, "claude", base_dir=self.root, now=now + 100
                )
            )
            mod._atomic_write_json(
                cache_path,
                make_cache(
                    now + 1300,
                    {
                        "claude": make_plan(now + 1300, 55.0, 0.5),
                        "codex": make_plan(now + 1300, 80.0, 0.5),
                    },
                ),
            )
            self.assertIsNotNone(
                mod.handle_hook(
                    {"session_id": "s1"}, "claude", base_dir=self.root, now=now + 1300
                )
            )

    def test_worker_and_safe_mode_guards(self) -> None:
        now = 1_800_000_000.0
        mod._atomic_write_json(
            self.root / "cache.json",
            make_cache(now, {"claude": make_plan(now, 60.0, 0.5)}),
        )
        for var in ("AGENT_DELEGATE_WORKER", "CLAUDE_CODE_SAFE_MODE"):
            with self.subTest(env=var):
                with mock.patch.dict(os.environ, {var: "1"}), mock.patch.object(
                    mod, "_spawn_refresh"
                ) as spawn:
                    self.assertIsNone(
                        mod.handle_hook(
                            {"session_id": "s1"}, "claude", base_dir=self.root, now=now
                        )
                    )
                    spawn.assert_not_called()

    def test_refresh_writes_0600_cache_without_pii(self) -> None:
        now = 1_800_000_000.0
        with (
            mock.patch.object(
                mod, "_probe_claude", return_value={"claude": make_plan(now, 40.0, 0.5)}
            ),
            mock.patch.object(mod, "_probe_codex", return_value={}),
            mock.patch.object(
                mod,
                "_probe_agy",
                return_value={"agy-gemini": make_plan(now, 70.0, 0.5)},
            ),
        ):
            self.assertEqual(mod.refresh_cache(base_dir=self.root, now=now), 0)
        cache_path = self.root / "cache.json"
        self.assertTrue(cache_path.exists())
        mode = stat.S_IMODE(cache_path.stat().st_mode)
        self.assertEqual(mode, 0o600)
        raw = cache_path.read_text(encoding="utf-8")
        self.assertNotIn("@", raw)
        self.assertNotIn("account", raw.lower())
        loaded = json.loads(raw)
        self.assertEqual(set(loaded["plans"].keys()), {"claude", "agy-gemini"})


class AdapterRegistrationTests(unittest.TestCase):
    def test_all_three_hosts_register_plan_headroom_once(self) -> None:
        script = "plan-headroom.py"
        cases = (
            ("claude/settings.json", "UserPromptSubmit", f"$HOME/.agents/hooks/{script}", "claude"),
            ("codex/hooks.json", "UserPromptSubmit", f"$HOME/.agents/hooks/{script}", "codex"),
            (
                "antigravity/plugin/hooks.json",
                "PreInvocation",
                f"../../hooks/antigravity-hook.py pre-invocation {script}",
                "agy",
            ),
        )
        for rel_path, event_name, expected_path, lead in cases:
            with self.subTest(adapter=rel_path):
                config = json.loads((AGENT_DIR / rel_path).read_text(encoding="utf-8"))
                if "hooks" in config:
                    groups = config["hooks"].get(event_name, [])
                    commands = [
                        hook["command"]
                        for group in groups
                        for hook in group["hooks"]
                        if hook.get("type") == "command" and script in hook.get("command", "")
                    ]
                else:
                    commands = [
                        hook["command"]
                        for section in config.values()
                        for hook in section.get(event_name, [])
                        if hook.get("type") == "command" and script in hook.get("command", "")
                    ]
                self.assertEqual(len(commands), 1)
                self.assertIn(expected_path, commands[0])
                self.assertIn(f"--lead {lead}", commands[0])


if __name__ == "__main__":
    unittest.main()
