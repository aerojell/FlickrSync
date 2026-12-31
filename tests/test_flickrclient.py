"""flickrcommon.flickrclient against a fake HTTP server on 127.0.0.1. Never calls Flickr."""
import collections
import email.parser
import email.policy
import gzip
import http.server
import io
import json
import threading
import unittest
import urllib.parse

import support  # noqa: F401
from flickrcommon import flickrclient as C

KEY, SECRET, TOKEN, TOKEN_SECRET = "key123", "secret456", "tok789", "toksecret"
READS = ["flickr.test.login", "flickr.people.getPhotos"]


class FakeFlickr(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.requests = []
        self.script = collections.deque()  # (status, headers, body)
        self.base = f"http://127.0.0.1:{self.server_address[1]}"

    def handle_error(self, request, client_address):
        pass  # the client hanging up early is part of some tests

    def reply(self, status=200, body=b"", headers=None):
        self.script.append((status, headers or {}, body))

    def reply_json(self, obj, status=200, gz=False, headers=None):
        body = json.dumps(obj).encode()
        h = dict(headers or {})
        if gz:
            body = gzip.compress(body)
            h["Content-Encoding"] = "gzip"
        self.reply(status, body, h)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _handle(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        srv = self.server
        srv.requests.append({"method": self.command, "path": self.path, "headers": dict(self.headers),
                             "body": body, "client": self.client_address})
        status, headers, out = srv.script.popleft() if srv.script else (200, {}, b'{"stat":"ok"}')
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        if "Content-Length" not in headers:
            self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(out)

    do_GET = do_POST = do_HEAD = _handle


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class ClientTestBase(unittest.TestCase):
    def setUp(self):
        self.srv = FakeFlickr()
        self.thread = threading.Thread(target=self.srv.serve_forever, args=(0.02,), daemon=True)
        self.thread.start()
        self.clock = Clock()
        self.sleeps = []
        self.counted = []
        b = self.srv.base
        self.endpoints = C.Endpoints(rest=b + "/services/rest", upload=b + "/services/upload/",
                                     oauth=b + "/services/oauth/", image_hosts=("127.0.0.1",), image_scheme="http")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def client(self, allowed=READS, **kw):
        kw.setdefault("token", TOKEN)
        kw.setdefault("token_secret", TOKEN_SECRET)
        c = C.FlickrClient(KEY, SECRET, allowed=allowed, endpoints=self.endpoints, clock=self.clock,
                           sleep=self.sleeps.append, on_call=self.counted.append, **kw)
        self.addCleanup(c.close)
        return c

    def check_signature(self, method, url, params, token_secret=TOKEN_SECRET):
        params = dict(params)
        sig = params.pop("oauth_signature")
        self.assertEqual(sig, C.hmac_sha1(C.signature_base(method, url, params), SECRET, token_secret))


class AllowlistTest(ClientTestBase):
    def test_no_default_and_no_bad_lists(self):
        with self.assertRaises(TypeError):
            C.FlickrClient(KEY, SECRET)  # allowed is required
        for bad in [[], "flickr.test.login", ["delete"], ["flickr"], [None]]:
            with self.subTest(bad):
                with self.assertRaises((TypeError, ValueError)):
                    C.FlickrClient(KEY, SECRET, allowed=bad)

    def test_refused_before_anything_is_sent(self):
        c = self.client()
        for name in ["flickr.photos.delete", "flickr.photos.setMeta", "flickr.test.login ", C.UPLOAD]:
            with self.subTest(name):
                with self.assertRaises(C.NotAllowed):
                    c.call(name)
        f = io.BytesIO(b"x" * 10)
        with self.assertRaises(C.NotAllowed):
            c.upload(f, 10, "a.jpg", {})
        self.assertEqual(f.tell(), 0)  # the file wasn't even read
        self.assertEqual((self.srv.requests, self.counted), ([], []))

    def test_upload_allowed_only_when_listed(self):
        c = self.client(allowed=[C.UPLOAD])
        with self.assertRaises(C.NotAllowed):
            c.call("flickr.test.login")
        self.assertEqual(self.srv.requests, [])


class OAuthTest(unittest.TestCase):
    def test_known_signature(self):
        # The worked example from Twitter's "Creating a signature" guide (OAuth 1.0a, HMAC-SHA1).
        params = {
            "status": "Hello Ladies + Gentlemen, a signed OAuth request!",
            "include_entities": "true",
            "oauth_consumer_key": "xvz1evFS4wEEPTGEFPHBog",
            "oauth_nonce": "kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg",
            "oauth_signature_method": "HMAC-SHA1",
            "oauth_timestamp": "1318622958",
            "oauth_token": "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb",
            "oauth_version": "1.0",
        }
        base = C.signature_base("post", "https://api.twitter.com/1.1/statuses/update.json", params)
        self.assertTrue(base.startswith("POST&https%3A%2F%2Fapi.twitter.com%2F1.1%2Fstatuses%2Fupdate.json&"
                                        "include_entities%3Dtrue%26oauth_consumer_key"))
        sig = C.hmac_sha1(base, "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw",
                          "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE")
        self.assertEqual(sig, "hCtSmYh+iHYCEqBWrE7C7hYmtUk=")

    def test_base_url_rules(self):
        self.assertEqual(C._base_url("HTTPS://Api.Example.com:443/a?x=1"), "https://api.example.com/a")
        self.assertEqual(C._base_url("http://h:8080/p"), "http://h:8080/p")
        self.assertEqual(C.percent_encode("a b+~*'é"), "a%20b%2B~%2A%27%C3%A9")


class CallTest(ClientTestBase):
    def test_signed_gzip_call_on_one_connection(self):
        c = self.client()
        self.srv.reply_json({"stat": "ok", "user": {"id": "1@N00"}}, gz=True)
        self.srv.reply_json({"stat": "ok", "photos": {"page": 1}})
        self.assertEqual(c.call("flickr.test.login")["user"]["id"], "1@N00")
        c.call("flickr.people.getPhotos", {"user_id": "me", "per_page": 500, "extras": "date_taken,o_dims",
                                           "skip": None})
        r1, r2 = self.srv.requests
        self.assertEqual(r1["headers"]["Accept-Encoding"], "gzip")
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r2["path"]).query, keep_blank_values=True))
        self.assertEqual((q["method"], q["format"], q["nojsoncallback"], q["per_page"]),
                         ("flickr.people.getPhotos", "json", "1", "500"))
        self.assertNotIn("skip", q)
        self.assertEqual((q["oauth_token"], q["oauth_consumer_key"]), (TOKEN, KEY))
        self.check_signature("GET", self.endpoints.rest, q)
        self.assertEqual(r1["client"], r2["client"])  # keep-alive: the same connection
        self.assertEqual(c.pool.opened, 1)
        self.assertEqual(self.counted, READS)

    def test_flickr_error(self):
        c = self.client()
        self.srv.reply_json({"stat": "fail", "code": 98, "message": "Invalid auth token"})
        with self.assertRaises(C.FlickrError) as cm:
            c.call("flickr.test.login")
        self.assertEqual(cm.exception.code, 98)

    def test_a_failure_reply_without_a_usable_code_has_the_unknown_code(self):
        c = self.client()
        for body in ({"stat": "fail"}, {"stat": "fail", "code": "x"}, {"stat": "fail", "code": -3},
                     {"stat": "fail", "code": None, "message": "odd"}):
            self.srv.reply_json(body)
            with self.assertRaises(C.FlickrError) as cm:
                c.call("flickr.test.login")
            self.assertEqual(cm.exception.code, C.UNKNOWN_CODE, body)
        self.srv.reply_json({"stat": "fail", "code": "98", "message": "Invalid auth token"})
        with self.assertRaises(C.FlickrError) as cm:
            c.call("flickr.test.login")
        self.assertEqual(cm.exception.code, 98)  # a number sent as text still counts

    def test_not_logged_in(self):
        c = self.client(token=None, token_secret=None)
        with self.assertRaises(C.FlickrClientError):
            c.call("flickr.test.login")
        self.assertEqual(self.srv.requests, [])

    def test_429_blocks_every_request_until_the_wait_is_over(self):
        c = self.client(allowed=READS + [C.UPLOAD])
        self.srv.reply(429, headers={"Retry-After": "120"})
        with self.assertRaises(C.RateLimited) as cm:
            c.call("flickr.test.login")
        self.assertEqual(cm.exception.retry_after, 120)
        self.assertEqual(len(self.srv.requests), 1)
        self.clock.t += 119
        with self.assertRaises(C.RateLimited):
            c.call("flickr.people.getPhotos")
        with self.assertRaises(C.RateLimited):
            c.upload(io.BytesIO(b""), 0, "a.jpg", {})
        self.assertEqual(len(self.srv.requests), 1)  # nothing sent while blocked
        self.assertEqual(c.blocked_for(), 1)
        self.clock.t += 1
        c.call("flickr.test.login")
        self.assertEqual(len(self.srv.requests), 2)

    def test_429_backoff_doubles_and_resets(self):
        c = self.client()
        waits = []
        for _ in range(3):
            self.srv.reply(429)
            with self.assertRaises(C.RateLimited) as cm:
                c.call("flickr.test.login")
            waits.append(cm.exception.retry_after)
            self.clock.t += cm.exception.retry_after
        self.assertEqual(waits, [60, 120, 240])
        c.call("flickr.test.login")  # a success resets the back-off
        self.srv.reply(429)
        with self.assertRaises(C.RateLimited) as cm:
            c.call("flickr.test.login")
        self.assertEqual(cm.exception.retry_after, 60)

    def test_server_errors_retried_for_reads_only(self):
        c = self.client(allowed=READS + ["flickr.example.write"])
        self.srv.reply(503)
        self.srv.reply(502)
        self.srv.reply_json({"stat": "ok"})
        self.assertEqual(c.call("flickr.test.login"), {"stat": "ok"})
        self.assertEqual(self.sleeps, [1, 2])
        for _ in range(3):
            self.srv.reply(500)
        with self.assertRaises(C.TransientError):
            c.call("flickr.test.login")
        self.srv.requests.clear()
        self.srv.reply(503)
        with self.assertRaises(C.TransientError):
            c.call("flickr.example.write", {"a": "b"}, http_method="POST")
        self.assertEqual(len(self.srv.requests), 1)  # a POST is never retried
        r = self.srv.requests[0]
        self.check_signature("POST", self.endpoints.rest, dict(urllib.parse.parse_qsl(r["body"].decode())))

    def test_bad_replies(self):
        c = self.client()
        self.srv.reply(200, b"<html>")
        with self.assertRaises(C.TransientError):
            c.call("flickr.test.login")
        self.srv.reply(403)
        with self.assertRaises(C.HttpError):
            c.call("flickr.test.login")


