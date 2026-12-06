"""
Codex quota via the official `codex app-server` JSON-RPC (`account/rateLimits/read`).

Design notes (2026-12-06):
- Only the NATIVE codex.exe is executed, never a `.cmd`/`.ps1` wrapper: going through cmd.exe
  opens a console and (measured) hung for 15 s, while the native binary answers in ~1.4 s.
- Runs with CREATE_NO_WINDOW and is killed after a short timeout.
- Disabled by default (settings["codex_app_server_enabled"]): the user explicitly dislikes
  background processes popping windows, so it must be enabled after manual verification.
- The poller only stores a snapshot; LogWatcher applies it after the local session scan
  (newer data wins), so the two sources never fight over the CodexQuotaState object.
"""

import json
import logging
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

FIVE_HOUR_MAX_MINUTES = 300  # windows up to 5h map to five_hour; longer ones to the long window

_NATIVE_REL = Path("node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe")


def find_native_codex(appdata: Optional[str] = None) -> Optional[str]:
    """Locate the native codex binary. Never returns a .cmd/.ps1 shim."""
    candidates: List[Path] = []
    if sys.platform == "win32":
        base = appdata if appdata is not None else os.environ.get("APPDATA", "")
        if base:
            candidates.append(Path(base) / "npm" / _NATIVE_REL)
    else:
        import shutil
        found = shutil.which("codex")
        if found:
            candidates.append(Path(found))
    for c in candidates:
        if c.is_file() and c.suffix.lower() not in (".cmd", ".bat", ".ps1"):
            return str(c)
    return None


@dataclass
class CodexWindow:
    used_percent: float
    window_minutes: int
    resets_at: Optional[float]


@dataclass
class CodexRateLimitSnapshot:
    fetched_at: float
    windows: List[CodexWindow] = field(default_factory=list)
    plan_type: Optional[str] = None
    has_credits: Optional[bool] = None
    unlimited: bool = False
    credits_balance: Optional[str] = None
    reset_credits_available: int = 0


def parse_rate_limits_result(result: Any, fetched_at: float) -> Optional[CodexRateLimitSnapshot]:
    """Parse the `result` of account/rateLimits/read. Returns None when no usable window."""
    if not isinstance(result, dict):
        return None
    rl = result.get("rateLimits")
    by_id = result.get("rateLimitsByLimitId")
    if not isinstance(rl, dict) and isinstance(by_id, dict):
        rl = by_id.get("codex") or next((v for v in by_id.values() if isinstance(v, dict)), None)
    if not isinstance(rl, dict):
        return None

    snap = CodexRateLimitSnapshot(fetched_at=fetched_at)
    for key in ("primary", "secondary"):
        w = rl.get(key)
        if not isinstance(w, dict) or w.get("usedPercent") is None:
            continue
        try:
            used = max(0.0, min(100.0, float(w["usedPercent"])))
            minutes = int(w.get("windowDurationMins") or 0)
            resets = w.get("resetsAt")
            resets_at = float(resets) if resets is not None else None
        except (TypeError, ValueError):
            continue
        snap.windows.append(CodexWindow(used, minutes, resets_at))
    if not snap.windows:
        return None

    plan = rl.get("planType")
    if isinstance(plan, str) and plan:
        snap.plan_type = plan
    credits = rl.get("credits")
    if isinstance(credits, dict):
        snap.has_credits = credits.get("hasCredits")
        snap.unlimited = bool(credits.get("unlimited", False))
        snap.credits_balance = credits.get("balance")
    resets = result.get("rateLimitResetCredits")
    if isinstance(resets, dict):
        try:
            snap.reset_credits_available = int(resets.get("availableCount") or 0)
        except (TypeError, ValueError):
            pass
    return snap


def _window_label(minutes: int) -> str:
    if 0 < minutes <= FIVE_HOUR_MAX_MINUTES:
        return "5-Hour Window"
    days = round(minutes / 1440) if minutes else 7
    return f"{days}-Day Window"


