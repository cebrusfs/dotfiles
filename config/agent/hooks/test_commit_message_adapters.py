"""Check the dotfiles registrations separately from the portable validator."""

import json
import unittest
from pathlib import Path


AGENT_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = "validate-commit-message.py"


class AdapterTests(unittest.TestCase):
    def test_global_adapters_register_the_validator_once(self) -> None:
        direct = f"$HOME/.dotfiles/config/agent/hooks/{VALIDATOR}"
        bridge = f"../../hooks/antigravity-hook.py pre-tool-use {VALIDATOR}"
        adapters = (
            ("claude/settings.json", "Bash", direct),
            ("codex/hooks.json", "^Bash$", direct),
            ("antigravity/plugin/hooks.json", "run_command", bridge),
        )
        for path, matcher, expected in adapters:
            with self.subTest(adapter=path):
                config = json.loads((AGENT_DIR / path).read_text(encoding="utf-8"))
                # Antigravity groups events by plugin hook name.
                sections = [config["hooks"]] if "hooks" in config else config.values()
                registrations = [
                    (group.get("matcher"), hook["command"])
                    for section in sections
                    for group in section.get("PreToolUse", [])
                    for hook in group["hooks"]
                    if hook["type"] == "command" and VALIDATOR in hook["command"]
                ]
                self.assertEqual(len(registrations), 1)
                actual_matcher, command = registrations[0]
                self.assertEqual(actual_matcher, matcher)
                self.assertIn(expected, command)


if __name__ == "__main__":
    unittest.main()
