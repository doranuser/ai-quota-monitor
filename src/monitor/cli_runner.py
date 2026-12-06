"""
CLI Runner: Auto-detects the 'agy' command (detection only — it is never executed).
"""

import logging
import shutil
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Preferred native binary locations for agy on Windows (avoids npm.cmd wrapper popup)
_AGY_FALLBACK_PATHS = [
    Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe",
    Path.home() / "AppData" / "Local" / "Programs" / "agy" / "agy.exe",
    Path("C:/Program Files/agy/agy.exe"),
    Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.cmd",
    Path.home() / "AppData" / "Roaming" / "npm" / "agy.cmd",
    Path.home() / "AppData" / "Roaming" / "npm" / "agy.exe",
    Path.home() / "AppData" / "Local" / "Programs" / "agy" / "agy.cmd",
]


def find_agy_executable() -> Optional[str]:
    """Locate the agy executable, prioritizing native agy.exe over npm wrapper."""
    # Check native agy.exe first to completely bypass npm exec / cmd wrapper
    for path in _AGY_FALLBACK_PATHS:
        if path.suffix == ".exe" and path.exists():
            return str(path)

    # Fallback to which
    found = shutil.which("agy.exe") or shutil.which("agy") or shutil.which("agy.cmd")
    if found:
        return found

    for path in _AGY_FALLBACK_PATHS:
        if path.exists():
            return str(path)
    return None


AGY_EXECUTABLE: Optional[str] = find_agy_executable()

# NOTE (2026-12-06): run_agy_usage() ('agy -p /usage') was removed. Every call booted a full
# agy plus its MCP children (cmd /c npx, node, wsl), which popped console windows and
# disturbed the user. AGY quota now comes passively from agy's statusLine payload
# (~/.gemini/antigravity-cli/last_statusline_payload.json, written by statusline.js).
