"""Step 9e-1: FlickrSync's local API for other apps (flickrsync/localapi.py), through real services and real HTTP."""
import http.client
import json
import unittest
from types import SimpleNamespace
from unittest import mock

import support  # noqa: F401

from test_services import Base, NOW, NSID

from cedarwoodcommon.volumes import VolumeInfo
from flickrsync import localapi
from flickrsync.db import HOW, MODE, REASON, STATUS, pack_ids

VOL = "9C2E-11F0"
CLIENT = "LocalPhotoApp"


class ApiBase(Base):
    def setUp(self):
        super().setUp()
        self.svc = self.build(serve=True, dashboard_ports=[0])
        self.svc.volume_for = lambda root: VolumeInfo(VOL, "Test", "NTFS", False, "/w")
        self.svc.catalog.set_meta("full_read_t", NOW)
        self.svc.start()
        self.svc.engine.stop()  # the tests set what the engine reads (an Uploading row would be made a Problem)
        self.port = self.svc.dashboard.port
        con = self.svc.db.con
        self.folder = con.execute("INSERT INTO folders (path, vol, mode, added_t, scan_t) VALUES (?,?,?,?,?)",
                                  ("/w/photos", VOL, MODE.WATCHED, NOW - 1000, NOW - 60)).lastrowid

    def raw(self, method, path, body=None, headers=None, token=None, app=CLIENT, host=None):
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if app:
            h[localapi.CLIENT_HEADER] = app
        if token:
            h["Authorization"] = "Bearer " + token
        data = None
        if method == "POST":
            h["Content-Type"] = "application/json"
            data = json.dumps(body if body is not None else {})
        h.update(headers or {})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            raw = r.read()
            return r.status, dict(r.getheaders()), (json.loads(raw) if raw else None)
        finally:
            c.close()

    def pair(self, choice="allow", wants=("check", "upload"), app=CLIENT):
        status, _h, body = self.raw("POST", "/api/v1/pair", {"app": app, "name": "Local photo app", "version": "0.1.0",
                                                          "wants": list(wants)}, app=app)
        self.assertEqual((status, body["state"]), (200, "pending"))
        self.svc.local_api.polls = localapi.common.RateLimiter(1000, 1000)  # the test polls faster than an app may
        if choice:
            self.assertTrue(self.svc.local_api.answer(body["pairing_id"], choice))
        status, _h, got = self.raw("GET", "/api/v1/pair/" + body["pairing_id"], app=app)
        self.assertEqual(status, 200)
        return body["pairing_id"], got

    def token(self, **kw):
        return self.pair(**kw)[1]["token"]

    def file(self, name, status, *, size=1000, mtime=5, sub="", **cols):
        con = self.svc.db.con
        row = con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", (self.folder, sub)).fetchone()
        dir_id = row[0] if row else con.execute("INSERT INTO dirs (folder_id, path) VALUES (?,?)", (self.folder, sub)).lastrowid
        keys = ["dir_id", "name", "size", "mtime", "status", "status_t"] + list(cols)
        con.execute(f"INSERT INTO files ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                    [dir_id, name, size, mtime, status, NOW] + list(cols.values()))
        return con.execute("SELECT id FROM files WHERE dir_id = ? AND name = ?", (dir_id, name)).fetchone()[0]


class TestPairing(ApiBase):
    def test_the_whole_pairing(self):
        status, _h, body = self.raw("POST", "/api/v1/pair", {"app": CLIENT, "name": "Local photo app", "version": "0.1.0",
                                                           "wants": ["check", "upload"]})
        pid = body["pairing_id"]
        sec = self.svc.local_api.pairing_section()
        self.assertEqual([(p["id"], p["wants"]) for p in sec["pending"]], [(pid, ["check", "upload"])])
        self.assertEqual(self.raw("GET", "/api/v1/pair/" + pid)[2], {"state": "pending"})
        self.assertTrue(self.svc.local_api.answer(pid, "allow"))
        status, _h, got = self.raw("GET", "/api/v1/pair/" + pid)
        self.assertEqual((got["state"], got["allowed"]), ("approved", ["check", "upload"]))
        token = got["token"]
        self.assertEqual(self.raw("GET", "/api/v1/status", token=token)[0], 200)
        self.assertEqual(self.raw("GET", "/api/v1/pair/" + pid)[2], {"state": "expired"})  # handed out once

    def test_only_a_hash_of_the_token_is_stored(self):
        token = self.token()
        rows = self.svc.db.con.execute("SELECT app, token_hash FROM api_apps").fetchall()
        self.assertEqual([r[0] for r in rows], [CLIENT])
        self.assertNotIn(token.encode(), bytes(rows[0][1]))
        self.assertEqual(bytes(rows[0][1]), localapi.common.hash_token(token))

    def test_deny_gives_no_token_and_check_only_cannot_upload(self):
        _pid, got = self.pair("deny")
        self.assertEqual(got, {"state": "denied"})
        self.assertEqual(self.svc.db.con.execute("SELECT count(*) FROM api_apps").fetchone()[0], 0)
        _pid, got = self.pair("check")
        self.assertEqual(got["allowed"], ["check"])
        self.assertEqual(self.raw("GET", "/api/v1/status", token=got["token"])[2]["allowed"], ["check"])

    def test_an_app_allowed_only_to_upload_cannot_check(self):
        token = self.token(wants=("upload",))
        status, _h, body = self.raw("GET", "/api/v1/status", token=token)
        self.assertEqual((status, body["error"]), (403, "not_allowed"))

    def test_revoking_ends_the_token(self):
        token = self.token()
        self.assertTrue(self.svc.local_api.revoke(CLIENT))
        self.assertEqual(self.raw("GET", "/api/v1/status", token=token)[0], 401)
        self.assertFalse(self.svc.local_api.revoke(CLIENT))

    def test_a_token_belongs_to_its_app(self):
        token = self.token()
        self.assertEqual(self.raw("GET", "/api/v1/status", token=token, app="OtherApp")[0], 401)

    def test_dashboard_routes_over_http(self):
        pid = self.raw("POST", "/api/v1/pair", {"app": CLIENT, "name": "X", "version": "1", "wants": ["check"]})[2]["pairing_id"]

        def dash(path, body):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request("POST", path, json.dumps(body), {"Host": f"127.0.0.1:{self.port}", "X-FlickrSync-Dashboard": "1",
                                                      "Content-Type": "application/json"})
            r = c.getresponse()
            out = r.status, json.loads(r.read())
            c.close()
            return out
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/settings", headers={"Host": f"127.0.0.1:{self.port}"})
        page = json.loads(c.getresponse().read())
        c.close()
        self.assertEqual([p["id"] for p in page["pairing"]["pending"]], [pid])
        self.assertEqual(dash("/api/settings/pairing/answer", {"id": pid, "answer": "maybe"})[0], 400)
        self.assertEqual(dash("/api/settings/pairing/answer", {"id": "p_nope", "answer": "allow"})[0], 409)
        self.assertEqual(dash("/api/settings/pairing/answer", {"id": pid, "answer": "allow"})[0], 200)
        self.assertEqual(dash("/api/settings/pairing/answer", {"id": pid, "answer": "deny"})[0], 409)  # already answered
        self.assertEqual(dash("/api/settings/pairing/revoke", {"app": CLIENT})[0], 200)
        self.assertEqual(dash("/api/settings/pairing/revoke", {"app": CLIENT})[0], 409)


class TestChecks(ApiBase):
    def test_refused_before_anything_runs(self):
        token = self.token()
        for kw in (dict(app=None), dict(host="evil.example:80"), dict(headers={"Origin": "http://evil.example"})):
            status, _h, body = self.raw("GET", "/api/v1/status", token=token, **kw)
            self.assertEqual((status, body["error"]), (400, "bad_request"), kw)
        status, _h, body = self.raw("POST", "/api/v1/files/lookup", {"files": []}, token=token, headers={"Content-Type": "text/plain"})
        self.assertEqual(status, 400)

    def test_no_token_is_401(self):
        self.assertEqual(self.raw("GET", "/api/v1/status")[0], 401)
        self.assertEqual(self.raw("GET", "/api/v1/status", token="nonsense")[0], 401)

    def test_a_token_does_not_open_the_dashboard(self):
        token = self.token()
        # The dashboard's own routes still want the dashboard's header, whatever else is sent.
        status, _h, _b = self.raw("POST", "/api/pause", {"on": True}, token=token)
        self.assertEqual(status, 400)
        self.assertFalse(self.svc.user_paused)
        for path in ("/api/v1/pause", "/api/v1/settings/save", "/api/v1/uploads/x/y"):
            self.assertEqual(self.raw("POST", path, {}, token=token)[0], 404, path)

    def test_unknown_calls_and_wrong_methods(self):
        token = self.token()
        self.assertEqual(self.raw("GET", "/api/v1/nothing", token=token)[0], 404)
        self.assertEqual(self.raw("POST", "/api/v1/status", {}, token=token)[0], 405)
        self.assertEqual(self.raw("GET", "/api/v1/files/lookup", token=token)[0], 405)

    def test_too_many_calls_get_429_with_retry_after(self):
        token = self.token()
        self.svc.local_api.clock = lambda: 1000.0  # the clock stands still, so the bucket never refills
        codes = [self.raw("GET", "/api/v1/status", token=token) for _ in range(25)]
        self.assertEqual([c[0] for c in codes], [200] * 20 + [429] * 5)  # a burst of 20
        slow = [c for c in codes if c[0] == 429]
        self.assertEqual(slow[0][2]["error"], "slow_down")
        self.assertGreaterEqual(int(slow[0][1]["Retry-After"]), 1)

    def test_five_pairings_wait_and_a_sixth_gets_429(self):
        self.svc.local_api.calls = self.svc.local_api.polls = localapi.common.RateLimiter(1000, 1000)
        for i in range(5):
            app = f"App{i}"
            self.assertEqual(self.raw("POST", "/api/v1/pair", {"app": app, "name": "n", "version": "1", "wants": ["check"]}, app=app)[0], 200)
        status, _h, body = self.raw("POST", "/api/v1/pair", {"app": "App9", "name": "n", "version": "1", "wants": ["check"]}, app="App9")
        self.assertEqual((status, body["error"]), (429, "slow_down"))

    def test_a_broken_body_is_a_400_in_the_apis_words(self):
        token = self.token()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v1/files/lookup", "{not json", {"Host": f"127.0.0.1:{self.port}", localapi.CLIENT_HEADER: CLIENT,
                                                               "Content-Type": "application/json", "Authorization": "Bearer " + token})
        r = c.getresponse()
        self.assertEqual((r.status, json.loads(r.read())["error"]), (400, "bad_request"))
        c.close()


