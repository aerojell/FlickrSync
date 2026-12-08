"""Which drive a path is on: volume ID, label, file system and whether it's removable.

The volume ID identifies a drive whatever its letter or mount point (spec 4.2,
11.1), so an external drive is recognised on any computer:

* Windows: the volume serial number from ``GetVolumeInformationW``, written
  ``XXXX-XXXX`` as ``vol`` shows it. Removable means a removable drive type or a
  disk on a USB, FireWire, SD or MMC bus (USB hard drives report "fixed").
* macOS: ``VolumeUUID`` from ``diskutil info -plist``.
* Linux: the file system UUID from ``/dev/disk/by-uuid``; removable from
  ``/sys/class/block`` (the ``removable`` flag or a USB device path).

Nothing here knows about Flickr. Standard library only.
"""
from __future__ import annotations

import os
import plistlib
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, List, Optional, Tuple

#: File systems that don't update folder modification times reliably, so
#: quick rescans can't be trusted on them (PLAN.md, Folders and drives).
_FAT_NAMES = {"fat", "fat12", "fat16", "fat32", "vfat", "msdos"}


@dataclass(frozen=True)
class VolumeInfo:
    id: str  #: stable volume ID, '' if the system doesn't give one
    label: str
    fs: str  #: file system name as the system reports it, e.g. 'NTFS', 'exfat', 'apfs'
    removable: bool
    mount: str  #: root of the volume: 'E:\\', '/Volumes/Archive', '/media/you/Archive'
    network: bool = False


def is_fat(fs: str) -> bool:
    """True for FAT file systems, which always get full rescans."""
    return fs.strip().lower() in _FAT_NAMES


def path_on_volume(path: str, mount: str) -> str:
    """The path from the volume root with '/' separators (spec 11.1).
    ``E:\\Photos\\a.jpg`` on ``E:\\`` -> ``Photos/a.jpg``."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(mount))
    if rel == "." or rel.startswith(".."):
        raise ValueError(f"{path!r} is not inside {mount!r}")
    return rel.replace(os.sep, "/")


def format_serial(serial: int) -> str:
    """A Windows volume serial number as ``XXXX-XXXX``, like ``vol`` and ``dir`` show it."""
    return f"{(serial >> 16) & 0xFFFF:04X}-{serial & 0xFFFF:04X}"


def volume_for_path(path: str) -> Optional[VolumeInfo]:
    """The volume ``path`` is on, or None if it can't be read (e.g. drive unplugged)."""
    try:
        if sys.platform == "win32":
            return _windows_volume(path)
        if sys.platform == "darwin":
            return _mac_volume(path)
        return _linux_volume(path)
    except OSError:
        return None


def mount_roots() -> List[str]:
    """The root of every local drive that is there now, without reading from any of them. Network drives are left
    out (asking one that is away can hang), as are CD drives."""
    try:
        if sys.platform == "win32":
            return _windows_roots()
        if sys.platform == "darwin":
            return parse_mac_mounts(subprocess.check_output(["mount"], stderr=subprocess.DEVNULL, timeout=10)
                                    .decode("utf-8", errors="replace"))
        with open("/proc/self/mountinfo", "r", encoding="utf-8", errors="replace") as f:
            return [mount for mount, (_fs, source) in parse_mountinfo(f.read()).items() if source.startswith("/dev/")]
    except (OSError, subprocess.SubprocessError):
        return []


def parse_mac_mounts(text: str) -> List[str]:
    """``mount`` output -> the mount points of the local volumes a user would see ('/' and those in /Volumes)."""
    out = []
    for line in text.splitlines():
        found = re.match(r"^.+? on (/.*) \(([^()]*)\)$", line)
        if found and "local" in [o.strip() for o in found.group(2).split(",")]:
            if found.group(1) == "/" or found.group(1).startswith("/Volumes/"):
                out.append(found.group(1))
    return out


def _windows_roots() -> List[str]:
    import ctypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    bits = k32.GetLogicalDrives()
    roots = [f"{chr(65 + i)}:\\" for i in range(26) if bits & (1 << i)]
    return [r for r in roots if k32.GetDriveTypeW(ctypes.c_wchar_p(r)) in (_DRIVE_REMOVABLE, _DRIVE_FIXED)]


