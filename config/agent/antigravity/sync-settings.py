#!/usr/bin/env python3
"""Union-merge portable Antigravity CLI permission rules into settings.json."""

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
    return Path(__file__).resolve().parent / "settings-baseline.json"


def default_target() -> Path:
    return Path.home() / ".gemini" / "antigravity-cli" / "settings.json"


def default_repo() -> Path:
    return Path(__file__).resolve().parents[3]


def default_platform() -> str:
    if sys.platform == "darwin":
        return "darwin"
    if sys.platform.startswith("linux"):
        return "linux"
    return sys.platform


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


def expand_entry(entry: str, *, home: str, repo: str) -> str:
    return entry.replace("<HOME>", home).replace("<REPO>", repo)


def expect_string_list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SystemExit(f"expected list of strings for {label}")
    return value


def resolve_rule_section(
    template: dict[str, Any],
    section: str,
    *,
    platform: str,
    home: str,
    repo: str,
) -> list[str]:
    raw_section = template.get(section, {})
    if not isinstance(raw_section, dict):
        raise SystemExit(f"expected JSON object for baseline section '{section}'")
    items: list[str] = []
    for bucket in ("common", platform):
        if bucket not in raw_section:
            continue
        entries = expect_string_list(raw_section[bucket], f"{section}.{bucket}")
        items.extend(expand_entry(entry, home=home, repo=repo) for entry in entries)
    return items


def resolve_retired_section(
    template: dict[str, Any],
    section: str,
    *,
    home: str,
    repo: str,
) -> set[str]:
    retire = template.get("retire", {})
    if not isinstance(retire, dict):
        raise SystemExit("expected JSON object for baseline section 'retire'")
    if section not in retire:
        return set()
    entries = expect_string_list(retire[section], f"retire.{section}")
    return {expand_entry(entry, home=home, repo=repo) for entry in entries}


def merge_rules(existing: list[str], additions: list[str], retired: set[str]) -> list[str]:
    merged: list[str] = []
    for item in existing:
        if item not in retired and item not in merged:
            merged.append(item)
    for item in additions:
        if item not in retired and item not in merged:
            merged.append(item)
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
        description="Union-merge portable Antigravity CLI permissions into settings.json."
    )
    parser.add_argument("--source", type=Path, default=default_source())
    parser.add_argument("--target", type=Path, default=default_target())
    parser.add_argument("--home", default=str(Path.home()))
    parser.add_argument("--repo", default=str(default_repo()))
    parser.add_argument("--platform", default=default_platform())
    parser.add_argument("--apply", action="store_true", help="write the synced settings")
    parser.add_argument("--check", action="store_true", help="exit 1 if changes are needed")
    parser.add_argument("--no-backup", action="store_true", help="do not create a .bak file")
    parser.add_argument(
        "--if-present",
        action="store_true",
        help="skip cleanly when neither the CLI settings dir nor agy binary is present",
    )
    args = parser.parse_args()

    source = args.source.expanduser()
    target = args.target.expanduser()
    home = args.home.rstrip("/")
    repo = args.repo.rstrip("/")

    template = load_json_object(source, allow_missing=False)
    if args.if_present and not target.parent.exists() and shutil.which("agy") is None:
        print(f"Antigravity CLI not found ({target.parent}); skipping.")
        return 0

    local = load_json_object(target, allow_missing=True)
    permissions = local.get("permissions", {})
    if not isinstance(permissions, dict):
        raise SystemExit(f"expected JSON object for permissions in {target}")

    merged = copy.deepcopy(local)
    merged_permissions = copy.deepcopy(permissions)
    changed = not target.exists()

    for section in ("deny", "allow"):
        if section in permissions and not isinstance(permissions[section], list):
            raise SystemExit(f"expected JSON array for permissions.{section} in {target}")
        existing = expect_string_list(permissions.get(section, []), f"permissions.{section}")
        additions = resolve_rule_section(
            template, section, platform=args.platform, home=home, repo=repo
        )
        retired = resolve_retired_section(template, section, home=home, repo=repo)
        result = merge_rules(existing, additions, retired)
        merged_permissions[section] = result
        if section not in permissions or permissions[section] != result:
            changed = True

    if not changed:
        print("Antigravity CLI settings are already in sync.")
        return 0

    merged["permissions"] = merged_permissions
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
