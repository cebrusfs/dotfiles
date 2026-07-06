#!/usr/bin/env python3
"""Sync managed Claude Desktop keys into the local claude_desktop_config.json."""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import difflib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any


def default_source() -> Path:
    return Path(__file__).resolve().parent / "desktop-config.json"


def default_target() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return xdg / "Claude" / "claude_desktop_config.json"


def load_json_object(path: Path, *, allow_missing: bool) -> dict[str, Any]:
    if not path.exists():
        if allow_missing:
            return {}
        raise SystemExit(f"config file does not exist: {path}")
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        if allow_missing:
            return {}
        raise SystemExit(f"config file is empty: {path}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"malformed JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"expected top-level JSON object in {path}")
    return data


def managed_matches(local: dict[str, Any], template: dict[str, Any]) -> bool:
    for key, expected in template.items():
        if key not in local:
            return False
        actual = local[key]
        if isinstance(expected, dict):
            if not isinstance(actual, dict) or not managed_matches(actual, expected):
                return False
        elif actual != expected:
            return False
    return True


def deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def format_json(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def write_atomic_with_backup(target: Path, text: str, backup: bool) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = 0o600
    if target.exists():
        mode = target.stat().st_mode & 0o777
        if backup:
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            backup_path = target.with_name(f"{target.name}.{stamp}.bak")
            shutil.copy2(target, backup_path)
            print(f"backup: {backup_path}")
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, target)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync managed Claude Desktop preferences into local claude_desktop_config.json."
    )
    parser.add_argument("--source", type=Path, default=default_source())
    parser.add_argument("--target", type=Path, default=default_target())
    parser.add_argument("--apply", action="store_true", help="write the synced config")
    parser.add_argument("--check", action="store_true", help="exit 1 if changes are needed")
    parser.add_argument("--no-backup", action="store_true", help="do not create a .bak file")
    parser.add_argument(
        "--if-present",
        action="store_true",
        help="skip cleanly when the target application directory does not exist",
    )
    args = parser.parse_args()

    source = args.source.expanduser()
    target = args.target.expanduser()

    template = load_json_object(source, allow_missing=False)
    if args.if_present and not target.parent.exists():
        print(f"Claude Desktop directory not found ({target.parent}); skipping.")
        return 0

    local = load_json_object(target, allow_missing=True)
    if target.exists() and managed_matches(local, template):
        print("Claude Desktop config is already in sync.")
        return 0

    merged = deep_merge(local, template)
    desired = format_json(merged)
    current = format_json(local) if target.exists() else ""

    diff = difflib.unified_diff(
        current.splitlines(keepends=True),
        desired.splitlines(keepends=True),
        fromfile=str(target),
        tofile=f"{target} (synced)",
    )
    sys.stdout.writelines(diff)

    if args.check:
        return 1
    if not args.apply:
        print("\ndry-run only; rerun with --apply to write.")
        return 0

    write_atomic_with_backup(target, desired, backup=not args.no_backup)
    print(f"synced: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