class TestLimits(ApiBase):
    def post_raw(self, path, length, token=None):
        body = "x" * length if length <= 1 << 16 else "x"  # a big one is refused before its body is read
        h = {"Host": f"127.0.0.1:{self.port}", localapi.CLIENT_HEADER: CLIENT, "Content-Type": "application/json",
             "Content-Length": str(length)}
        if token:
            h["Authorization"] = "Bearer " + token
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("POST", path, body=body, headers=h)
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_a_body_that_is_too_large_is_refused_unread(self):
        token = self.token()
        self.assertEqual(self.post_raw("/api/v1/files/lookup", 5 << 20, token=token)[0], 413)
        status, body = self.post_raw("/api/v1/pair", 5000)  # a pairing request is tiny
        self.assertEqual((status, body["error"]), (413, "bad_request"))
        status, body = self.post_raw("/api/v1/files/lookup", 5 << 20, token=token)
        self.assertEqual(body["error"], "too_many_files")

    def test_nobody_without_a_token_makes_us_read_a_body(self):
        self.assertEqual(self.post_raw("/api/v1/files/lookup", 3 << 20)[0], 401)  # the token is checked first
        reads = []
        real = localapi.LocalApi.call
        with mock.patch.object(localapi.LocalApi, "call", lambda *a, **k: reads.append(1) or real(*a, **k)):
            self.post_raw("/api/v1/files/lookup", 10)
        self.assertEqual(reads, [])

    def test_no_length_is_411(self):
        token = self.token()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest("POST", "/api/v1/files/lookup")
        for k, v in {"Host": f"127.0.0.1:{self.port}", localapi.CLIENT_HEADER: CLIENT, "Content-Type": "application/json",
                     "Authorization": "Bearer " + token}.items():
            c.putheader(k, v)
        c.endheaders()
        r = c.getresponse()
        self.assertEqual(r.status, 411)
        c.close()

    def test_a_deeply_nested_body_is_a_400_not_a_crash(self):
        token = self.token()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v1/files/lookup", "[" * 200000, {"Host": f"127.0.0.1:{self.port}", localapi.CLIENT_HEADER: CLIENT,
                                                                "Content-Type": "application/json", "Authorization": "Bearer " + token})
        r = c.getresponse()
        self.assertEqual((r.status, json.loads(r.read())["error"]), (400, "bad_request"))
        c.close()

    def test_pairing_polls_are_limited(self):
        self.svc.local_api.clock = lambda: 1000.0
        pid = self.raw("POST", "/api/v1/pair", {"app": CLIENT, "name": "n", "version": "1", "wants": ["check"]})[2]["pairing_id"]
        codes = [self.raw("GET", "/api/v1/pair/" + pid)[0] for _ in range(5)]
        self.assertEqual(codes, [200, 200, 200, 429, 429])  # a burst of 3

    def test_a_second_request_from_the_same_app_replaces_the_first(self):
        self.svc.local_api.polls = localapi.common.RateLimiter(1000, 1000)
        ask = lambda: self.raw("POST", "/api/v1/pair", {"app": CLIENT, "name": "n", "version": "1", "wants": ["check"]})[2]["pairing_id"]
        first, second = ask(), ask()
        self.assertEqual([p["id"] for p in self.svc.local_api.pairing_section()["pending"]], [second])
        self.assertEqual(self.raw("GET", "/api/v1/pair/" + first)[2], {"state": "expired"})
        self.assertFalse(self.svc.local_api.answer(first, "allow"))

    def test_a_request_expires_after_ten_minutes(self):
        now = [1000.0]
        self.svc.local_api.clock = lambda: now[0]
        self.svc.local_api.polls = localapi.common.RateLimiter(1000, 1000)
        pid = self.raw("POST", "/api/v1/pair", {"app": CLIENT, "name": "n", "version": "1", "wants": ["check"]})[2]["pairing_id"]
        now[0] += 599
        self.assertEqual(self.raw("GET", "/api/v1/pair/" + pid)[2], {"state": "pending"})
        now[0] += 2
        self.assertEqual(self.raw("GET", "/api/v1/pair/" + pid)[2], {"state": "expired"})
        self.assertEqual(self.svc.local_api.pairing_section()["pending"], [])

    def test_the_21st_app_cannot_be_allowed_and_the_user_is_told(self):
        api = self.svc.local_api
        for i in range(20):
            pid = api.book.request({"app": f"App{i}", "name": "n", "version": "1", "wants": ["check"]}, f"App{i}", int(api.clock()))["pairing_id"]
            self.assertTrue(api.answer(pid, "allow"))
        pid = self.raw("POST", "/api/v1/pair", {"app": "App99", "name": "n", "version": "1", "wants": ["check"]}, app="App99")[2]["pairing_id"]
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/settings/pairing/answer", json.dumps({"id": pid, "answer": "allow"}),
                  {"Host": f"127.0.0.1:{self.port}", "X-FlickrSync-Dashboard": "1", "Content-Type": "application/json"})
        r = c.getresponse()
        status, body = r.status, json.loads(r.read())
        c.close()
        self.assertEqual(status, 409)
        self.assertIn("revoke", body["error"])
        self.assertEqual([p["id"] for p in api.pairing_section()["pending"]], [pid])  # still waiting, so the user can revoke one