def mount_point(path: str) -> str:
    """The nearest mount point at or above ``path`` (POSIX)."""
    p = os.path.realpath(path)
    while not os.path.ismount(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p


# --------------------------------------------------------------------------- Windows

_DRIVE_REMOVABLE, _DRIVE_FIXED, _DRIVE_REMOTE, _DRIVE_CDROM = 2, 3, 4, 5
_REMOVABLE_BUSES = {4, 7, 0xC, 0xD}  # 1394, USB, SD, MMC (STORAGE_BUS_TYPE)


def _windows_volume(path: str) -> Optional[VolumeInfo]:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.SetErrorMode(0x0001 | 0x8000)  # no "insert a disk" dialogs for empty card readers
    buf = ctypes.create_unicode_buffer(1024)
    if not k32.GetVolumePathNameW(ctypes.c_wchar_p(os.path.abspath(path)), buf, len(buf)):
        return None
    root = buf.value
    label = ctypes.create_unicode_buffer(261)
    fs = ctypes.create_unicode_buffer(261)
    serial = wintypes.DWORD()
    if not k32.GetVolumeInformationW(ctypes.c_wchar_p(root), label, len(label), ctypes.byref(serial), None, None, fs, len(fs)):
        return None
    dtype = k32.GetDriveTypeW(ctypes.c_wchar_p(root))
    removable = dtype in (_DRIVE_REMOVABLE, _DRIVE_CDROM)
    if dtype == _DRIVE_FIXED and len(root) == 3 and root[1] == ":":
        bus = _windows_bus_type(k32, root[0])
        removable = bus in _REMOVABLE_BUSES if bus is not None else False
    return VolumeInfo(format_serial(serial.value), label.value, fs.value, removable, root, dtype == _DRIVE_REMOTE)


def _windows_bus_type(k32, letter: str) -> Optional[int]:
    """STORAGE_BUS_TYPE of the disk behind a drive letter, via IOCTL_STORAGE_QUERY_PROPERTY.
    Opening the volume with no access rights needs no administrator permission."""
    import ctypes
    from ctypes import wintypes

    CreateFileW = k32.CreateFileW
    CreateFileW.restype = wintypes.HANDLE
    CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = CreateFileW(f"\\\\.\\{letter}:", 0, 0x1 | 0x2, None, 3, 0, None)  # share read|write, OPEN_EXISTING
    if handle is None or handle == ctypes.c_void_p(-1).value:
        return None
    try:
        query = (ctypes.c_uint32 * 3)(0, 0, 0)  # StorageDeviceProperty, PropertyStandardQuery
        out = (ctypes.c_ubyte * 1024)()
        returned = wintypes.DWORD()
        ok = k32.DeviceIoControl(handle, 0x2D1400, query, ctypes.sizeof(query), out, ctypes.sizeof(out),
                                 ctypes.byref(returned), None)
        if not ok or returned.value < 32:
            return None
        return int.from_bytes(bytes(out[28:32]), "little")  # STORAGE_DEVICE_DESCRIPTOR.BusType
    finally:
        k32.CloseHandle(handle)


# --------------------------------------------------------------------------- macOS


def parse_diskutil_plist(data: bytes) -> Optional[VolumeInfo]:
    info = plistlib.loads(data)
    vid = info.get("VolumeUUID") or info.get("DiskUUID") or ""
    removable = bool(info.get("RemovableMedia") or info.get("Removable") or info.get("Ejectable")) or info.get("Internal") is False
    return VolumeInfo(vid, info.get("VolumeName") or "", info.get("FilesystemType") or info.get("FilesystemName") or "",
                      removable, info.get("MountPoint") or "", info.get("BusProtocol") == "Network")


def _mac_volume(path: str, run: Callable[..., bytes] = subprocess.check_output) -> Optional[VolumeInfo]:
    mount = mount_point(path)
    try:
        data = run(["diskutil", "info", "-plist", mount], stderr=subprocess.DEVNULL, timeout=10)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    info = parse_diskutil_plist(data)
    if info is not None and not info.mount:
        info = VolumeInfo(info.id, info.label, info.fs, info.removable, mount, info.network)
    return info


# --------------------------------------------------------------------------- Linux


def _unescape_mount(text: str) -> str:
    """mountinfo escapes space, tab, newline and backslash as octal (\\040)."""
    out, i = [], 0
    while i < len(text):
        if text[i] == "\\" and i + 4 <= len(text) and all(c in "01234567" for c in text[i + 1:i + 4]):
            out.append(chr(int(text[i + 1:i + 4], 8)))
            i += 4
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _unescape_udev(name: str) -> str:
    """udev writes unsafe characters in /dev/disk/by-label names as \\xHH."""
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), name)


def parse_mountinfo(text: str) -> Dict[str, Tuple[str, str]]:
    """``/proc/self/mountinfo`` -> {mount point: (file system type, source device)}."""
    mounts: Dict[str, Tuple[str, str]] = {}
    for line in text.splitlines():
        left, sep, right = line.partition(" - ")
        fields = left.split()
        rest = right.split()
        if not sep or len(fields) < 5 or len(rest) < 2:
            continue
        mounts[_unescape_mount(fields[4])] = (rest[0], rest[1])
    return mounts


def _link_names(folder: str, device: str) -> List[str]:
    """Names in ``/dev/disk/by-uuid`` or ``by-label`` that point at ``device``."""
    names = []
    try:
        target = os.path.realpath(device)
        for name in sorted(os.listdir(folder)):
            if os.path.realpath(os.path.join(folder, name)) == target:
                names.append(name)
    except OSError:
        pass
    return names


def _linux_removable(device: str, sys_block: str = "/sys/class/block") -> bool:
    name = os.path.basename(os.path.realpath(device))
    node = os.path.join(sys_block, name)
    real = os.path.realpath(node)
    if "/usb" in real:
        return True
    for candidate in (node, os.path.dirname(real)):  # the partition, then its disk
        try:
            with open(os.path.join(candidate, "removable"), "r") as f:
                if f.read().strip() == "1":
                    return True
        except OSError:
            continue
    return False


def _linux_volume(path: str, mountinfo: str = "/proc/self/mountinfo", dev_disk: str = "/dev/disk",
                  dev_prefix: str = "/dev/") -> Optional[VolumeInfo]:
    mount = mount_point(path)
    with open(mountinfo, "r", encoding="utf-8", errors="replace") as f:
        fs, source = parse_mountinfo(f.read()).get(mount, ("", ""))
    is_device = source.startswith(dev_prefix)
    uuids = _link_names(os.path.join(dev_disk, "by-uuid"), source) if is_device else []
    labels = _link_names(os.path.join(dev_disk, "by-label"), source) if is_device else []
    label = _unescape_udev(labels[0]) if labels else os.path.basename(mount)
    network = fs in {"nfs", "nfs4", "cifs", "smb3", "sshfs", "fuse.sshfs"}
    removable = _linux_removable(source) if is_device else False
    return VolumeInfo(uuids[0] if uuids else "", label, fs, removable, mount, network)
