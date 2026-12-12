"""Step 9d-3: the Flickr key, connecting and the library read in Setup (decisions #138, #139). Flickr is faked."""
import json
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_backuptab import TabData
from test_services import NOW

from flickrcommon import flickrclient as fc
from flickrsync import config, flickr, setupflickr, setuptab

KEY, SECRET = "0123456789abcdef0123456789ab3f9a", "fedcba9876543210"
NSID = "11111111@N00"


class Fake:
    """What the login needs of a Flickr client."""
    fail = None  #: raised by the next login step
    nsid = NSID

    def __init__(self, login, **kw):
        self.login = login

    def _check(self):
        if Fake.fail is not None:
            raise Fake.fail

    def request_token(self, callback):
        self._check()
        return "rt", "rs"

    def authorize_url(self, token, perms):
        return f"https://www.flickr.com/services/oauth/authorize?oauth_token={token}&perms={perms}"

    def access_token(self, token, secret, verifier):
        self._check()
        return {"oauth_token": "TOKEN", "oauth_token_secret": "TSECRET", "user_nsid": Fake.nsid, "username": "Pat"}

    def call(self, method, params=None, **kw):
        if method != flickr.TEST_LOGIN:
            raise fc.TransientError("the library is not faked here")
        return {"user": {"id": Fake.nsid, "username": {"_content": "Pat"}}}

    def head_size(self, url):
        return None


class Setup(TabData):
    login = False

    def setUp(self):
        super().setUp()
        Fake.fail, Fake.nsid = None, NSID
        self.svc._client_factory = Fake

    def page(self):
        return setuptab.page(self.svc, NOW)["flickr"]

    def post(self, path, body=None):
        return self.call("POST", "/api/setup/" + path, body or {})

    def connect(self):
        self.assertEqual(self.post("key", {"key": KEY, "secret": SECRET})[0], 200)
        status, body = self.post("connect")
        self.assertEqual(status, 200)
        self.assertIn("perms=write", body["url"])
        return self.post("connect/finish", {"code": "123-456-789"})


class Key(Setup):
    def test_it_is_checked_saved_and_only_its_last_four_come_back(self):
        self.assertEqual(self.post("key", {"key": f" {KEY} ", "secret": SECRET})[0], 200)
        self.assertEqual(config.load_login(Path(self.svc.data)).api_key, KEY)
        self.assertEqual(self.page()["key_tail"], "3f9a")
        whole = json.dumps(self.call("GET", "/api/setup")[1])
        self.assertNotIn(KEY, whole)
        self.assertNotIn(SECRET, whole)

    def test_a_refused_key_and_a_dead_connection_save_nothing(self):
        for failure, words in ((fc.HttpError(401, "no"), "didn't accept"), (fc.TransientError("down"), "connection"),
                               (fc.HttpError(502, "bad"), "connection")):
            Fake.fail = failure
            status, body = self.post("key", {"key": KEY, "secret": SECRET})
            self.assertEqual(status, 400)
            self.assertIn(words, body["error"])
            self.assertIsNone(config.load_login(Path(self.svc.data)))
        for bad in ({}, {"key": KEY}, {"key": 5, "secret": SECRET}, {"key": "a b c d e f", "secret": SECRET}):
            self.assertEqual(self.post("key", bad)[0], 400, bad)

    def test_a_new_key_drops_the_login_and_the_same_key_keeps_it(self):
        self.connect()
        self.post("key", {"key": KEY, "secret": SECRET})
        self.assertTrue(self.page()["connected"])
        self.post("key", {"key": "a" * 32, "secret": SECRET})
        self.assertFalse(self.page()["connected"])