class TestStatus(ApiBase):
    def test_status_says_how_things_are(self):
        token = self.token()
        status, _h, body = self.raw("GET", "/api/v1/status", token=token)
        self.assertEqual(status, 200)
        self.assertEqual((body["api"], body["state"], body["uploads_allowed"], body["account_nsid"]), (1, "running", True, NSID))
        self.assertEqual(body["allowed"], ["check", "upload"])
        self.svc.set_user_pause(True)
        body = self.raw("GET", "/api/v1/status", token=token)[2]
        self.assertEqual((body["state"], body["uploads_allowed"]), ("paused", False))
        self.svc.set_user_pause(False)
        self.svc.uploader = mock.Mock(block="Flickr says the upload limit is reached")
        body = self.raw("GET", "/api/v1/status", token=token)[2]
        self.assertEqual((body["state"], body["uploads_allowed"]), ("paused", False))
        self.svc.uploader = None
        self.svc.catalog.set_meta("full_read_t", None)
        body = self.raw("GET", "/api/v1/status", token=token)[2]
        self.assertEqual((body["state"], body["uploads_allowed"]), ("recovering", False))


    def test_setup_state(self):
        token = self.token()
        with mock.patch("flickrsync.views.status", return_value={"kind": "setup", "text": "Setup not finished"}):
            body = self.raw("GET", "/api/v1/status", token=token)[2]
        self.assertEqual((body["state"], body["uploads_allowed"]), ("setup", False))