class PoolTest(ClientTestBase):
    def test_reply_size_cap(self):
        pool = C.HttpPool()
        self.addCleanup(pool.close)
        self.srv.reply(200, b"x" * 100)
        with self.assertRaises(C.ReplyTooLarge):
            pool.request("GET", self.srv.base + "/big", {}, max_bytes=50)
        self.srv.reply(200, gzip.compress(b"y" * 10_000), {"Content-Encoding": "gzip"})
        with self.assertRaises(C.ReplyTooLarge):  # a small gzip that inflates past the cap
            pool.request("GET", self.srv.base + "/bomb", {}, max_bytes=1000)
        self.srv.reply(200, b"fine")
        self.assertEqual(pool.request("GET", self.srv.base + "/ok", {}).body, b"fine")

    def test_a_failed_request_says_whether_its_connection_was_idle(self):
        pool = C.HttpPool()
        self.addCleanup(pool.close)

        def failure():
            self.srv.reply(200, b"x" * 100)
            with self.assertRaises(C.ReplyTooLarge) as caught:
                pool.request("POST", self.srv.base + "/a", {}, b"xx", max_bytes=50)
            return caught.exception.idle_s

        self.assertIsNone(failure())  # a new connection
        self.srv.reply(200, b"fine")
        pool.request("GET", self.srv.base + "/ok", {})
        self.assertGreaterEqual(failure(), 0.0)

    def test_a_body_that_cannot_be_sent_again_never_goes_on_an_idle_connection(self):
        pool = C.HttpPool()
        self.addCleanup(pool.close)

        def upload():
            pool.request("POST", self.srv.base + "/up", {"Content-Length": "2"}, iter([b"xx"]))

        def get():
            pool.request("GET", self.srv.base + "/api", {})

        get()
        upload()  # not on the connection the GET left idle
        upload()  # ... and doesn't leave one of its own behind
        get()     # other requests still reuse theirs
        ports = [r["client"][1] for r in self.srv.requests]
        self.assertEqual(ports[0], ports[3])
        self.assertEqual(len({ports[0], ports[1], ports[2]}), 3)
        self.assertEqual([len(v) for v in pool._idle.values()], [1])

    def test_only_http(self):
        with self.assertRaises(ValueError):
            C.HttpPool().request("GET", "file:///etc/passwd", {})


