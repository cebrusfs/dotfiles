#!/usr/bin/env python3
"""Non-blocking, zero-token subscription headroom hook for Claude, Codex, and Antigravity.

Hook mode (`plan-headroom.py [--lead <claude|codex|agy>]`):
  Reads a JSON payload from stdin, reads the local cache (never blocks on network
  or subprocess probes), spawns a detached `--refresh` process when the cache is
  missing or stale, and emits a compact one-line `UserPromptSubmit`
  `additionalContext` note on the first turn of a session or when headroom
  changes meaningfully.

Refresh mode (`plan-headroom.py --refresh`):
  Holds a non-blocking lockfile, queries Claude (`--safe-mode -p /usage`),
  Codex (`app-server --stdio`), and Antigravity (`--no-server usage --json`)
  in parallel with zero model turns and zero token cost, and atomically updates
  `cache.json` without storing emails, account IDs, or raw CLI payloads.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time
from typing import Any

CACHE_VERSION = 1
DEFAULT_TTL_SECS = 900
DEFAULT_MAX_STALE_SECS = 10800
DEFAULT_REINJECT_SECS = 1200
PROBE_TIMEOUT_SECS = 20
SESSION_PRUNE_SECS = 7 * 86400
WEEK_SECS = 7 * 86400
SHORT_SECS = 5 * 3600
OFFLOAD_DELTA_PT = 20
WEEKLY_CHANGE_PT = 10

LEAD_TO_PLAN = {
    "claude": "claude",
    "codex": "codex",
    "agy": "agy-gemini",
}
PLAN_ORDER = ("claude", "agy-gemini", "agy-3p", "codex")
STALE_TEXT_RE = re.compile(r"last-known|cached|stale", re.IGNORECASE)


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value >= 0 else default


def state_dir() -> Path:
    base = os.environ.get("AGENT_HOOK_STATE_HOME", "").strip()
    if not base:
        xdg = os.environ.get("XDG_STATE_HOME", "").strip()
        if xdg:
            base = os.path.join(xdg, "agent-hooks")
        elif home := os.environ.get("HOME", "").strip():
            base = os.path.join(home, ".local", "state", "agent-hooks")
        else:
            base = os.path.join(os.environ.get("TMPDIR", "/tmp"), "agent-hooks")
    return Path(base) / "plan-headroom"


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    _ensure_private_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, separators=(",", ":"), sort_keys=True)
            fh.write("\n")
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _clamp_pct(value: float) -> float:
    return max(0.0, min(100.0, float(value)))


def _parse_iso_timestamp(value: Any) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _parse_unix_timestamp(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return _parse_iso_timestamp(value)


def _worker_env() -> dict[str, str]:
    env = dict(os.environ)
    env["AGENT_DELEGATE_WORKER"] = "1"
    env["DISABLE_TELEMETRY"] = "1"
    env["AGY_CLI_DISABLE_AUTO_UPDATE"] = "true"
    return env


def parse_claude_stream(stdout: str, now: float) -> dict[str, Any] | None:
    """Parse `claude -p '/usage' --output-format stream-json --verbose`."""
    weekly: dict[str, Any] | None = None
    short: dict[str, Any] | None = None

    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "assistant":
            continue
        content = (event.get("message") or {}).get("content") or []
        if isinstance(content, list) and any(
            isinstance(item, dict) and STALE_TEXT_RE.search(str(item.get("text") or ""))
            for item in content
        ):
            continue
        usage_report = event.get("usage_report")
        limits = (
            ((usage_report or {}).get("rate_limits") or {}).get("limits")
            if isinstance(usage_report, dict)
            else None
        )
        if not isinstance(limits, list):
            continue
        for entry in limits:
            if not isinstance(entry, dict):
                continue
            kind = entry.get("kind")
            percent = entry.get("percent")
            if not isinstance(percent, (int, float)) or isinstance(percent, bool):
                continue
            bucket = {
                "remaining_pct": round(_clamp_pct(100.0 - float(percent)), 1),
                "resets_at": _parse_iso_timestamp(entry.get("resets_at")),
                "window_secs": WEEK_SECS if kind == "weekly_all" else SHORT_SECS,
            }
            if kind == "weekly_all":
                weekly = bucket
            elif kind == "session":
                short = bucket
        if weekly is not None:
            break

    if weekly is None:
        return None
    available = weekly["remaining_pct"] > 0 and (
        short is None or short["remaining_pct"] > 0
    )
    return {
        "fetched_at": now,
        "weekly": weekly,
        "short": short,
        "available": available,
    }


def parse_codex_rate_limits(result: dict[str, Any], now: float) -> dict[str, Any] | None:
    """Parse Codex `account/rateLimits/read` result without retaining account PII."""
    if not isinstance(result, dict):
        return None
    by_id = result.get("rateLimitsByLimitId")
    bucket_group = None
    if isinstance(by_id, dict) and isinstance(by_id.get("codex"), dict):
        bucket_group = by_id["codex"]
    elif isinstance(result.get("rateLimits"), dict):
        bucket_group = result["rateLimits"]
    if not isinstance(bucket_group, dict):
        return None

    weekly: dict[str, Any] | None = None
    short: dict[str, Any] | None = None
    for key in ("primary", "secondary"):
        raw = bucket_group.get(key)
        if not isinstance(raw, dict):
            continue
        used = raw.get("usedPercent")
        mins = raw.get("windowDurationMins")
        if not isinstance(used, (int, float)) or isinstance(used, bool):
            continue
        if not isinstance(mins, (int, float)) or isinstance(mins, bool) or mins <= 0:
            continue
        bucket = {
            "remaining_pct": round(_clamp_pct(100.0 - float(used)), 1),
            "resets_at": _parse_unix_timestamp(raw.get("resetsAt")),
            "window_secs": int(mins * 60),
        }
        if mins >= 1440:
            weekly = bucket
        else:
            short = bucket

    if weekly is None:
        return None
    ordinary = result.get("ordinaryUsageAllowed")
    allowed = True if ordinary is None else bool(ordinary)
    available = (
        allowed
        and weekly["remaining_pct"] > 0
        and (short is None or short["remaining_pct"] > 0)
    )
    return {
        "fetched_at": now,
        "weekly": weekly,
        "short": short,
        "available": available,
    }


def parse_agy_usage(stdout: str, now: float) -> dict[str, dict[str, Any]]:
    """Parse `agy --no-server usage --json` output into Gemini and 3p plan entries."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict) or payload.get("status") != "SUCCESS":
        return {}
    groups = ((payload.get("command") or {}).get("data") or {}).get("groups")
    if not isinstance(groups, list):
        return {}

    parsed: dict[str, dict[str, Any]] = {}
    for group in groups:
        if not isinstance(group, dict):
            continue
        name = str(group.get("name") or "")
        if "Gemini" in name:
            plan_key = "agy-gemini"
        elif "Claude" in name or "GPT" in name:
            plan_key = "agy-3p"
        else:
            continue
        buckets = group.get("buckets")
        if not isinstance(buckets, list):
            continue
        weekly: dict[str, Any] | None = None
        short: dict[str, Any] | None = None
        for raw in buckets:
            if not isinstance(raw, dict):
                continue
            window = raw.get("window")
            frac = raw.get("remaining_fraction")
            if not isinstance(frac, (int, float)) or isinstance(frac, bool):
                continue
            bucket = {
                "remaining_pct": round(_clamp_pct(float(frac) * 100.0), 1),
                "resets_at": _parse_iso_timestamp(raw.get("reset_time")),
                "window_secs": WEEK_SECS if window == "weekly" else SHORT_SECS,
            }
            if window == "weekly":
                weekly = bucket
            elif window == "5h":
                short = bucket
        if weekly is None:
            continue
        available = weekly["remaining_pct"] > 0 and (
            short is None or short["remaining_pct"] > 0
        )
        parsed[plan_key] = {
            "fetched_at": now,
            "weekly": weekly,
            "short": short,
            "available": available,
        }
    return parsed