class TestLookup(ApiBase):
    def lookup(self, files, token=None, **kw):
        return self.raw("POST", "/api/v1/files/lookup", {"files": files, **kw}, token=token or self.token_)

    def setUp(self):
        super().setUp()
        self.token_ = self.token()

    def ask(self, name, size=1000, mtime=5, vol=VOL, path=None):
        status, _h, body = self.lookup([{"vol": vol, "path": path or "photos/" + name, "size": size, "mtime": mtime}])
        self.assertEqual(status, 200, body)
        return body["results"][0]

    def test_every_state_a_known_file_can_be_in(self):
        self.file("up.jpg", STATUS.UPLOADED, flickr_id=777, how=HOW.strong)
        self.file("on.jpg", STATUS.SKIPPED, reason=REASON.ON_FLICKR, how=HOW.exact, flickr_id=778)
        self.file("q.jpg", STATUS.QUEUED)
        self.file("p.jpg", STATUS.PENDING)
        self.file("u.jpg", STATUS.UPLOADING)
        self.file("r.jpg", STATUS.REVIEW)
        self.file("d.jpg", STATUS.SKIPPED, reason=REASON.DELETED, flickr_id=779)
        self.file("e.jpg", STATUS.SKIPPED, reason=REASON.EMPTY)
        self.file("c.jpg", STATUS.SKIPPED, reason=REASON.CLAIMED_BY_OTHER)
        fid = self.file("m.jpg", STATUS.SKIPPED, reason=REASON.POSSIBLE_MATCH, flickr_id=780)
        self.svc.db.con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?,?,?,?)", (fid, NOW, 1, pack_ids([780, 781])))
        self.file("x.jpg", STATUS.PROBLEM)
        got = self.ask("up.jpg")
        self.assertEqual((got["state"], got["flickr_id"], got["how"]), ("on_flickr", "777", "strong"))
        self.assertEqual(got["url"], f"https://www.flickr.com/photos/{NSID}/777")
        self.assertEqual(got["by"], self.svc.computer_name)
        on = self.ask("on.jpg")
        self.assertEqual((on["state"], on["how"], on["flickr_id"]), ("on_flickr", "exact", "778"))
        self.assertNotIn("by", on)  # it was on Flickr already; FlickrSync didn't upload it
        self.assertEqual(self.ask("q.jpg")["state"], "queued")
        self.assertEqual(self.ask("p.jpg")["state"], "queued")
        self.assertEqual(self.ask("c.jpg")["state"], "queued")
        self.assertEqual(self.ask("u.jpg")["state"], "uploading")
        self.assertEqual(self.ask("r.jpg")["state"], "review")
        self.assertEqual(self.ask("d.jpg"), {"i": 0, "state": "deleted_on_flickr", "flickr_id": "779"})
        self.assertEqual(self.ask("e.jpg"), {"i": 0, "state": "skipped", "reason": "empty"})
        self.assertEqual(self.ask("m.jpg"), {"i": 0, "state": "skipped", "reason": "possible_match", "flickr_ids": ["780", "781"]})
        self.assertEqual(self.ask("x.jpg"), {"i": 0, "state": "unknown", "reason": "unreadable"})

    def test_by_names_the_computer_that_uploaded(self):
        self.svc.peer_info = [SimpleNamespace(id="peer1", hb=SimpleNamespace(name="Desk"))]
        self.file("other.jpg", STATUS.SKIPPED, reason=REASON.BY_OTHER, flickr_id=5, peer="peer1")
        self.file("stranger.jpg", STATUS.SKIPPED, reason=REASON.BY_OTHER, flickr_id=6, peer="peer9")  # not in the list
        self.assertEqual(self.ask("other.jpg")["by"], "Desk")
        self.assertNotIn("by", self.ask("stranger.jpg"))

    def test_the_other_skip_reasons(self):
        for name, reason, told in (("big.jpg", REASON.TOO_LARGE, "too_large"), ("fmt.xyz", REASON.UNSUPPORTED, "unsupported_format"),
                                   ("off.jpg", REASON.TYPE_OFF, "unsupported_format"), ("dup.jpg", REASON.LOCAL_COPY, "copy_of_local_file"),
                                   ("same.jpg", REASON.MARKED_SAME, "marked_same")):
            self.file(name, STATUS.SKIPPED, reason=reason)
            self.assertEqual(self.ask(name), {"i": 0, "state": "skipped", "reason": told}, name)

    def test_answers_come_back_in_order_and_unknown_files_are_not_checked(self):
        self.file("a.jpg", STATUS.UPLOADED, flickr_id=1)
        self.file("b.jpg", STATUS.UPLOADED, flickr_id=2, sub="trip")
        status, _h, body = self.lookup([{"vol": VOL, "path": "photos/trip/b.jpg", "size": 1000, "mtime": 5},
                                        {"vol": VOL, "path": "Downloads/random.jpg", "size": 1, "mtime": 1},
                                        {"vol": "OTHER-VOL", "path": "photos/a.jpg", "size": 1000, "mtime": 5},
                                        {"vol": VOL, "path": "photos/a.jpg", "size": 1000, "mtime": 5}])
        self.assertEqual([(r["i"], r["state"]) for r in body["results"]],
                         [(0, "on_flickr"), (1, "unknown"), (2, "unknown"), (3, "on_flickr")])
        self.assertEqual([r.get("reason") for r in body["results"]], [None, "not_checked", "not_checked", None])
        # asked to check them (9e-2b): a file that isn't there, or a drive that isn't connected, is not_found
        status, _h, body = self.lookup([{"vol": VOL, "path": "Downloads/random.jpg", "size": 1, "mtime": 1}], check_unknown=True)
        self.assertEqual(body["results"][0], {"i": 0, "state": "unknown", "reason": "not_found"})

    def test_a_changed_file_is_not_answered_from_the_old_record(self):
        self.file("a.jpg", STATUS.UPLOADED, flickr_id=1)
        self.assertEqual(self.ask("a.jpg")["state"], "on_flickr")
        self.assertEqual(self.ask("a.jpg", size=1001)["state"], "unknown")
        self.assertEqual(self.ask("a.jpg", mtime=6)["state"], "unknown")

    def test_a_path_must_stay_inside_the_volume(self):
        for bad in ("../x.jpg", "/abs.jpg", "a//b.jpg", "a\\b.jpg", "", "a/./b.jpg"):
            status, _h, body = self.lookup([{"vol": VOL, "path": bad, "size": 1, "mtime": 1}])
            self.assertEqual((status, body["error"]), (400, "bad_request"), bad)

    def test_limits_and_bad_input(self):
        f = {"vol": VOL, "path": "photos/a.jpg", "size": 1, "mtime": 1}
        self.assertEqual(self.lookup([f] * 1000)[0], 200)
        status, _h, body = self.lookup([f] * 1001)
        self.assertEqual((status, body["error"]), (413, "too_many_files"))
        for bad in ([{"vol": VOL}], [{"vol": VOL, "path": "a", "size": "1", "mtime": 1}], [{"vol": VOL, "path": "a", "size": -1, "mtime": 1}],
                    [5], [{"vol": "", "path": "a", "size": 1, "mtime": 1}]):
            self.assertEqual(self.lookup(bad)[0], 400, bad)
        self.assertEqual(self.raw("POST", "/api/v1/files/lookup", {"nofiles": 1}, token=self.token_)[0], 400)

    def test_a_lookup_never_changes_anything(self):
        self.file("a.jpg", STATUS.QUEUED)
        before = self.svc.db.con.execute("SELECT count(*), sum(status), sum(status_t), sum(size), sum(mtime) FROM files").fetchone()
        self.lookup([{"vol": VOL, "path": "photos/a.jpg", "size": 1000, "mtime": 5}, {"vol": VOL, "path": "new/b.jpg", "size": 1, "mtime": 1}])
        self.assertEqual(self.svc.db.con.execute("SELECT count(*), sum(status), sum(status_t), sum(size), sum(mtime) FROM files").fetchone(), before)

    def test_only_two_lookups_at_once(self):
        gate = self.svc.local_api.lookups
        with gate:
            with gate:
                status, h, body = self.lookup([])
                self.assertEqual((status, body["error"]), (429, "slow_down"))
                self.assertIn("Retry-After", h)
        self.assertEqual(self.lookup([])[0], 200)

    def test_a_folder_that_is_the_volume_root_answers_too(self):
        self.svc.db.con.execute("UPDATE folders SET path = ? WHERE id = ?", ("/w", self.folder))
        self.file("top.jpg", STATUS.UPLOADED, flickr_id=5)
        self.assertEqual(self.ask("top.jpg", path="top.jpg")["state"], "on_flickr")


if __name__ == "__main__":
    unittest.main()
