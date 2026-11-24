"""How much memory does this program use, and how much is free? (PLAN.md -> *Memory*, decision #78.)

* ``used_bytes()``: this process's resident memory (Windows working set, Linux ``statm``, macOS ``ps``).
* ``free_bytes()``: memory the system could give out now (Windows ``GlobalMemoryStatusEx``, Linux
  ``MemAvailable``, macOS ``vm_stat``).

Each answer is a number of bytes, or ``None`` when it can't be read; callers treat ``None`` as "don't know"
and never act on it. Every parser takes the text (or numbers) it reads, so tests can feed it made-up
output. Answers are remembered for a few seconds. Nothing here knows about Flickr. Standard library only.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from typing import Callable, Optional

CACHE_S = 5

_cache: dict = {}  # name -> (time read, answer)


# ---- parsers

def parse_statm(text: str, page_size: int) -> Optional[int]:
    """``/proc/self/statm``: the second number is resident pages."""
    parts = text.split()
    if len(parts) < 2 or not parts[1].isdigit() or page_size <= 0:
        return None
    return int(parts[1]) * page_size


def parse_meminfo_available(text: str) -> Optional[int]:
    """``/proc/meminfo``: the ``MemAvailable`` line, in kB."""
    m = re.search(r"^MemAvailable:\s+(\d+)\s*kB", text, re.MULTILINE)
    return int(m.group(1)) * 1024 if m else None


def parse_ps_rss(text: str) -> Optional[int]:
    """``ps -o rss= -p PID``: resident size in kB."""
    t = text.strip()
    return int(t) * 1024 if t.isdigit() else None


def parse_vm_stat(text: str) -> Optional[int]:
    """macOS ``vm_stat``: free, inactive and speculative pages, at the page size in its first line."""
    size = re.search(r"page size of (\d+) bytes", text)
    if not size:
        return None
    pages = 0
    for label in ("Pages free", "Pages inactive", "Pages speculative"):
        m = re.search(rf"^{label}:\s+(\d+)\.?", text, re.MULTILINE)
        if m:
            pages += int(m.group(1))
    return pages * int(size.group(1)) if pages else None


# ---- one reader per system

def _read_text(path: str) -> str:
    with open(path, "r", encoding="ascii", errors="replace") as f:
        return f.read()


def _used_windows() -> Optional[int]:
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32")
    psapi = ctypes.WinDLL("psapi")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    c = Counters()
    c.cb = ctypes.sizeof(c)
    if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb):
        return None
    return int(c.WorkingSetSize)


def _free_windows() -> Optional[int]:
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    s = Status()
    s.dwLength = ctypes.sizeof(s)
    if not ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(s)):
        return None
    return int(s.ullAvailPhys)


def _used_linux() -> Optional[int]:
    return parse_statm(_read_text("/proc/self/statm"), os.sysconf("SC_PAGE_SIZE"))


def _free_linux() -> Optional[int]:
    return parse_meminfo_available(_read_text("/proc/meminfo"))


def _run(args: list) -> Optional[str]:
    out = subprocess.run(args, capture_output=True, text=True, timeout=5, check=False)
    return out.stdout if out.returncode == 0 else None


def _used_mac() -> Optional[int]:
    text = _run(["ps", "-o", "rss=", "-p", str(os.getpid())])
    return parse_ps_rss(text) if text is not None else None


def _free_mac() -> Optional[int]:
    text = _run(["vm_stat"])
    return parse_vm_stat(text) if text is not None else None


def _readers() -> tuple:
    if sys.platform == "win32":
        return _used_windows, _free_windows
    if sys.platform == "darwin":
        return _used_mac, _free_mac
    return _used_linux, _free_linux


def _cached(name: str, reader: Callable[[], Optional[int]], clock: Callable[[], float]) -> Optional[int]:
    now = clock()
    hit = _cache.get(name)
    if hit is not None and 0 <= now - hit[0] < CACHE_S:
        return hit[1]
    try:
        answer = reader()
    except Exception:  # anything unexpected is "can't tell"
        answer = None
    _cache[name] = (now, answer)
    return answer


def used_bytes(*, clock: Callable[[], float] = time.monotonic) -> Optional[int]:
    """This process's memory in bytes, or ``None``. Remembered for 5 seconds."""
    return _cached("used", _readers()[0], clock)


def free_bytes(*, clock: Callable[[], float] = time.monotonic) -> Optional[int]:
    """Memory the system could hand out now, in bytes, or ``None``. Remembered for 5 seconds."""
    return _cached("free", _readers()[1], clock)
