"""FlickrSync's Flickr layer: allowlist, write-only permission, paging, upload fields."""
import io
import unittest
import urllib.parse

import support  # noqa: F401
from flickrcommon import flickrclient as C
from flickrsync import config, flickr
from test_flickrclient import ClientTestBase, KEY, SECRET, TOKEN, TOKEN_SECRET


class Mixin:
    def fclient(self):
        login = config.Login(api_key=KEY, api_secret=SECRET, token=TOKEN, token_secret=TOKEN_SECRET)
        c = flickr.new_client(login, endpoints=self.endpoints, clock=self.clock, sleep=self.sleeps.append,
                              on_call=self.counted.append)
        self.addCleanup(c.close)
        return c


class AllowlistTest(Mixin, ClientTestBase):
    def test_exact_list(self):
        self.assertEqual(flickr.ALLOWED, {"flickr.test.login", "flickr.people.getPhotos", C.UPLOAD})
        self.assertEqual(flickr.PERMISSION, "write")

    def test_everything_else_refused_before_sending(self):
        c = self.fclient()
        for name in ["flickr.photos.delete", "flickr.photos.setMeta", "flickr.photosets.create",
                     "flickr.photos.addTags", "flickr.photos.replace"]:
            with self.assertRaises(C.NotAllowed):
                c.call(name)
        self.assertEqual(self.srv.requests, [])
        self.assertEqual(self.counted, [])

    def test_login_asks_for_write(self):
        c = self.fclient()
        url = c.authorize_url("rt", flickr.PERMISSION)
        self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["perms"], ["write"])

    def test_a_delete_grant_is_refused(self):
        c = self.fclient()
        self.srv.reply(200, b"oauth_token=a&oauth_token_secret=b&perms=delete")
        with self.assertRaises(C.FlickrClientError):
            flickr.finish_login(c, "rt", "rs", "v")


class ReadTest(Mixin, ClientTestBase):
    def test_test_login(self):
        c = self.fclient()
        self.srv.reply_json({"stat": "ok", "user": {"id": "1@N01", "username": {"_content": "me"}}})
        self.assertEqual(flickr.test_login(c), ("1@N01", "me"))

    def test_page_parsing_and_window(self):
        c = self.fclient()
        self.srv.reply_json({"stat": "ok", "photos": {"pages": "3", "photo": [
            {"id": "42", "title": "t", "datetaken": "2020-01-02 03:04:05", "dateupload": "1600000000",
             "o_width": "4000", "o_height": 3000, "originalformat": "jpg", "media": "photo",
             "machine_tags": "flickrsync:sha1=ab", "url_o": "https://live.staticflickr.com/x_o.jpg"},
            {"title": "no id"}]}})
        items, pages = flickr.get_photos_page(c, 2, min_upload=100, max_upload=200)
        self.assertEqual(pages, 3)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], 42)
        self.assertEqual((items[0]["width"], items[0]["height"], items[0]["uploaded"]), (4000, 3000, 1600000000))
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.srv.requests[0]["path"]).query)
        self.assertEqual(q["method"], ["flickr.people.getPhotos"])
        self.assertEqual((q["page"], q["per_page"], q["min_upload_date"], q["max_upload_date"]),
                         (["2"], ["500"], ["100"], ["200"]))
        self.assertEqual(q["user_id"], ["me"])


class UploadFieldsTest(Mixin, ClientTestBase):
    def test_fields(self):
        p = flickr.upload_params(privacy="friends_family", tags=["trip", "new year"], sha1_hex="ab12",
                                 computer_name="Desk PC")
        self.assertEqual((p["is_public"], p["is_friend"], p["is_family"]), (0, 1, 1))
        self.assertEqual(p["tags"], 'trip "new year" flickrsync:sha1=ab12 "flickrsync:by=Desk PC"')
        pub = flickr.upload_params(privacy="public", tags=[], sha1_hex="a", computer_name="x")
        self.assertEqual(pub["is_public"], 1)
        with self.assertRaises(ValueError):
            flickr.upload_params(privacy="everyone", tags=[], sha1_hex="a", computer_name="x")

    def test_upload_goes_through(self):
        c = self.fclient()
        self.srv.reply(200, b'<?xml version="1.0"?><rsp stat="ok"><photoid>777</photoid></rsp>')
        data = b"x" * 1000
        got = flickr.upload(c, io.BytesIO(data), len(data), "a.jpg",
                            flickr.upload_params(privacy="private", tags=[], sha1_hex="a", computer_name="x"))
        self.assertEqual(got, 777)
        self.assertEqual(self.counted, [C.UPLOAD])


if __name__ == "__main__":
    unittest.main()