class Connect(Setup):
    def test_connecting_saves_the_account_and_never_sends_a_token_to_the_page(self):
        self.assertEqual(self.connect()[0], 200)
        d = self.page()
        self.assertEqual((d["connected"], d["name"], d["nsid"], d["approve_url"]), (True, "Pat", NSID, None))
        self.assertNotIn("TSECRET", json.dumps(self.call("GET", "/api/setup")[1]))
        self.assertEqual(self.svc.catalog.meta("account_nsid"), NSID)

    def test_the_order_and_a_wrong_code(self):
        self.assertEqual(self.post("connect")[0], 400)  # no key yet
        self.post("key", {"key": KEY, "secret": SECRET})
        self.assertEqual(self.post("connect/finish", {"code": "123456"})[0], 400)  # not started
        self.post("connect")
        Fake.fail = fc.HttpError(401, "bad verifier")
        status, body = self.post("connect/finish", {"code": "123456"})
        self.assertIn("code wasn't accepted", body["error"])
        self.assertIsNotNone(self.page()["approve_url"])  # can be typed again
        self.post("connect/cancel")
        self.assertIsNone(self.page()["approve_url"])

    def test_a_different_account_from_the_other_computers_is_refused(self):
        peer = mock.Mock(id="other")
        peer.hb.account_nsid = "22222222@N00"
        peer.hb.last_seen_t = NOW
        with mock.patch.object(setuptab, "_peers", return_value=[peer]):
            status, body = self.connect()
        self.assertEqual(status, 400)
        self.assertEqual(body["mismatch"]["others"], ["22222222@N00"])
        self.assertEqual(body["mismatch"]["nsid"], NSID)
        self.assertFalse(config.load_login(Path(self.svc.data)).connected)

    def test_a_connected_computer_is_told_who_is_on_another_account(self):
        self.connect()
        self.assertIsNone(self.page()["other"])
        peer = mock.Mock(id="other")
        peer.hb.name, peer.hb.account_nsid, peer.hb.last_seen_t = "LAPTOP", "22222222@N00", NOW
        with mock.patch.object(setuptab, "_peers", return_value=[peer]):
            self.assertEqual(self.page()["other"], {"name": "LAPTOP", "nsid": "22222222@N00"})

    def test_another_account_than_the_library_list_is_refused(self):
        self.connect()
        self.post("key", {"key": "a" * 32, "secret": SECRET})
        Fake.nsid = "33333333@N00"
        self.post("connect")
        status, body = self.post("connect/finish", {"code": "123456"})
        self.assertEqual((status, body["mismatch"]["peers"]), (400, False))

    def test_forget_library_list_only_when_the_list_alone_is_in_the_way(self):
        self.assertEqual(self.post("library/forget")[0], 400)
        self.connect()
        self.svc.catalog.set_meta("full_read_t", NOW)
        self.post("key", {"key": "a" * 32, "secret": SECRET})
        peer = mock.Mock(id="other")
        peer.hb.account_nsid = NSID
        peer.hb.last_seen_t = NOW
        Fake.nsid = "33333333@N00"
        with mock.patch.object(setuptab, "_peers", return_value=[peer]):
            self.post("connect")
            self.assertTrue(self.post("connect/finish", {"code": "123456"})[1]["mismatch"]["peers"])
        self.assertEqual(self.post("library/forget")[0], 400)  # the other computers use that account
        self.assertTrue(self.svc.catalog.ready)
        self.post("connect")
        self.post("connect/finish", {"code": "123456"})
        self.assertEqual(self.post("library/forget")[0], 200)
        self.assertFalse(self.svc.catalog.ready)
        self.assertIsNone(self.svc.catalog.meta("account_nsid"))
        self.post("connect")
        self.assertEqual(self.post("connect/finish", {"code": "123456"})[0], 200)


class Library(Setup):
    def test_waiting_reading_failed_and_done(self):
        self.svc.engine.stop()  # its library read would fail on its own and say why
        self.assertEqual(self.page()["library"], {"state": "waiting"})
        self.assertEqual(self.post("library/retry")[0], 400)
        self.connect()
        job = self.svc.engine.job("library-first")
        with mock.patch.object(job, "failures", 0):
            self.svc.catalog.progress = {"done": 500, "total": 2000, "since": NOW - 60}
            self.assertEqual(setupflickr.library(self.svc, NOW),
                             {"state": "reading", "done": 500, "total": 2000, "left_s": 180})
            self.svc.catalog.progress = None
        job.failures = 1
        self.assertEqual(setupflickr.library(self.svc, NOW), {"state": "failed", "why": "other"})
        self.assertEqual(self.post("library/retry")[0], 200)
        self.svc.catalog.set_meta("full_read_t", NOW)
        self.assertEqual(setupflickr.library(self.svc, NOW)["state"], "done")

    def test_the_first_read_reports_its_progress(self):
        seen = []

        def page_of(client, page=1, totals=None, **kw):
            if totals is not None:
                totals.append(1000)
            seen.append(dict(self.svc.catalog.progress))
            return [], 2

        with mock.patch.object(flickr, "get_photos_page", page_of):
            self.svc.catalog.read_all(object(), NOW)
        self.assertEqual(seen[-1]["total"], 1000)
        self.assertIsNone(self.svc.catalog.progress)
        self.assertEqual(self.svc.catalog.meta("source"), "flickr")

    def test_done_says_where_the_list_came_from(self):
        self.svc.engine.stop()  # its heartbeat job would replace the computers this test pretends to see
        self.svc.catalog.set_meta("full_read_t", NOW)

        def came_from(stored):
            if stored is not None:
                self.svc.catalog.set_meta("source", stored)
            got = setupflickr.library(self.svc, NOW)
            return got["source"], got["computer"]

        self.assertEqual(came_from(None), (None, None))  # a list from before this was remembered
        laptop = mock.Mock(id="bbbbbb")
        laptop.hb.name = "Laptop"
        self.svc.peer_info = [laptop]
        self.assertEqual(came_from("flickr"), ("flickr", None))
        self.assertEqual(came_from("shared:bbbbbb"), ("shared", "Laptop"))
        self.assertEqual(came_from("package:cccccc"), ("package", None))  # a computer we don't hear from
        self.assertEqual(came_from("shared:" + self.svc.me), (None, None))  # our own list, after a recovery
        self.svc.catalog.forget()
        self.assertIsNone(self.svc.catalog.meta("source"))


if __name__ == "__main__":
    unittest.main()
