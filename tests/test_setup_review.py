"""The fixes from the review of 9d-3, step 11 and the two file splits (decision #151). Flickr is faked."""
import logging
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_catalog import Base as CatalogBase, FakeLibrary, item
from test_jobs import CLAIM_WAIT, JobsBase
from test_jobs import item as listed
from test_services import NOW, NSID
from test_setupflickr import Fake, Setup

from flickrsync import catalog as K
from flickrsync import config, server, settingstab, setupcheck, setuptab, shared
from flickrsync import services as S
from flickrsync.db import REASON, STATUS

OTHER = "33333333@N00"


class Interrupting(FakeLibrary):
    """Runs ``then`` between the first page and the second."""

    def __init__(self, then):
        super().__init__([item(n) for n in range(1, 7)], per_page=2)
        self.then = then

    def call(self, method, params=None, **kw):
        if len(self.calls) == 1:
            self.then()
        return super().call(method, params, **kw)


class ARunningRead(CatalogBase):
    def test_forgetting_the_list_stops_it_and_nothing_more_is_written(self):
        with self.assertRaises(K.Stopped):
            self.cat.read_all(Interrupting(self.cat.forget), self.now, account=NSID)
        self.assertEqual(self.ids(), [])
        self.assertFalse(self.cat.ready)
        self.assertIsNone(self.cat.meta("account_nsid"))

    def test_a_change_of_login_stops_it_and_it_is_never_marked_complete(self):
        lib = Interrupting(self.cat.abandon)
        with self.assertRaises(K.Stopped):
            self.cat.read_all(lib, self.now, account=NSID)
        self.assertFalse(self.cat.ready)
        self.assertEqual(len(lib.calls), 2)  # the call that was under way, and no more

    def test_a_refresh_stops_too(self):
        self.cat.read_all(FakeLibrary([item(1)]), self.now)
        lib = FakeLibrary([item(2)])
        generation = self.cat.generation
        self.cat.abandon()
        with self.assertRaises(K.Stopped):
            self.cat.refresh(lib, self.now + 600, generation=generation)
        self.assertEqual((lib.calls, self.ids()), ([], [1]))

    def test_a_read_says_whose_library_the_list_is(self):
        self.cat.read_all(FakeLibrary([item(1)]), self.now, account=NSID)
        self.assertEqual(self.cat.meta("account_nsid"), NSID)


class SwitchingAccounts(Setup):
    def refused_list(self):
        """Connected, then refused for another account only because of this computer's library list."""
        self.connect()
        self.svc.catalog.set_meta("full_read_t", NOW)
        self.post("key", {"key": "a" * 32, "secret": "fedcba9876543210"})
        Fake.nsid = OTHER
        self.post("connect")
        self.post("connect/finish", {"code": "123456"})

    def test_disconnecting_stops_a_running_read(self):
        self.connect()
        before = self.svc.catalog.generation
        self.svc.rewire()  # the same login: a read carries on
        self.assertEqual(self.svc.catalog.generation, before)
        settingstab.disconnect(self.svc)
        self.assertGreater(self.svc.catalog.generation, before)

    def test_start_upload_now_has_to_be_pressed_again(self):
        self.refused_list()
        self.svc.setup.uploads_started = {"t": NOW}
        self.assertEqual(self.post("library/forget")[0], 200)
        self.assertFalse(setupcheck.SetupState.load(Path(self.svc.data)).started)

    def test_earlier_uploads_do_not_count_as_the_press_afterwards(self):
        self.refused_list()
        self.add_file("done.jpg", STATUS.UPLOADED)
        self.post("library/forget")
        setuptab.page(self.svc, NOW)
        self.assertFalse(self.svc.setup.started)

    def test_an_interrupted_upload_becomes_a_problem(self):
        self.refused_list()
        self.add_file("half.jpg", STATUS.UPLOADING)
        self.post("library/forget")
        row = self.con.execute("SELECT status, reason FROM files WHERE name = 'half.jpg'").fetchone()
        self.assertEqual(tuple(row), (STATUS.PROBLEM, REASON.INTERRUPTED))

    def add_file(self, name, status):
        with self.svc.db.transaction() as con:
            con.execute("INSERT OR IGNORE INTO folders (id, path, mode, added_t) VALUES (900, 'x', 0, 1)")
            con.execute("INSERT OR IGNORE INTO dirs (id, folder_id, path) VALUES (900, 900, '')")
            con.execute("INSERT INTO files (dir_id, name, size, mtime, sha1, status, status_t) VALUES (900, ?, 1, 1, ?, ?, 1)",
                        (name, b"x" * 20, status))


