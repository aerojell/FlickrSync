"""Step 9f: the whole app through real HTTP, with the real engine and the fake Flickr (never the real API).

One computer is started with its dashboard on. Everything a user or another app does is done over HTTP: the page and
its state, adding a folder, pairing an app, looking files up and asking for an upload. What reaches Flickr is read from
the fake Flickr's list of uploads.
"""
import http.client
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from cedarwoodcommon.volumes import VolumeInfo
from flickrsync import localapi
from flickrsync.db import STATUS
from test_e2e import Computer, OLD, T0
from test_jobs import Library, item
from test_matcher import photo

VOL_LIBRARY = "AAAA-0001"
VOL_DRIVE = "BBBB-0002"
APP = "LocalPhotoApp"


class HttpEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fs-e2e-http-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = self.tmp / "data"
        self.data.mkdir()
        self.gdrive = self.tmp / "gdrive"
        (self.gdrive / "FlickrSync" / "shared").mkdir(parents=True)
        self.photos = self.tmp / "photos"  # a watched folder
        self.drive = self.tmp / "drive"  # a drive the other app asks from (never added as a folder)
        self.photos.mkdir()
        self.drive.mkdir()
        self.lib = Library([item(1)])
        self.computer = Computer(self, self.lib, serve=True, dashboard_ports=[0])
        self.svc = self.computer.svc
        mounts = {str(self.photos): VOL_LIBRARY, str(self.drive): VOL_DRIVE}

        def volume_for(root):
            for mount, vol in mounts.items():
                if str(root).startswith(mount):
                    return VolumeInfo(vol, "Test", "NTFS", False, mount)
            return VolumeInfo("CCCC-0003", "Other", "NTFS", False, str(root))
        self.svc.volume_for = volume_for
        patch = mock.patch("cedarwoodcommon.volumes.mount_roots", lambda: list(mounts))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.computer.shut_down)
        self.svc.start()
        self.port = self.svc.dashboard.port

    # --------------------------------------------------------------------------------------------------- HTTP

    def http(self, method, path, body=None, *, dashboard=True, token=None, host=None, headers=None):
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        data = None
        if method == "POST":
            h["Content-Type"] = "application/json"
            data = json.dumps(body if body is not None else {})
            if dashboard:
                h["X-FlickrSync-Dashboard"] = "1"
        if token:
            h["Authorization"] = "Bearer " + token
            h[localapi.CLIENT_HEADER] = APP
        h.update(headers or {})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            raw = r.read()
            try:
                return r.status, json.loads(raw)
            except ValueError:
                return r.status, raw
        finally:
            c.close()

    def api(self, method, path, body=None, token=None, **kw):
        return self.http(method, "/api/v1/" + path, body, dashboard=False, token=token, **kw)

    def make(self, folder, name, scan):
        p = folder / name
        p.write_bytes(photo(scan=scan))
        os.utime(p, (OLD, OLD))
        return p

    def pair(self):
        status, body = self.http("POST", "/api/v1/pair", {"app": APP, "name": "Local photo app", "version": "0.1",
                                                          "wants": ["check", "upload"]}, dashboard=False,
                                 headers={localapi.CLIENT_HEADER: APP})
        self.assertEqual((status, body["state"]), (200, "pending"))
        # the user answers in the dashboard (Settings), over HTTP
        status, settings = self.http("GET", "/api/settings")
        self.assertEqual([p["id"] for p in settings["pairing"]["pending"]], [body["pairing_id"]])
        self.assertEqual(self.http("POST", "/api/settings/pairing/answer",
                                   {"id": body["pairing_id"], "answer": "allow"})[0], 200)
        self.svc.local_api.polls = localapi.common.RateLimiter(1000, 1000)
        status, got = self.http("GET", "/api/v1/pair/" + body["pairing_id"], dashboard=False,
                                headers={localapi.CLIENT_HEADER: APP})
        self.assertEqual((status, got["state"]), (200, "approved"))
        return got["token"]

    def uploaded(self, n):
        return self.computer.wait(lambda: len(self.lib.uploads) >= n)

    # --------------------------------------------------------------------------------------------------- tests

    def test_the_page_and_state_are_served(self):
        status, page = self.http("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"FlickrSync", page)
        status, state = self.http("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertTrue(state["full"])
        self.assertTrue({"overview", "folders"} <= set(state["sections"]), sorted(state["sections"]))

    def test_a_folder_added_over_http_uploads_once_and_shows_in_the_state(self):
        a = self.make(self.photos, "a.jpg", b"first" * 40)
        before = a.read_bytes()
        status, got = self.http("POST", "/api/folders/add", {"path": str(self.photos), "mode": "watched"})
        self.assertEqual(status, 200, got)
        self.assertTrue(self.uploaded(1), "the photo reaches the fake Flickr")
        self.assertTrue(self.computer.wait(lambda: self.computer.status("a.jpg") == STATUS.UPLOADED))
        self.assertEqual(self.lib.uploads[0][0], "a.jpg")
        self.assertEqual(a.read_bytes(), before)  # the original is untouched
        self.assertEqual(self.http("GET", "/api/state")[1]["sections"]["folders"] is not None, True)
        # adding it again is refused, and a rescan does not upload it again
        self.assertEqual(self.http("POST", "/api/folders/add", {"path": str(self.photos), "mode": "watched"})[0], 400)
        self.computer.wait(lambda: False, 1)
        self.assertEqual(len(self.lib.uploads), 1)

    def test_another_app_pairs_looks_files_up_and_asks_for_an_upload(self):
        a = self.make(self.photos, "a.jpg", b"first" * 40)
        self.http("POST", "/api/folders/add", {"path": str(self.photos), "mode": "watched"})
        self.assertTrue(self.uploaded(1))
        self.assertTrue(self.computer.wait(lambda: self.computer.status("a.jpg") == STATUS.UPLOADED))

        self.assertEqual(self.api("GET", "status", headers={localapi.CLIENT_HEADER: APP})[0], 401)  # no token yet
        token = self.pair()
        status, body = self.api("GET", "status", token=token)
        self.assertEqual((status, body["state"], body["uploads_allowed"]), (200, "running", True))

        # a file FlickrSync uploaded is known; a new one on a drive is not on Flickr
        new = self.make(self.drive, "new.jpg", b"second" * 40)
        folder_vol = self.svc.db.con.execute("SELECT vol FROM folders").fetchone()[0]  # the id the scanner gave it
        files = [{"vol": folder_vol, "path": "a.jpg", "size": a.stat().st_size, "mtime": OLD},
                 {"vol": VOL_DRIVE, "path": "new.jpg", "size": new.stat().st_size, "mtime": OLD}]
        status, body = self.api("POST", "files/lookup", {"files": files, "check_unknown": True}, token=token)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["results"][0]["state"], "on_flickr")
        self.assertEqual(body["results"][1]["state"], "not_on_flickr")
        self.assertEqual(len(self.lib.uploads), 1)  # looking up uploads nothing

        # asking for the new one uploads it, through the normal checks
        status, body = self.api("POST", "uploads", {"files": [files[1]], "note": "Selected in Local photo app"},
                                token=token)
        self.assertEqual((status, body["accepted"], body["rejected"]), (200, [0], []), body)
        self.assertTrue(self.uploaded(2), "the requested file reaches the fake Flickr")
        self.assertEqual(sorted(n for n, _d in self.lib.uploads), ["a.jpg", "new.jpg"])
        status, req = self.api("GET", "uploads/" + body["request_id"], token=token)
        self.assertEqual(status, 200)

        # asking again for what is already on Flickr uploads nothing more
        self.api("POST", "uploads", {"files": [files[0]]}, token=token)
        self.computer.wait(lambda: False, 1)
        self.assertEqual(len(self.lib.uploads), 2)

    def test_the_doors_stay_shut(self):
        self.make(self.photos, "a.jpg", b"first" * 40)
        # a dashboard POST needs the custom header, and the Host must be local
        self.assertEqual(self.http("POST", "/api/folders/add", {"path": str(self.photos), "mode": "watched"},
                                   dashboard=False)[0], 400)
        self.assertEqual(self.http("GET", "/api/state", host="evil.example")[0], 400)
        token = self.pair()
        # a token opens the local API only: no dashboard route, and nothing that changes things
        for path in ("/api/pause", "/api/folders/add", "/api/settings/save"):
            status, _b = self.http("POST", path, {"path": str(self.photos), "mode": "watched"}, dashboard=False,
                                   token=token)
            self.assertIn(status, (400, 401, 403, 404), path)
        for path in ("pause", "settings/save", "folders/add"):
            self.assertIn(self.api("POST", path, {}, token=token)[0], (404, 405))
        self.computer.wait(lambda: False, 1)
        self.assertEqual(self.lib.uploads, [])  # none of it started an upload


if __name__ == "__main__":
    unittest.main()
