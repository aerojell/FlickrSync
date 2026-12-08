"""cedarwoodcommon.volumes: volume IDs, labels, file systems and removable drives."""
import os
import plistlib
import re
import sys
import tempfile
import unittest
from pathlib import Path

import support
from cedarwoodcommon import volumes as V


class HelpersTest(unittest.TestCase):
    def test_format_serial(self):
        self.assertEqual(V.format_serial(0x9C2E11F0), "9C2E-11F0")
        self.assertEqual(V.format_serial(0x0000000A), "0000-000A")

    def test_is_fat(self):
        for fs in ["FAT32", "FAT", "vfat", "msdos", " fat16 "]:
            self.assertTrue(V.is_fat(fs), fs)
        for fs in ["NTFS", "exFAT", "apfs", "hfs", "ext4", ""]:
            self.assertFalse(V.is_fat(fs), fs)

    def test_path_on_volume(self):
        root = os.path.abspath(os.sep)
        self.assertEqual(V.path_on_volume(os.path.join(root, "Photos", "2023", "a.jpg"), root), "Photos/2023/a.jpg")
        with self.assertRaises(ValueError):
            V.path_on_volume(root, root)


@unittest.skipUnless(sys.platform == "win32", "Windows volume API")
class WindowsTest(unittest.TestCase):
    def test_this_repository_volume(self):
        info = V.volume_for_path(str(support.REPO))
        self.assertIsNotNone(info)
        self.assertRegex(info.id, r"^[0-9A-F]{4}-[0-9A-F]{4}$")
        self.assertTrue(info.mount.endswith("\\"))
        self.assertTrue(str(support.REPO).upper().startswith(info.mount.upper()))
        self.assertTrue(info.fs)

    def test_same_id_for_any_path_on_the_volume(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = V.volume_for_path(d), V.volume_for_path(os.path.join(d, "not", "there", "yet.jpg"))
        if a and a.mount == b.mount:
            self.assertEqual(a.id, b.id)

    def test_missing_drive(self):
        used = {p[0].upper() for p in os.listdrives()} if hasattr(os, "listdrives") else set("C")
        free = next((c for c in "QWXYZRSTUV" if c not in used), None)
        if free:
            self.assertIsNone(V.volume_for_path(f"{free}:\\Photos"))


class MacTest(unittest.TestCase):
    def plist(self, **kw):
        base = {"VolumeUUID": "0A81F3B1-51D9-3335-B3E3-169C3640360D", "VolumeName": "Archive", "FilesystemType": "exfat",
                "MountPoint": "/Volumes/Archive", "Internal": False, "Ejectable": True, "RemovableMedia": False}
        base.update(kw)
        return plistlib.dumps(base)

    def test_parse(self):
        info = V.parse_diskutil_plist(self.plist())
        self.assertEqual((info.id, info.label, info.fs, info.removable, info.mount),
                         ("0A81F3B1-51D9-3335-B3E3-169C3640360D", "Archive", "exfat", True, "/Volumes/Archive"))
        internal = V.parse_diskutil_plist(self.plist(Internal=True, Ejectable=False, FilesystemType="apfs", MountPoint="/"))
        self.assertFalse(internal.removable)

    def test_mount_filled_in_when_missing(self):
        data = self.plist(MountPoint="")
        info = V._mac_volume(os.path.abspath(os.sep), run=lambda *a, **k: data)
        self.assertTrue(info.mount)


class LinuxTest(unittest.TestCase):
    MOUNTINFO = (
        "22 1 8:2 / / rw,relatime shared:1 - ext4 /dev/sda2 rw\n"
        "95 22 8:17 / /media/you/Photo\\040Archive rw,nosuid shared:50 - exfat /dev/sdb1 rw,uid=1000\n"
        "96 22 0:50 / /mnt/nas rw shared:51 - cifs //nas/photos rw\n"
        "garbage line\n"
    )

    def test_parse_mountinfo(self):
        m = V.parse_mountinfo(self.MOUNTINFO)
        self.assertEqual(m["/"], ("ext4", "/dev/sda2"))
        self.assertEqual(m["/media/you/Photo Archive"], ("exfat", "/dev/sdb1"))
        self.assertEqual(m["/mnt/nas"], ("cifs", "//nas/photos"))
        self.assertEqual(len(m), 3)

    def test_unescape(self):
        self.assertEqual(V._unescape_mount("a\\040b\\134c\\04"), "a b\\c\\04")
        self.assertEqual(V._unescape_udev("Photo\\x20Archive"), "Photo Archive")

    @unittest.skipIf(sys.platform == "win32", "needs POSIX symlinks")
    def test_volume_from_fake_system_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dev = d / "dev"
            (dev / "disk" / "by-uuid").mkdir(parents=True)
            (dev / "disk" / "by-label").mkdir(parents=True)
            (dev / "sdb1").write_text("")
            os.symlink(dev / "sdb1", dev / "disk" / "by-uuid" / "64E1-2F0A")
            os.symlink(dev / "sdb1", dev / "disk" / "by-label" / "Photo\\x20Archive")
            root = os.path.abspath(os.sep)
            (d / "mountinfo").write_text(f"95 22 8:17 / {root} rw - exfat {dev / 'sdb1'} rw\n")
            info = V._linux_volume(root, str(d / "mountinfo"), str(dev / "disk"), str(dev) + os.sep)
            self.assertEqual((info.id, info.label, info.fs), ("64E1-2F0A", "Photo Archive", "exfat"))


class MacMountsTest(unittest.TestCase):
    def test_only_local_volumes_a_user_would_see(self):
        out = ("/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)\n"
               "/dev/disk3s5 on /System/Volumes/Data (apfs, local, journaled)\n"
               "/dev/disk4s1 on /Volumes/My Archive (exfat, local, nodev, nosuid)\n"
               "//you@nas/photos on /Volumes/photos (smbfs, nodev, nosuid, mounted by you)\n")
        self.assertEqual(V.parse_mac_mounts(out), ["/", "/Volumes/My Archive"])


class LiveListingTest(unittest.TestCase):
    def test_this_system_lists_at_least_one_drive(self):
        # The real call (GetLogicalDrives, mount or mountinfo), which the parsing tests never make.
        roots = V.mount_roots()
        self.assertTrue(any(os.path.isdir(r) for r in roots), roots)  # an empty card reader is listed too


if __name__ == "__main__":
    unittest.main()