def apply_snapshot(state: Any, snap: CodexRateLimitSnapshot, now: Optional[float] = None) -> bool:
    """
    Apply a snapshot to a CodexQuotaState. Windows are matched by duration (not by
    primary/secondary: this account returns only a 30-day `primary`). A window is only
    overwritten when the snapshot is newer than its last sync. Returns True if applied.
    """
    now = time.time() if now is None else now
    applied = False
    for w in snap.windows:
        target = state.five_hour if 0 < w.window_minutes <= FIVE_HOUR_MAX_MINUTES else state.weekly
        # last_synced_time is set to the apply time (>= fetched_at), so a snapshot that was
        # already applied, or one older than the latest local session data, is skipped
        if snap.fetched_at <= (target.last_synced_time or 0):
            continue
        # Keep the countdown accurate relative to the snapshot age
        reset_s = max(0, int(w.resets_at - now)) if w.resets_at else 0
        target.percent = round(100.0 - w.used_percent, 2)
        target.initial_reset_seconds = reset_s
        target.last_synced_time = now
        target.is_full = target.percent >= 99.99 and reset_s == 0
        target.name = _window_label(w.window_minutes)
        applied = True
    if applied:
        if snap.plan_type:
            state.plan_type = snap.plan_type
        if snap.has_credits is not None:
            state.has_credits = snap.has_credits
        state.unlimited = snap.unlimited
        state.credits_balance = snap.credits_balance
        state.auto_detected = True
        state.last_synced_time = now
    return applied


def read_rate_limits(exe: str, timeout: float = 10.0) -> Optional[CodexRateLimitSnapshot]:
    """Run `codex app-server` once, ask for rate limits, then terminate it."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        proc = subprocess.Popen(
            [exe, "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
    except OSError as exc:
        logger.warning("codex app-server failed to start: %s", exc)
        return None

    result: Dict[str, Any] = {}

    def reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except (TypeError, ValueError):
                continue
            if isinstance(msg, dict) and msg.get("id") == 2:
                result["msg"] = msg
                return

    try:
        assert proc.stdin is not None
        for msg in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"clientInfo": {"name": "agy-token-monitor", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read", "params": None},
        ):
            proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        proc.stdin.flush()
        t = threading.Thread(target=reader, daemon=True)
        t.start()
        t.join(timeout)
    except (OSError, ValueError) as exc:
        logger.warning("codex app-server I/O failed: %s", exc)
    finally:
        try:
            proc.kill()
            proc.wait(3)
        except Exception:
            pass

    msg = result.get("msg")
    if not msg:
        logger.warning("codex app-server: no rate-limit response within %ss", timeout)
        return None
    if "error" in msg:
        logger.warning("codex app-server error: %s", str(msg.get("error"))[:200])
        return None
    return parse_rate_limits_result(msg.get("result"), time.time())


class CodexRateLimitPoller:
    """Daemon thread that refreshes a CodexRateLimitSnapshot every `interval_s` seconds."""

    def __init__(self, exe: str, interval_s: int = 300):
        self.exe = exe
        self.interval_s = max(60, int(interval_s))
        self._lock = threading.Lock()
        self._snapshot: Optional[CodexRateLimitSnapshot] = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="codex-rate-limits", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def latest(self) -> Optional[CodexRateLimitSnapshot]:
        with self._lock:
            return self._snapshot

    def _run(self) -> None:
        while not self._stop.is_set():
            snap = read_rate_limits(self.exe)
            if snap is not None:
                with self._lock:
                    self._snapshot = snap
            self._stop.wait(self.interval_s)


def create_poller_from_settings(settings: Dict[str, Any]) -> Optional[CodexRateLimitPoller]:
    """Return a (not yet started) poller when enabled and a native codex exists, else None."""
    if not settings.get("codex_app_server_enabled", False):
        return None
    exe = find_native_codex()
    if not exe:
        logger.info("codex_app_server_enabled but native codex.exe not found; skipped.")
        return None
    return CodexRateLimitPoller(exe, settings.get("codex_app_server_interval_s", 300))
