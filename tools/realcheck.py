r"""Checks against the real services, run by hand on a TEST setup (docs/REAL-SERVICE-CHECKS.md).

This is a throwaway helper, not part of FlickrSync. Standard library only. Group 1 (no Flickr account):

    python tools/realcheck.py drive --location "H:\My Drive" --init        make the test marker (once)
    python tools/realcheck.py drive --location "H:\My Drive" [--storage-total-gb 15 --storage-used-gb 2.3]
    python tools/realcheck.py versions --location "H:\My Drive" --step 1   then edit/observe, then --step 2, then --cleanup
    python tools/realcheck.py fs --folder "E:\\some-test-folder"    folder times and file locking on a drive
    python tools/realcheck.py wheels                                 can Pillow and pillow-heif be installed here?

Group 2 and 3 (a TEST Flickr account; ``realcheck_flickr.py``). The upload itself is done by a second copy of FlickrSync:

    python tools/realcheck.py samples --folder C:\\FlickrSyncTest-photos   photos holding made-up people data
    python tools/realcheck.py flickr --data C:\\FlickrSyncTest --account <ID> --folder C:\\FlickrSyncTest-photos --wait 600

Safety: ``versions`` works only inside a location that holds the marker file written by ``--init`` (so it can't be
pointed at your real Drive by mistake) and writes one folder of its own there. ``drive`` without ``--init`` only
reads, so it is safe on any Drive. ``fs`` writes one temporary folder inside the folder you name and removes it. The group 1 commands touch neither Flickr, the app's data
folder nor any photo. Each command prints its report and saves it as ``realcheck-<command>.txt`` in the current folder.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from cedarwoodcommon import volumes  # noqa: E402
from flickrsync import setupcheck  # noqa: E402

import realcheck_flickr  # noqa: E402  (beside this file)

MARKER = ".flickrsync-realcheck-test"
VERSIONS_DIR = "realcheck-versions"
GB = 1024 ** 3
WIN_FLAGS = {0x1: "READONLY", 0x2: "HIDDEN", 0x4: "SYSTEM", 0x10: "DIRECTORY", 0x20: "ARCHIVE", 0x400: "REPARSE_POINT",
             0x1000: "OFFLINE", 0x40000: "RECALL_ON_OPEN", 0x80000: "PINNED", 0x100000: "UNPINNED",
             0x400000: "RECALL_ON_DATA_ACCESS"}
MAC_DATALESS = 0x40000000


class Report:
    def __init__(self, name: str):
        self.name = name
        self.buf = io.StringIO()

    def line(self, text: str = "") -> None:
        print(text)
        self.buf.write(text + "\n")

    def head(self, text: str) -> None:
        self.line()
        self.line(f"== {text}")

    def save(self) -> None:
        path = Path.cwd() / f"realcheck-{self.name}.txt"
        path.write_text(self.buf.getvalue(), encoding="utf-8")
        stamped = Path.cwd() / f"realcheck-{self.name}-{time.strftime('%Y%m%d-%H%M%S')}.txt"
        stamped.write_text(self.buf.getvalue(), encoding="utf-8")
        print(f"\n(saved to {path}, and a copy named {stamped.name})")


def flags_text(st: os.stat_result) -> str:
    attrs = getattr(st, "st_file_attributes", None)
    if attrs is not None:
        names = [n for bit, n in sorted(WIN_FLAGS.items()) if attrs & bit]
        return f"0x{attrs:08X} " + ("|".join(names) or "(none)")
    flags = getattr(st, "st_flags", None)
    if flags is not None:
        return f"0x{flags:08X}" + (" DATALESS" if flags & MAC_DATALESS else "")
    return "(this system reports no file attributes)"


def place(text: str) -> Path:
    """A folder given on the command line. ``G:`` alone means "the current folder on G:", so it becomes ``G:\\``; a
    stray quote means the argument ended in a backslash before the closing quote (``"G:\\"``), which Windows reads
    as an escaped quote."""
    if '"' in text:
        sys.exit('The folder has a stray quote in it. Do not end a quoted path with a backslash: write '
                 '"G:\\My Drive" or "G:/" instead of "G:\\".')
    if len(text) == 2 and text[1] == ":":
        text += os.sep
    return Path(text)


def guard(location: Path, init: bool) -> None:
    marker = location / MARKER
    if init:
        try:
            marker.write_text("A FlickrSync real-service check may use this location. Delete this file to stop.\n",
                              encoding="utf-8")
        except OSError as exc:
            sys.exit(f"Could not write the marker in {location} ({exc.strerror}). On Google Drive for desktop the top "
                     'of the drive holds only "My Drive" and similar folders: use the My Drive folder, for example '
                     '"G:\\My Drive".')
        print(f"marker written: {marker}")
    if not marker.is_file():
        sys.exit(f"{location} has no marker file. Run once with --init to say this location is a TEST location.")


# ------------------------------------------------------------------------------------------------------- drive


def cmd_drive(args: argparse.Namespace) -> int:
    loc = place(args.location)
    if not loc.is_dir():
        sys.exit(f"{loc} is not a folder")
    if args.init:
        guard(loc, True)
    r = Report("drive")
    r.line("(read-only: nothing is written in the location)" if not (loc / MARKER).is_file()
           else "(the location has the test marker)")
    r.head("This computer")
    r.line(f"platform {sys.platform}, Python {sys.version.split()[0]}")

    r.head("Google Drive processes (names to use for detection)")
    for name in ("GoogleDriveFS.exe", "Google Drive"):
        r.line(f"setupcheck.process_running({name!r}) -> {setupcheck.process_running(name)}")
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
        seen = sorted({row.split('","')[0].strip('"') for row in out.splitlines() if "google" in row.lower()
                       or "drive" in row.lower()})
        r.line("running programs with 'google' or 'drive' in the name: " + (", ".join(seen) or "none"))

    r.head("Where FlickrSync would look for Google Drive")
    for p in setupcheck.drive_roots():
        r.line(f"drive_roots() -> {p}")
    r.line("(none found: Setup would ask the user to choose)" if not setupcheck.drive_roots() else "")

    r.head(f"The volume of {loc}")
    info = volumes.volume_for_path(str(loc))
    if info is None:
        r.line("volume_for_path -> None")
    else:
        r.line(f"id {info.id!r}, label {info.label!r}, file system {info.fs!r}, removable {info.removable}, "
               f"network {info.network}, mount {info.mount!r}")
    usage = shutil.disk_usage(loc)
    r.line(f"disk_usage: total {usage.total / GB:.2f} GB, used {usage.used / GB:.2f} GB, free {usage.free / GB:.2f} GB")
    if args.storage_total_gb is not None:
        r.line(f"the account says: total {args.storage_total_gb} GB"
               + (f", used {args.storage_used_gb} GB" if args.storage_used_gb is not None else ""))
        r.line("-> compare: FlickrSync's Drive-space levels use the volume's figures; they are only right if these match")

    r.head("Online-only marking (a sample of files; nothing is read)")
    r.line(f"setupcheck.cloud_state({loc}) -> {setupcheck.cloud_state(loc)}")
    shown = 0
    for dirpath, _dirs, names in os.walk(loc):
        for name in sorted(names):
            if name == MARKER:
                continue
            p = Path(dirpath) / name
            with contextlib.suppress(OSError):
                st = p.stat()
                r.line(f"{p}  size {st.st_size}  {flags_text(st)}")
                shown += 1
            if shown >= args.sample:
                break
        if shown >= args.sample:
            break
    if not shown:
        r.line("no files to look at: put a few files in the location, set one folder to 'Available offline' and one to "
               "'Online only' in the Drive app, and run this again")
    r.line("To test 'shared can be set offline by hand': in the Drive app set a folder to Available offline, run "
           "this again and compare the flags above (RECALL_ON_DATA_ACCESS / OFFLINE should be gone).")
    r.save()
    return 0


# ---------------------------------------------------------------------------------------------------- versions


def cmd_versions(args: argparse.Namespace) -> int:
    loc = place(args.location)
    if not loc.is_dir():
        sys.exit(f"{loc} is not a folder")
    guard(loc, args.init)
    folder = loc / VERSIONS_DIR
    blob = folder / "blob.bin"
    r = Report("versions")
    if args.cleanup:
        shutil.rmtree(folder, ignore_errors=True)
        r.line(f"removed {folder}")
    elif args.step == 1:
        folder.mkdir(exist_ok=True)
        blob.write_bytes(os.urandom(16 * 1024 * 1024))
        r.line(f"step 1: wrote {blob} (16 MB of random data) at {time.strftime('%H:%M:%S')}")
        r.line("Now watch the Drive app until it says it is up to date, and note how much it uploaded (about 16 MB).")
        r.line("Then run:  python tools/realcheck.py versions --location <same> --step 2")
    elif args.step == 2:
        data = bytearray(blob.read_bytes())
        data[len(data) // 2] ^= 0xFF
        blob.write_bytes(bytes(data))
        r.line(f"step 2: changed ONE byte of {blob} at {time.strftime('%H:%M:%S')}")
        r.line("Watch the Drive app's upload: about 16 MB again means it re-uploads a changed file whole (as assumed).")
        r.line("Then on drive.google.com open blob.bin -> Manage versions: is the first version still listed, and does it")
        r.line("count toward storage (Google account -> Storage)? Note when the older version would be removed.")
        r.line("Last, delete the folder with --cleanup and see how long deleted files stay in the Drive bin and in the figures.")
    else:
        sys.exit("give --step 1, --step 2 or --cleanup")
    r.save()
    return 0


# ----------------------------------------------------------------------------------------------------------- fs


def _dir_time_after(directory: Path, action) -> tuple:
    old = 1_500_000_000
    os.utime(directory, (old, old))
    before = os.stat(directory).st_mtime_ns
    action()
    after = os.stat(directory).st_mtime_ns
    return before != after, after


def cmd_fs(args: argparse.Namespace) -> int:
    base = place(args.folder)
    if not base.is_dir():
        sys.exit(f"{base} is not a folder")
    r = Report("fs")
    info = volumes.volume_for_path(str(base))
    r.head(f"The drive of {base}")
    r.line(f"{info}" if info else "volume_for_path -> None")
    work = Path(tempfile.mkdtemp(prefix=".realcheck-", dir=base))
    try:
        r.head("Modified-time resolution (set 1,500,000,001.5 s, read it back)")
        f = work / "t.bin"
        f.write_bytes(b"x")
        os.utime(f, ns=(1_500_000_001_500_000_000,) * 2)
        got = os.stat(f).st_mtime_ns
        r.line(f"read back {got / 1e9:.9f} s -> resolution {'under 1 s' if got % 1_000_000_000 else 'whole seconds or coarser'}")
        os.utime(f, ns=(1_500_000_001_000_000_000,) * 2)
        r.line(f"set an odd second (…01), read back …{os.stat(f).st_mtime_ns // 1_000_000_000 % 100:02d} "
               "(…00 or …02 means 2-second steps, as on FAT)".replace("…", "..."))

        r.head("Does the FOLDER's modified time change? (a quick rescan relies on this)")
        sub = work / "d"
        sub.mkdir()
        (sub / "keep.bin").write_bytes(b"1")
        for label, action in (
            ("a new file", lambda: (sub / "new.bin").write_bytes(b"2")),
            ("a file renamed", lambda: os.rename(sub / "new.bin", sub / "renamed.bin")),
            ("a file edited in place", lambda: (sub / "keep.bin").write_bytes(b"333")),
            ("a file deleted", lambda: os.remove(sub / "renamed.bin")),
            ("a file moved in from another folder", lambda: shutil.move(str(f), str(sub / "moved.bin"))),
        ):
            changed, _ = _dir_time_after(sub, action)
            r.line(f"{label:<38} -> folder time {'CHANGED' if changed else 'unchanged'}")
        r.line("(an in-place edit normally leaves the folder unchanged: that is why full rescans exist)")

        r.head("Two changes in the same second (could a quick rescan miss the second one?)")
        os.utime(sub, (1_500_000_000,) * 2)
        (sub / "a1.bin").write_bytes(b"1")
        first = int(os.stat(sub).st_mtime)
        (sub / "a2.bin").write_bytes(b"2")
        second = int(os.stat(sub).st_mtime)
        r.line(f"folder time in whole seconds after the 1st new file {first}, after the 2nd {second}")
        r.line("same value -> a rescan between the two would already have the first one's time and see no change"
               if first == second else "different values here (the second was in another second or the drive has finer times)")

        r.head("Files in use (Windows: can an upload's file be moved or deleted meanwhile?)")
        victim = work / "inuse.bin"
        victim.write_bytes(b"data" * 1000)
        with open(victim, "rb") as held:
            held.read(10)
            for label, action in (("rename", lambda: os.rename(victim, work / "inuse2.bin")),
                                  ("delete", lambda: os.remove(victim)),
                                  ("replace", lambda: os.replace(victim, work / "inuse3.bin"))):
                try:
                    action()
                    r.line(f"{label:<8} while open for reading -> ALLOWED")
                    break
                except OSError as exc:
                    r.line(f"{label:<8} while open for reading -> refused ({type(exc).__name__}: {exc.strerror})")
            r.line(f"reading from the open file still works: {held.read(5) == (b'data' * 1000)[10:15]}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        r.line(f"\n(temporary folder {work.name} removed: {not work.exists()})")
    r.save()
    return 0


# ------------------------------------------------------------------------------------------------------ wheels


def cmd_wheels(args: argparse.Namespace) -> int:
    r = Report("wheels")
    r.head("Python and the tools around it")
    r.line(f"{sys.executable}  {sys.version}")
    for cmd in (["winget", "--version"], ["py", "-0p"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            r.line(f"{' '.join(cmd)} -> {(out.stdout or out.stderr).strip()[:300]}")
        except (OSError, subprocess.SubprocessError) as exc:
            r.line(f"{' '.join(cmd)} -> not available ({exc})")
    r.head("A scratch virtual environment, then 'pip install --dry-run pillow pillow-heif' (nothing is kept)")
    work = Path(tempfile.mkdtemp(prefix="realcheck-venv-"))
    try:
        steps = [[sys.executable, "-m", "venv", str(work / "v")]]
        py = work / "v" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
        steps.append([str(py), "-m", "pip", "install", "--dry-run", "--only-binary=:all:", "pillow", "pillow-heif"])
        for argv in steps:
            out = subprocess.run(argv, capture_output=True, text=True, timeout=600)
            r.line(f"$ {' '.join(argv[1:])}  -> exit {out.returncode}")
            tail = (out.stdout + out.stderr).strip().splitlines()[-6:]
            r.line("\n".join("   " + t for t in tail))
            if out.returncode:
                break
    finally:
        shutil.rmtree(work, ignore_errors=True)
    r.save()
    return 0


def _first_read(path: Path, size: int) -> float:
    start = time.perf_counter()
    with open(path, "rb") as f:
        f.read(size)
    return (time.perf_counter() - start) * 1000


def cmd_readtime(args: argparse.Namespace) -> int:
    """Time the first read of a few KB from files in two folders (one online-only, one offline). Reads at most --kb KB
    of each file; an online-only file makes Drive fetch that part."""
    loc = place(args.location)
    guard(loc, False)
    r = Report("readtime")
    for label, folder in (("online-only folder", args.online), ("offline folder", args.offline)):
        r.head(f"{label}: {folder}")
        files = sorted(p for p in (loc / folder).rglob("*") if p.is_file())[: args.files]
        if not files:
            r.line("no files there")
        for p in files:
            first = _first_read(p, args.kb * 1024)
            again = [_first_read(p, args.kb * 1024) for _ in range(3)]
            r.line(f"{p.name:<40} size {p.stat().st_size:>12}  first read {first:8.1f} ms   "
                   f"next three {', '.join(f'{x:.1f}' for x in again)} ms")
    r.line("")
    r.line("An online-only file should be much slower on the first read and fast afterwards; offline files fast every time.")
    r.save()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("drive")
    d.add_argument("--location", required=True)
    d.add_argument("--init", action="store_true", help="write the test marker in the location")
    d.add_argument("--storage-total-gb", type=float)
    d.add_argument("--storage-used-gb", type=float)
    d.add_argument("--sample", type=int, default=12, help="how many files to show attributes of")
    d.set_defaults(fn=cmd_drive)
    v = sub.add_parser("versions")
    v.add_argument("--location", required=True)
    v.add_argument("--init", action="store_true")
    v.add_argument("--step", type=int)
    v.add_argument("--cleanup", action="store_true")
    v.set_defaults(fn=cmd_versions)
    t = sub.add_parser("readtime")
    t.add_argument("--location", required=True)
    t.add_argument("--online", default="Test-Online", help="folder name (inside the location) set to Online only")
    t.add_argument("--offline", default="Test-Offline", help="folder name set to Available offline")
    t.add_argument("--kb", type=int, default=4)
    t.add_argument("--files", type=int, default=3)
    t.set_defaults(fn=cmd_readtime)
    f = sub.add_parser("fs")
    f.add_argument("--folder", required=True)
    f.set_defaults(fn=cmd_fs)
    w = sub.add_parser("wheels")
    w.set_defaults(fn=cmd_wheels)
    realcheck_flickr.add_commands(sub, Report)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