def _probe_claude(now: float) -> dict[str, dict[str, Any]]:
    try:
        with tempfile.TemporaryDirectory() as td:
            proc = subprocess.run(
                [
                    "claude",
                    "-p",
                    "/usage",
                    "--safe-mode",
                    "--no-session-persistence",
                    "--tools",
                    "",
                    "--strict-mcp-config",
                    "--no-chrome",
                    "--permission-mode",
                    "dontAsk",
                    "--output-format",
                    "stream-json",
                    "--verbose",
                ],
                cwd=td,
                env=_worker_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=PROBE_TIMEOUT_SECS,
                check=False,
            )
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0 or not proc.stdout:
        return {}
    entry = parse_claude_stream(proc.stdout, now)
    return {"claude": entry} if entry else {}


def _recv_jsonrpc_id(
    stream: Any, target_id: int, deadline: float
) -> dict[str, Any] | None:
    fd = stream.fileno()
    buf = b""
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        if b"\n" not in buf:
            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                return None
            chunk = os.read(fd, 65536)
            if not chunk:
                return None
            buf += chunk
        while b"\n" in buf:
            raw_line, buf = buf.split(b"\n", 1)
            text = raw_line.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and msg.get("id") == target_id:
                return msg


def _probe_codex(now: float) -> dict[str, dict[str, Any]]:
    deadline = time.monotonic() + PROBE_TIMEOUT_SECS
    proc: subprocess.Popen[bytes] | None = None
    try:
        with tempfile.TemporaryDirectory() as td:
            proc = subprocess.Popen(
                ["codex", "app-server", "--stdio"],
                cwd=td,
                env=_worker_env(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            assert proc.stdin is not None and proc.stdout is not None

            def send(obj: dict[str, Any]) -> None:
                proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
                proc.stdin.flush()

            send(
                {
                    "id": 1,
                    "method": "initialize",
                    "params": {"clientInfo": {"name": "plan_check", "version": "1.0"}},
                }
            )
            r1 = _recv_jsonrpc_id(proc.stdout, 1, deadline)
            if not r1 or "result" not in r1 or "error" in r1:
                return {}
            send({"method": "initialized"})
            send({"id": 2, "method": "account/read", "params": {"refreshToken": False}})
            r2 = _recv_jsonrpc_id(proc.stdout, 2, deadline)
            acct_type = (((r2 or {}).get("result") or {}).get("account") or {}).get(
                "type"
            )
            if acct_type != "chatgpt":
                return {}
            send(
                {
                    "id": 3,
                    "method": "account/rateLimits/read",
                    "params": {"excludeResetCreditDetails": True},
                }
            )
            r3 = _recv_jsonrpc_id(proc.stdout, 3, deadline)
            result = (r3 or {}).get("result")
            if not isinstance(result, dict):
                return {}
            entry = parse_codex_rate_limits(result, now)
            return {"codex": entry} if entry else {}
    except (OSError, BrokenPipeError, ValueError, subprocess.SubprocessError):
        return {}
    finally:
        if proc is not None:
            try:
                if proc.stdin and not proc.stdin.closed:
                    proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)


def _probe_agy(now: float) -> dict[str, dict[str, Any]]:
    try:
        with tempfile.TemporaryDirectory() as td:
            proc = subprocess.run(
                ["agy", "--no-server", "usage", "--json"],
                cwd=td,
                env=_worker_env(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=PROBE_TIMEOUT_SECS,
                check=False,
            )
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0 or not proc.stdout:
        return {}
    return parse_agy_usage(proc.stdout, now)


def refresh_cache(base_dir: Path | None = None, now: float | None = None) -> int:
    root = base_dir if base_dir is not None else state_dir()
    _ensure_private_dir(root)
    ttl = _env_float("AGENT_PLAN_HEADROOM_TTL", DEFAULT_TTL_SECS)
    lock_path = root / "refresh.lock"
    cache_path = root / "cache.json"

    with open(lock_path, "a+", encoding="utf-8") as lock_fh:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        try:
            os.chmod(lock_path, 0o600)
        except OSError:
            pass

        current_time = time.time() if now is None else now
        existing = _load_json(cache_path)
        if existing and isinstance(existing.get("fetched_at"), (int, float)):
            if current_time - float(existing["fetched_at"]) < ttl:
                return 0

        existing_plans = (
            existing.get("plans")
            if isinstance(existing, dict) and isinstance(existing.get("plans"), dict)
            else {}
        )
        new_plans: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [
                pool.submit(_probe_claude, current_time),
                pool.submit(_probe_codex, current_time),
                pool.submit(_probe_agy, current_time),
            ]
            for fut in futures:
                try:
                    new_plans.update(fut.result())
                except Exception:  # noqa: BLE001 - isolate individual probe failures.
                    continue

        if not new_plans:
            return 0

        merged: dict[str, Any] = {}
        for key in PLAN_ORDER:
            if key in new_plans:
                merged[key] = new_plans[key]
            elif key in existing_plans and isinstance(existing_plans[key], dict):
                merged[key] = existing_plans[key]

        _atomic_write_json(
            cache_path,
            {
                "version": CACHE_VERSION,
                "fetched_at": current_time,
                "plans": merged,
            },
        )
    return 0


def _spawn_refresh() -> None:
    if os.environ.get("AGENT_PLAN_HEADROOM_NO_REFRESH") == "1":
        return
    try:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--refresh"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
            env=dict(os.environ),
        )
    except OSError:
        pass


def compute_headroom(bucket: dict[str, Any], now: float) -> int | None:
    rem = bucket.get("remaining_pct")
    resets_at = bucket.get("resets_at")
    window_secs = bucket.get("window_secs") or WEEK_SECS
    if not isinstance(rem, (int, float)) or isinstance(rem, bool):
        return None
    if resets_at is None:
        return None
    if not isinstance(resets_at, (int, float)) or isinstance(resets_at, bool):
        return None
    if resets_at <= now or window_secs <= 0:
        return None
    pct_window_left = max(0.0, min(100.0, (float(resets_at) - now) / window_secs * 100.0))
    return int(round(float(rem) - pct_window_left))


def _format_age(age_secs: float) -> str:
    if age_secs < 60:
        return "<1m"
    if age_secs < 3600:
        return f"{int(age_secs // 60)}m"
    return f"{int(age_secs // 3600)}h"


def _format_reset_date(resets_at: float | None) -> str | None:
    if resets_at is None:
        return None
    return datetime.fromtimestamp(resets_at).strftime("%m-%d")


def evaluate_cache(
    cache: dict[str, Any],
    lead: str,
    now: float,
    max_stale: float,
) -> tuple[str, bool, dict[str, int]] | None:
    plans = cache.get("plans")
    cache_fetched = cache.get("fetched_at")
    if not isinstance(plans, dict) or not isinstance(cache_fetched, (int, float)):
        return None
    if now - float(cache_fetched) > max_stale:
        return None

    segments: list[str] = []
    weekly_snapshot: dict[str, int] = {}
    headrooms: dict[str, int | None] = {}
    eligible: dict[str, int] = {}

    for key in PLAN_ORDER:
        entry = plans.get(key)
        if not isinstance(entry, dict):
            continue
        entry_fetched = entry.get("fetched_at", cache_fetched)
        if not isinstance(entry_fetched, (int, float)):
            continue
        if now - float(entry_fetched) > max_stale:
            continue
        weekly = entry.get("weekly")
        if not isinstance(weekly, dict):
            continue
        rem = weekly.get("remaining_pct")
        if not isinstance(rem, (int, float)) or isinstance(rem, bool):
            continue
        resets_at = weekly.get("resets_at")
        resets_num = float(resets_at) if isinstance(resets_at, (int, float)) else None
        if resets_num is not None and resets_num <= now:
            segments.append(f"{key} 7d ? (reset)")
            continue

        rem_int = int(round(float(rem)))
        weekly_snapshot[key] = rem_int
        short = entry.get("short")
        short_active = (
            isinstance(short, dict)
            and isinstance(short.get("remaining_pct"), (int, float))
            and (
                short.get("resets_at") is None
                or (
                    isinstance(short.get("resets_at"), (int, float))
                    and float(short["resets_at"]) > now
                )
            )
        )
        short_exhausted = short_active and float(short["remaining_pct"]) <= 0
        available = bool(entry.get("available", True)) and rem_int > 0 and not short_exhausted

        hr = compute_headroom(weekly, now)
        headrooms[key] = hr

        if not available and rem_int <= 0:
            rdate = _format_reset_date(resets_num)
            reset_note = f", resets {rdate}" if rdate else ""
            segments.append(f"{key} 7d 0% (exhausted{reset_note})")
        else:
            hr_note = f" ({hr:+d})" if hr is not None else ""
            short_note = (
                f" 5h {int(round(float(short['remaining_pct'])))}%"
                if short_active
                else ""
            )
            segments.append(f"{key} 7d {rem_int}%{hr_note}{short_note}")
            if available and hr is not None:
                eligible[key] = hr

    if not segments:
        return None

    lead_key = LEAD_TO_PLAN.get(lead, lead)
    lead_hr = headrooms.get(lead_key)
    others = {k: v for k, v in eligible.items() if k != lead_key}
    best_name: str | None = None
    best_hr: int | None = None
    if others:
        best_name = max(others, key=lambda k: others[k])
        best_hr = others[best_name]

    offload = False
    cue = ""
    if lead_hr is not None and lead_hr < 0:
        offload = True
        if best_name is not None and best_hr is not None:
            cue = (
                f" Offload cue: {lead_key} headroom is negative ({lead_hr:+d}pt), "
                f"{best_name} has {best_hr:+d}pt; for substantive edits, debugging, "
                "research or review, read agent-delegate before working inline or "
                "spawning same-plan sessions."
            )
        else:
            cue = (
                f" Offload cue: {lead_key} headroom is negative ({lead_hr:+d}pt); "
                "read agent-delegate before substantive edits, debugging, research "
                "or review."
            )
    elif (
        lead_hr is not None
        and best_name is not None
        and best_hr is not None
        and (best_hr - lead_hr) >= OFFLOAD_DELTA_PT
    ):
        offload = True
        delta = best_hr - lead_hr
        cue = (
            f" Offload cue: {best_name} leads {lead_key} by +{delta}pt; "
            "for substantive edits, debugging, research or review, read "
            "agent-delegate before working inline or spawning same-plan sessions."
        )

    age = _format_age(max(0.0, now - float(cache_fetched)))
    line = f"Plan headroom ({age} ago): " + " | ".join(segments) + "." + cue
    return line, offload, weekly_snapshot


def _session_file(root: Path, lead: str, session_id: str) -> Path:
    key = hashlib.sha256(f"{lead}:{session_id}".encode("utf-8")).hexdigest()[:16]
    return root / "sessions" / f"{key}.json"


def _prune_sessions(sessions_dir: Path, keep: Path) -> None:
    try:
        keep_mtime = keep.stat().st_mtime
        for child in sessions_dir.iterdir():
            if child == keep:
                continue
            try:
                if keep_mtime - child.stat().st_mtime > SESSION_PRUNE_SECS:
                    child.unlink()
            except OSError:
                continue
    except OSError:
        pass


def _should_emit(
    last: dict[str, Any] | None,
    cache_fetched_at: float,
    offload: bool,
    weekly_snapshot: dict[str, int],
    now: float,
    reinject_secs: float,
) -> bool:
    if not isinstance(last, dict):
        return True
    if offload and not bool(last.get("offload")):
        return True
    prev_weekly = last.get("weekly") if isinstance(last.get("weekly"), dict) else {}
    for key, val in weekly_snapshot.items():
        prev = prev_weekly.get(key)
        if isinstance(prev, (int, float)) and abs(val - float(prev)) >= WEEKLY_CHANGE_PT:
            return True
    last_injected = last.get("injected_at")
    last_fetched = last.get("fetched_at")
    if isinstance(last_injected, (int, float)) and now - float(last_injected) >= reinject_secs:
        if (
            not isinstance(last_fetched, (int, float))
            or cache_fetched_at > float(last_fetched)
            or now - float(last_injected) >= reinject_secs * 1.5
        ):
            return True
    return False


def handle_hook(
    payload: dict[str, Any],
    lead: str,
    *,
    base_dir: Path | None = None,
    now: float | None = None,
) -> dict[str, Any] | None:
    if (
        os.environ.get("AGENT_DELEGATE_WORKER") == "1"
        or os.environ.get("CLAUDE_CODE_SAFE_MODE") == "1"
    ):
        return None

    current_time = time.time() if now is None else now
    ttl = _env_float("AGENT_PLAN_HEADROOM_TTL", DEFAULT_TTL_SECS)
    max_stale = _env_float("AGENT_PLAN_HEADROOM_MAX_STALE", DEFAULT_MAX_STALE_SECS)
    reinject_secs = _env_float("AGENT_PLAN_HEADROOM_REINJECT_SECS", DEFAULT_REINJECT_SECS)
    root = base_dir if base_dir is not None else state_dir()
    cache_path = root / "cache.json"

    cache = _load_json(cache_path)
    cache_fetched = (
        float(cache["fetched_at"])
        if isinstance(cache, dict) and isinstance(cache.get("fetched_at"), (int, float))
        else None
    )
    if cache is None or cache_fetched is None or current_time - cache_fetched >= ttl:
        _spawn_refresh()

    if cache is None or cache_fetched is None:
        return None

    evaluated = evaluate_cache(cache, lead, current_time, max_stale)
    if evaluated is None:
        return None
    line, offload, weekly_snapshot = evaluated

    session_id = str(
        payload.get("session_id")
        or payload.get("conversationId")
        or payload.get("thread_id")
        or ""
    ).strip()
    if session_id:
        sfile = _session_file(root, lead, session_id)
        last = _load_json(sfile)
        if not _should_emit(
            last, cache_fetched, offload, weekly_snapshot, current_time, reinject_secs
        ):
            return None
        try:
            _atomic_write_json(
                sfile,
                {
                    "injected_at": current_time,
                    "fetched_at": cache_fetched,
                    "offload": offload,
                    "weekly": weekly_snapshot,
                },
            )
            _prune_sessions(sfile.parent, sfile)
        except OSError:
            pass

    return {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": line,
        }
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--lead", default="")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 0

    if args.refresh:
        try:
            return refresh_cache()
        except Exception:  # noqa: BLE001 - background refresh must exit cleanly.
            return 0

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        verdict = handle_hook(payload, args.lead)
    except Exception:  # noqa: BLE001 - never block a prompt submission.
        return 0
    if verdict:
        print(json.dumps(verdict, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