class _Reads(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.largest = 0

    def read(self, n=-1):
        self.largest = max(self.largest, n if n is not None and n >= 0 else 1 << 62)
        return super().read(n)


class UploadTest(ClientTestBase):
    def parse_form(self, req):
        raw = b"Content-Type: " + req["headers"]["Content-Type"].encode() + b"\r\n\r\n" + req["body"]
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(raw)
        fields, photo = {}, None
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if name == "photo":
                photo = (part.get_filename(), part.get_payload(decode=True))
            else:
                fields[name] = part.get_payload(decode=True).decode()
        return fields, photo

    def test_streams_the_file_and_signs_the_fields(self):
        c = self.client(allowed=[C.UPLOAD])
        data = bytes(range(256)) * 1200  # 300 KB
        f = _Reads(b"HEADER" + data)
        f.seek(6)
        progress = []
        self.srv.reply(200, b'<?xml version="1.0"?>\n<rsp stat="ok">\n<photoid>53201876543</photoid>\n</rsp>')
        item = c.upload(f, len(data), 'IMG "1".JPG', {"title": "IMG_1", "tags": 'flickrsync:sha1=ab "x"',
                                                     "is_public": 0, "hidden": None},
                        content_type="image/jpeg", on_progress=progress.append)
        self.assertEqual(item, 53201876543)
        self.assertLessEqual(f.largest, 1 << 16)  # read in pieces, never whole
        self.assertEqual(progress[-1], len(data))
        req = self.srv.requests[0]
        self.assertEqual(int(req["headers"]["Content-Length"]), len(req["body"]))
        fields, (filename, payload) = self.parse_form(req)
        self.assertEqual(payload, data)
        self.assertEqual(filename, "IMG _1_.JPG")
        self.assertEqual((fields["title"], fields["is_public"]), ("IMG_1", "0"))
        self.assertNotIn("hidden", fields)
        self.check_signature("POST", self.endpoints.upload, fields)
        self.assertEqual(self.counted, [C.UPLOAD])

    def test_failures(self):
        c = self.client(allowed=[C.UPLOAD])
        self.srv.reply(200, b'<rsp stat="fail"><err code="6" msg="Filesize was too large"/></rsp>')
        with self.assertRaises(C.FlickrError) as cm:
            c.upload(io.BytesIO(b"abc"), 3, "a.jpg", {})
        self.assertEqual(cm.exception.code, 6)
        for body in (b'<rsp stat="fail"/>', b'<rsp stat="fail"><err msg="odd"/></rsp>',
                     b'<rsp stat="fail"><err code="x" msg="odd"/></rsp>'):
            self.srv.reply(200, body)
            with self.assertRaises(C.FlickrError) as cm:
                c.upload(io.BytesIO(b"abc"), 3, "a.jpg", {})
            self.assertEqual(cm.exception.code, C.UNKNOWN_CODE, body)
        with self.assertRaises(C.FlickrClientError):
            c.upload(io.BytesIO(b"ab"), 3, "a.jpg", {})  # the file shrank
        for bad in [{"photo": "x"}, {"oauth_token": "x"}]:
            with self.assertRaises(ValueError):
                c.upload(io.BytesIO(b"abc"), 3, "a.jpg", bad)
        self.srv.reply(503)
        with self.assertRaises(C.TransientError):
            c.upload(io.BytesIO(b"abc"), 3, "a.jpg", {})
        self.assertEqual(self.sleeps, [])  # uploads aren't retried here

    def test_reply_parsing(self):
        self.assertEqual(C.parse_upload_reply(b'<rsp stat="ok"><photoid> 42 </photoid></rsp>'), 42)
        for bad in [b"", b"<rsp stat='ok'/>", b"<html/>", b"not xml"]:
            with self.assertRaises(C.FlickrClientError):
                C.parse_upload_reply(bad)


class HeadSizeTest(ClientTestBase):
    def test_size_and_hosts(self):
        c = self.client()
        self.srv.reply(200, headers={"Content-Length": "6100422"})
        self.assertEqual(c.head_size(self.srv.base + "/4567/40112233445_0f0e0d0c0b_o.jpg"), 6100422)
        self.srv.reply(404)
        self.assertEqual(c.head_size(self.srv.base + "/gone_o.jpg"), C.UNKNOWN_SIZE)  # not there: not "no size"
        self.srv.reply(200, headers={"Content-Length": "unknown"})
        self.assertIsNone(c.head_size(self.srv.base + "/no_length_o.jpg"))
        self.srv.reply(200)  # an empty length: no original is empty
        self.assertEqual(c.head_size(self.srv.base + "/empty_o.jpg"), C.UNKNOWN_SIZE)
        self.assertEqual([r["method"] for r in self.srv.requests], ["HEAD"] * 4)
        self.assertEqual(self.counted, [])  # not API calls
        for url in ["https://127.0.0.1/x", "http://evil.example/x", "http://127.0.0.1.evil.example/x"]:
            with self.assertRaises(C.NotAllowed):
                c.head_size(url)

    def test_a_picture_is_downloaded_from_the_image_server_only(self):
        c = self.client()
        self.srv.reply(200, b"JPEGBYTES")
        self.assertEqual(c.get_image(self.srv.base + "/4567/1_ab_o.jpg"), (200, b"JPEGBYTES"))
        self.srv.reply(404)
        self.assertEqual(c.get_image(self.srv.base + "/4567/2_ab_o.jpg"), (404, None))
        self.srv.reply(200, b"x" * 100)
        self.assertEqual(c.get_image(self.srv.base + "/4567/3_ab_o.jpg", max_bytes=10), (200, None))
        for status, headers, waits in ((429, {"Retry-After": "90"}, 90), (503, {}, None)):
            self.srv.reply(status, headers=headers)
            with self.assertRaises(C.TransientError) as cm:
                c.get_image(self.srv.base + "/4567/4_ab_o.jpg")
            self.assertEqual((cm.exception.status, getattr(cm.exception, "retry_after", None)), (status, waits))
        self.assertEqual({r["method"] for r in self.srv.requests}, {"GET"})
        self.assertEqual(self.counted, [])  # not API calls
        for url in ["https://127.0.0.1/x", "http://evil.example/x", "http://127.0.0.1.evil.example/x"]:
            with self.assertRaises(C.NotAllowed):
                c.get_image(url)

    def test_default_hosts(self):
        c = C.FlickrClient(KEY, SECRET, allowed=READS)
        self.assertTrue(c._image_url_ok("https://live.staticflickr.com/65535/1_a_o.jpg"))
        for url in ["http://live.staticflickr.com/x", "https://staticflickr.com.evil.example/x",
                    "https://api.flickr.com/services/rest"]:
            self.assertFalse(c._image_url_ok(url), url)

    def test_polite_pace(self):
        c = self.client()
        for _ in range(3):
            self.srv.reply(200, headers={"Content-Length": "1"})
            c.head_size(self.srv.base + "/a")
        self.assertEqual(len(self.sleeps), 2)
        self.assertAlmostEqual(self.sleeps[1], 0.2)


class LoginTest(ClientTestBase):
    def test_three_steps(self):
        c = self.client(token=None, token_secret=None)
        self.srv.reply(200, b"oauth_callback_confirmed=true&oauth_token=rt&oauth_token_secret=rs")
        self.assertEqual(c.request_token("http://localhost:8765/oauth"), ("rt", "rs"))
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.srv.requests[0]["path"]).query))
        self.assertEqual(q["oauth_callback"], "http://localhost:8765/oauth")
        self.check_signature("GET", self.endpoints.oauth + "request_token", q, token_secret="")

        url = c.authorize_url("rt", "write")
        self.assertEqual(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)),
                         {"oauth_token": "rt", "perms": "write"})
        with self.assertRaises(ValueError):
            c.authorize_url("rt", "admin")

        self.srv.reply(200, b"fullname=A&oauth_token=at&oauth_token_secret=as&user_nsid=1%40N00&username=a")
        answer = c.access_token("rt", "rs", "verifier1")
        self.assertEqual(answer["user_nsid"], "1@N00")
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.srv.requests[1]["path"]).query))
        self.assertEqual((q["oauth_token"], q["oauth_verifier"]), ("rt", "verifier1"))
        self.check_signature("GET", self.endpoints.oauth + "access_token", q, token_secret="rs")
        self.assertTrue(c.has_token)

    def test_incomplete_or_refused(self):
        c = self.client(token=None, token_secret=None)
        self.srv.reply(200, b"oauth_problem=nope")
        with self.assertRaises(C.FlickrClientError):
            c.request_token("oob")
        self.srv.reply(401, b"oauth_problem=signature_invalid")
        with self.assertRaises(C.HttpError):
            c.request_token("oob")


if __name__ == "__main__":
    unittest.main()
