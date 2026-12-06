"""
Passive AGY sync status: Background QThread that watches agy's statusLine payload
(~/.gemini/antigravity-cli/last_statusline_payload.json, written by statusline.js)
and reports its freshness to the UI.

It NEVER executes agy. The old 'agy -p /usage' polling was removed (2026-12-06):
each run booted a full agy + MCP children and popped console windows. The quota
numbers themselves are applied by LogWatcher.sync_local_agy_statusline().
"""

import logging
import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)

AGY_STATUSLINE_PAYLOAD = Path.home() / ".gemini" / "antigravity-cli" / "last_statusline_payload.json"

# How often the thread re-checks the payload file (cheap stat call, no process spawn)
CHECK_INTERVAL_S = 5


class AdaptivePoller(QThread):
    """
    Background thread that watches agy's statusLine payload file and reports
    how fresh it is. Never spawns agy.

    Signals:
        sync_status(str):      Human-readable status line for the UI bar.
        sync_completed(bool):  Emitted after a user-requested SYNC NOW re-check
                               (True when a payload file exists).
    """

    sync_status = Signal(str)
    sync_completed = Signal(bool)

    def __init__(self, parent=None, payload_path: Optional[Path] = None):
        super().__init__(parent)
        self._stop_flag = False
        self._force_now = False
        self._last_sync_ts: Optional[float] = None
        self._payload_path = payload_path or AGY_STATUSLINE_PAYLOAD
        self._wake_event = threading.Event()

    # ------------------------------------------------------------------
    # Public API (called from the main thread)
    # ------------------------------------------------------------------

    def force_sync(self) -> None:
        """Re-check the statusLine payload immediately (does NOT run agy)."""
        self._force_now = True
        self._wake_event.set()

    def stop(self) -> None:
        self._stop_flag = True
        self._wake_event.set()
        self.quit()

    # ------------------------------------------------------------------
    # Thread body
    # ------------------------------------------------------------------

    def run(self) -> None:
        logger.info("AGY statusLine watcher started: %s", self._payload_path)

        while not self._stop_flag:
            is_forced = self._force_now
            self._force_now = False
            self._wake_event.clear()

            mtime = self._payload_mtime()
            if mtime is not None:
                self._last_sync_ts = mtime
            self._emit_status(mtime is not None)
            if is_forced:
                self.sync_completed.emit(mtime is not None)

            # Wait for the next cheap re-check, or wake early on SYNC NOW / stop
            self._wake_event.wait(timeout=CHECK_INTERVAL_S)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _payload_mtime(self) -> Optional[float]:
        try:
            return self._payload_path.stat().st_mtime
        except OSError:
            return None

    def _emit_status(self, has_payload: bool) -> None:
        """Build and emit the status bar string shown in the drawer."""
        self.sync_status.emit(self.format_status(has_payload, self._last_sync_ts))

    @classmethod
    def format_status(cls, has_payload: bool, last_ts: Optional[float], now: Optional[float] = None) -> str:
        if not has_payload or last_ts is None:
            return "STATUSLINE SYNC  |  WAITING FOR agy  |  [ FALLBACK SYNC AVAILABLE ]"
        ago = int((now if now is not None else time.time()) - last_ts)
        last_str = "just now" if ago < 10 else f"{cls._format_duration(max(0, ago))} ago"
        return f"STATUSLINE SYNC  |  LAST UPDATE {last_str}"

    @staticmethod
    def _format_duration(seconds: int) -> str:
        if seconds < 60:
            return f"{seconds}s"
        if seconds < 3600:
            m, s = divmod(seconds, 60)
            return f"{m}m {s:02d}s" if s else f"{m}m"
        h, rem = divmod(seconds, 3600)
        m = rem // 60
        return f"{h}h {m}m" if m else f"{h}h"
