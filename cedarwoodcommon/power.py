"""Is this computer running on battery? (PLAN.md -> *Backups* and *Resource use*, decision #77.)

* Windows: ``GetSystemPowerStatus`` (``ACLineStatus`` 0 = on battery, 1 = plugged in, 255 = unknown;
  ``BatteryFlag`` 128 = no battery at all).
* macOS: the first line of ``pmset -g batt``: ``Now drawing from 'Battery Power'`` or ``'AC Power'``.
* Linux: ``/sys/class/power_supply``: on battery when a battery is ``Discharging`` and no mains or USB
  supply is online.

The answer is ``True`` (on battery), ``False`` (plugged in) or ``None`` (can't tell). A desktop with no
battery, or a state that can't be read, is **not** on battery: callers treat ``None`` as plugged in.
The answer is remembered for 30 seconds, so a busy loop never starts ``pmset`` again and again.
Nothing here knows about Flickr. Standard library only.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional

CACHE_S = 30
_SYS_POWER = Path("/sys/class/power_supply")

_cache: tuple = (0.0, None)  # (time read, answer)


# ---- one reader per system; each takes what it reads as an argument so tests can feed it text

def parse_pmset(text: str) -> Optional[bool]:
    """The first line of ``pmset -g batt``."""
    first = text.strip().splitlines()[0].lower() if text.strip() else ""
    if "battery power" in first:
        return True
    if "ac power" in first or "ups power" in first:
        return False
    return None


def parse_windows(ac_line_status: int, battery_flag: int) -> Optional[bool]:
    if battery_flag == 128:  # no system battery
        return False
    if ac_line_status == 0:
        return True
    if ac_line_status == 1:
        return False
    return None


def read_sysfs(root: Path = _SYS_POWER) -> Optional[bool]:
    """Walk ``power_supply`` entries: battery present and discharging with nothing plugged in."""
    try:
        entries = sorted(p for p in Path(root).iterdir())
    except OSError:
        return None

    def text(p: Path) -> str:
        try:
            return p.read_text(encoding="ascii", errors="replace").strip()
        except OSError:
            return ""

    battery_seen = discharging = plugged = False
    for e in entries:
        kind = text(e / "type").lower()
        if kind == "battery":
            if text(e / "scope").lower() == "device":  # a mouse or phone, not this computer
                continue
            battery_seen = True
            discharging = discharging or text(e / "status").lower() == "discharging"
        elif kind in ("mains", "usb", "ups") and text(e / "online") == "1":
            plugged = True
    if not battery_seen or plugged:
        return False if (battery_seen or plugged) else None
    return True if discharging else None


def _read_windows() -> Optional[bool]:
    import ctypes
    from ctypes import wintypes

    class Status(ctypes.Structure):
        _fields_ = [("ACLineStatus", wintypes.BYTE), ("BatteryFlag", wintypes.BYTE),
                    ("BatteryLifePercent", wintypes.BYTE), ("SystemStatusFlag", wintypes.BYTE),
                    ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]

    status = Status()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return None
    return parse_windows(status.ACLineStatus & 0xFF, status.BatteryFlag & 0xFF)


def _read_mac() -> Optional[bool]:
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5, check=False)
    return parse_pmset(out.stdout) if out.returncode == 0 else None


def read_now() -> Optional[bool]:
    """Ask the system. Never raises: anything unexpected is "can't tell"."""
    try:
        if sys.platform == "win32":
            return _read_windows()
        if sys.platform == "darwin":
            return _read_mac()
        return read_sysfs()
    except Exception:
        return None


def on_battery(*, reader: Callable[[], Optional[bool]] = read_now, clock: Callable[[], float] = time.monotonic
               ) -> Optional[bool]:
    """``True`` on battery, ``False`` plugged in, ``None`` can't tell (remembered for 30 seconds)."""
    global _cache
    now = clock()
    if reader is read_now and _cache[0] and now - _cache[0] < CACHE_S:
        return _cache[1]
    answer = reader()
    if reader is read_now:
        _cache = (now, answer)
    return answer


def on_power() -> bool:
    """Plugged in, or not known to be on battery."""
    return on_battery() is not True