class WhichComputersCount(unittest.TestCase):
    def peer(self, computer, nsid, seen):
        p = mock.Mock(id=computer)
        p.hb.account_nsid, p.hb.last_seen_t = nsid, seen
        return p

    def test_not_forgotten_and_seen_in_the_last_thirty_days(self):
        peers = [self.peer("me", "mine", NOW), self.peer("new", "a", NOW - shared.INACTIVE_S + 1),
                 self.peer("old", "b", NOW - shared.INACTIVE_S), self.peer("gone", "c", NOW),
                 self.peer("blank", None, NOW)]
        self.assertEqual(shared.accounts_in_use(peers, "me", NOW, {"gone"}), ["a"])


class StartToUpload(JobsBase):
    """The real Setup steps, from ready, through **Start upload now**, to an upload."""
    items = [listed(1)]

    def test_nothing_is_claimed_before_the_press_and_the_photo_is_uploaded_after_it(self):
        with mock.patch.object(S, "REQUIRE_SETUP", True), mock.patch.object(setupcheck, "ffmpeg_ready", return_value=True):
            s = self.build()
            self.add_folder()
            self.make("a.jpg")
            self.settings.set("name", "Desk", NOW)
            s.setup.drive_test = {"ok": True, "state": "ok", "location": str(self.gdrive), "path": "first"}
            self.tick("catalog")
            self.tick("watcher")
            s._setup_gate = None
            s._refresh_pauses()
            self.assertEqual(s._pause_state["setup"], setuptab.READY_TO_START)
            self.tick("uploader")
            self.assertEqual(self.status("a.jpg"), STATUS.QUEUED)

            setuptab.start_uploading(s, NOW)
            s._setup_gate = None
            s._refresh_pauses()
            self.assertIsNone(s.engine.pause_reason())
            self.later("uploader", NOW + 60)
            t = self.later("uploader", NOW + CLAIM_WAIT + 600)
            self.assertEqual(s.upload_step(t).kind, "uploaded")
            self.assertEqual(len(self.lib.uploads), 1)


class ThePage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "ui").mkdir()
        self.write("<style>\n@@STYLE@@\n</style><script>\n@@SCRIPT@@\n</script>\n", "page.html", ".")
        for name in (server.STYLE,) + server.SCRIPTS:
            self.write(f"/* {name} */\n", name)

    def write(self, text, name, folder="ui", encoding="utf-8"):
        (self.root / folder / name).write_text(text, encoding=encoding)

    def test_a_byte_order_mark_in_a_piece_is_dropped(self):
        self.write(":root {}\n", server.STYLE, encoding="utf-8-sig")
        self.assertNotIn(b"\xef\xbb\xbf", server.assemble_page(self.root / "page.html"))

    def test_a_piece_that_is_not_utf8_is_named(self):
        (self.root / "ui" / "overview.js").write_bytes(b"// caf\xe9\n")
        with self.assertRaisesRegex(ValueError, "overview.js"):
            server.assemble_page(self.root / "page.html")

    def test_it_stays_as_it_was_when_the_server_started(self):
        dash = server.Dashboard(lambda: {}, ports=[0], page=self.root / "page.html")
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.assertIsNotNone(dash.start())
        self.addCleanup(dash.stop)
        before = dash.page_bytes()
        self.write("/* pulled */\n", "app.js")
        self.assertEqual(dash.page_bytes(), before)


if __name__ == "__main__":
    unittest.main()
