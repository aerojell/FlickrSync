"""Step 9a: the dashboard's server: the request checks, the port choice, the connection cap, the changed-only state."""
import base64
import hashlib
import http.client
import json
import re
import socket
import tempfile
import threading
import unittest
from pathlib import Path

import support  # noqa: F401  (makes the repository importable)

from flickrsync import server as S


class Base(unittest.TestCase):
    def setUp(self):
        self.sections = {"app": {"n": 1}, "other": {"x": "a"}}
        self.dash = S.Dashboard(lambda: self.sections, ports=[0])
        self.dash.post("/api/echo", lambda body: (200, {"got": body}))
        self.dash.get("/api/boom", lambda q: 1 / 0)
        self.assertIsNotNone(self.dash.start())
        self.addCleanup(self.dash.stop)
        self.port = self.dash.port

    def call(self, method, path, body=None, headers=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            h = {"Host": host if host is not None else f"127.0.0.1:{self.port}"}
            h.update(headers or {})
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for k, v in h.items():
                conn.putheader(k, v)
            data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
            if data is not None:
                conn.putheader("Content-Length", str(len(data)))
            conn.endheaders(data)
            r = conn.getresponse()
            raw = r.read()
            return r.status, r.getheaders(), raw
        finally:
            conn.close()

    def post(self, path="/api/echo", body=None, **kw):
        h = {"X-FlickrSync-Dashboard": "1", "Content-Type": "application/json"}
        h.update(kw.pop("headers", {}))
        return self.call("POST", path, {} if body is None else body, h, **kw)


class Downloads(Base):
    def test_a_download_that_breaks_part_way_says_so(self):
        def pieces():
            yield b"a,b\r\n"
            raise RuntimeError("database is busy")

        self.dash.get("/api/broken.csv", lambda q: (200, S.Download(pieces(), "x.csv", failure_tail=b"INCOMPLETE\r\n")))
        status, _h, raw = self.call("GET", "/api/broken.csv")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"a,b\r\nINCOMPLETE\r\n")

    def test_a_download_that_runs_too_long_is_ended(self):
        old = S.DOWNLOAD_MAX_S
        S.DOWNLOAD_MAX_S = -1
        self.addCleanup(setattr, S, "DOWNLOAD_MAX_S", old)
        self.dash.get("/api/long.csv", lambda q: (200, S.Download(iter([b"1\r\n", b"2\r\n"]), "x.csv", failure_tail=b"END\r\n")))
        self.assertEqual(self.call("GET", "/api/long.csv")[2], b"1\r\nEND\r\n")


class RequestChecks(Base):
    def test_page_is_served_with_a_strict_policy(self):
        status, headers, raw = self.call("GET", "/")
        self.assertEqual(status, 200)
        h = {k.lower(): v for k, v in headers}
        self.assertIn(b"FlickrSync", raw)
        self.assertIn("default-src 'none'", h["content-security-policy"])
        self.assertEqual(h["cache-control"], "no-store")
        self.assertEqual(h["x-frame-options"], "DENY")

    def test_localhost_name_also_works(self):
        self.assertEqual(self.call("GET", "/", host=f"localhost:{self.port}")[0], 200)

    def test_wrong_host_refused_on_every_route(self):
        for host in ("evil.example", f"evil.example:{self.port}", f"127.0.0.1:{self.port + 1}", ""):
            for path in ("/", "/api/state"):
                self.assertEqual(self.call("GET", path, host=host)[0], 400, (host, path))
            self.assertEqual(self.post(host=host)[0], 400)

    def test_foreign_origin_refused_own_origin_allowed(self):
        self.assertEqual(self.call("GET", "/api/state", headers={"Origin": "http://evil.example"})[0], 400)
        self.assertEqual(self.post(headers={"Origin": "http://evil.example"})[0], 400)
        own = {"Origin": f"http://localhost:{self.port}"}
        self.assertEqual(self.post(headers=own)[0], 200)

    def test_post_needs_the_custom_header_and_json(self):
        self.assertEqual(self.call("POST", "/api/echo", {}, {"Content-Type": "application/json"})[0], 400)
        self.assertEqual(self.call("POST", "/api/echo", {}, {"X-FlickrSync-Dashboard": "1"})[0], 400)
        self.assertEqual(self.call("POST", "/api/echo", {}, {"X-FlickrSync-Dashboard": "1",
                                                              "Content-Type": "text/plain"})[0], 400)
        status, _h, raw = self.post(body={"a": 1})
        self.assertEqual((status, json.loads(raw)), (200, {"got": {"a": 1}}))

    def test_bad_bodies(self):
        self.assertEqual(self.post(body=b"{not json")[0], 400)
        self.assertEqual(self.post(path="/api/nothing")[0], 404)

    def test_a_huge_body_is_refused_unread(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.putrequest("POST", "/api/echo")
        conn.putheader("X-FlickrSync-Dashboard", "1")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(S.MAX_BODY + 1))
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 413)

    def test_every_answer_closes_the_connection(self):
        for status, headers, _raw in (self.call("GET", "/"), self.call("GET", "/nothing"),
                                      self.post(headers={"Origin": "http://evil.example"})):
            self.assertEqual({k.lower(): v for k, v in headers}.get("connection"), "close", status)

    def test_too_many_query_fields_is_a_400(self):
        query = "&".join(f"a{i}=1" for i in range(25))
        self.assertEqual(self.call("GET", "/api/state?" + query)[0], 400)

    def test_other_methods_and_paths(self):
        for m in ("PUT", "DELETE", "PATCH"):
            self.assertEqual(self.call(m, "/api/state")[0], 405)
        self.assertEqual(self.call("GET", "/nothing")[0], 404)
        self.assertEqual(self.call("GET", "/api/v1/status")[0], 404)  # the local API is 9e

    def test_a_failing_route_answers_500_without_details(self):
        status, _h, raw = self.call("GET", "/api/boom")
        self.assertEqual(status, 500)
        self.assertNotIn(b"division", raw)
        self.assertEqual(self.call("GET", "/")[0], 200)  # and the server carries on

    def test_only_loopback_is_bound(self):
        self.assertEqual(self.dash._server.server_address[0], "127.0.0.1")


class State(Base):
    def state(self, since=None, epoch=None):
        q = "" if since is None else f"?since={since}&epoch={epoch}"
        status, _h, raw = self.call("GET", "/api/state" + q)
        self.assertEqual(status, 200)
        return json.loads(raw)

    def test_first_call_sends_everything_then_only_changes(self):
        first = self.state()
        self.assertEqual(set(first["sections"]), {"app", "other"})
        same = self.state(first["version"], first["epoch"])
        self.assertEqual(same["sections"], {})
        self.assertEqual(same["version"], first["version"])
        self.sections["app"] = {"n": 2}
        changed = self.state(first["version"], first["epoch"])
        self.assertEqual(changed["sections"], {"app": {"n": 2}})
        self.assertGreater(changed["version"], first["version"])

    def test_a_new_epoch_gets_everything(self):
        first = self.state()
        again = self.state(first["version"], "00000000")
        self.assertEqual(set(again["sections"]), {"app", "other"})

    def test_a_removed_section_is_forgotten(self):
        first = self.state()
        del self.sections["other"]
        self.assertGreater(self.state(first["version"], first["epoch"])["version"], first["version"])
        self.assertEqual(set(self.state()["sections"]), {"app"})

    def test_a_removed_section_is_named_in_the_reply(self):
        first = self.state()
        self.assertTrue(first["full"])
        del self.sections["other"]
        later = self.state(first["version"], first["epoch"])
        self.assertEqual((later["full"], later["removed"], later["sections"]), (False, ["other"], {}))
        self.sections["other"] = {"x": "b"}  # and back again: no longer "removed"
        back = self.state(later["version"], later["epoch"])
        self.assertEqual((back["removed"], back["sections"]), ([], {"other": {"x": "b"}}))

    def test_two_polls_at_once_never_apply_an_older_reading_over_a_newer(self):
        import threading
        seen = []
        tracker = S.StateTracker()
        gate = threading.Event()

        def slow_old():
            gate.wait(5)
            return {"a": {"n": "old"}}

        t = threading.Thread(target=lambda: tracker.refresh(slow_old))
        t.start()
        gate.set()
        t.join(5)
        tracker.refresh(lambda: {"a": {"n": "new"}})
        seen.append(tracker.since(-1, None)["sections"]["a"]["n"])
        self.assertEqual(seen, ["new"])

    def test_junk_since_is_everything(self):
        first = self.state()
        _s, _h, raw = self.call("GET", f"/api/state?since=abc&epoch={first['epoch']}")
        self.assertEqual(set(json.loads(raw)["sections"]), {"app", "other"})


class Ports(unittest.TestCase):
    def test_first_free_port_wins_and_all_taken_means_none(self):
        a, b, free = socket.socket(), socket.socket(), socket.socket()
        for s in (a, b):
            self.addCleanup(s.close)
            s.bind(("127.0.0.1", 0))
            s.listen()
        taken, taken2 = a.getsockname()[1], b.getsockname()[1]
        free.bind(("127.0.0.1", 0))
        wanted = free.getsockname()[1]
        free.close()
        dash = S.Dashboard(dict, ports=[taken, taken2, wanted])
        self.addCleanup(dash.stop)
        self.assertEqual(dash.start(), f"http://localhost:{wanted}/")
        self.assertEqual(dash.port, wanted)
        none = S.Dashboard(dict, ports=[taken, taken2])
        self.assertIsNone(none.start())
        self.assertIsNone(none.url)

    def test_stop_can_repeat(self):
        dash = S.Dashboard(dict, ports=[0])
        dash.start()
        dash.stop()
        dash.stop()

    def test_a_failed_thread_start_frees_the_port(self):
        from unittest import mock
        dash = S.Dashboard(dict, ports=[0])
        with mock.patch.object(S.threading.Thread, "start", side_effect=RuntimeError("no threads")):
            with self.assertRaises(RuntimeError):
                dash.start()
        self.assertIsNone(dash.port)
        self.assertIsNotNone(dash.start())
        dash.stop()

    def test_default_ports(self):
        self.assertEqual((S.PORTS[0], S.PORTS[-1]), (8765, 8774))


class Cap(unittest.TestCase):
    def test_too_many_at_once_is_answered_503(self):
        gate = threading.Event()
        entered = threading.Semaphore(0)

        def slow(_q):
            entered.release()
            gate.wait(10)
            return 200, {}

        dash = S.Dashboard(dict, ports=[0])
        dash.get("/api/slow", slow)
        dash.start()
        self.addCleanup(dash.stop)
        self.addCleanup(gate.set)
        results = []

        def one():
            c = http.client.HTTPConnection("127.0.0.1", dash.port, timeout=10)
            c.request("GET", "/api/slow")
            results.append(c.getresponse().status)
            c.close()

        threads = [threading.Thread(target=one) for _ in range(S.MAX_CONNECTIONS)]
        for t in threads:
            t.start()
        for _ in range(S.MAX_CONNECTIONS):
            self.assertTrue(entered.acquire(timeout=5))
        c = http.client.HTTPConnection("127.0.0.1", dash.port, timeout=5)
        c.request("GET", "/")
        self.assertEqual(c.getresponse().status, 503)
        c.close()
        gate.set()
        for t in threads:
            t.join(10)
        self.assertEqual(results, [200] * S.MAX_CONNECTIONS)
        c = http.client.HTTPConnection("127.0.0.1", dash.port, timeout=5)  # the slots came back
        c.request("GET", "/")
        self.assertEqual(c.getresponse().status, 200)
        c.close()


class Fonts(Base):
    """The three fonts of the design are served by FlickrSync itself (decision #123), so nothing is fetched from the web."""

    def test_each_font_is_served_as_woff2_and_may_be_cached(self):
        for name in sorted(S.FONTS):
            status, headers, raw = self.call("GET", "/fonts/" + name)
            h = {k.lower(): v for k, v in headers}
            self.assertEqual(status, 200, name)
            self.assertEqual(h["content-type"], "font/woff2")
            self.assertEqual(raw[:4], b"wOF2", name)
            self.assertIn("max-age", h["cache-control"])

    def test_only_listed_names_are_served(self):
        for path in ("/fonts/", "/fonts/nothing.woff2", "/fonts/../server.py", "/fonts/%2e%2e/server.py", "/fonts/..%5cserver.py",
                     "/fonts/Inter-latin.woff2/x", "/fonts/OFL-Inter.txt", "/fonts/inter-latin.woff2"):
            self.assertEqual(self.call("GET", path)[0], 404, path)

    def test_the_font_route_keeps_the_host_check(self):
        self.assertEqual(self.call("GET", "/fonts/Inter-latin.woff2", host="evil.example")[0], 400)

    def test_the_policy_allows_fonts_from_itself_only(self):
        self.assertIn("font-src 'self';", S.CSP)
        self.assertNotIn("fonts.g", S.CSP)

    def test_the_page_and_the_folder_agree(self):
        root = Path(__file__).resolve().parent.parent / "flickrsync"
        page = S.assemble_page(root / S.PAGE).decode("utf-8")
        import re
        used = set(re.findall(r"url\(/fonts/([^)]+)\)", page))
        self.assertEqual(used, set(S.FONTS), "the page and the server's list name different font files")
        for name in S.FONTS:
            self.assertTrue((root / "fonts" / name).is_file(), name)
        for licence in ("OFL-Inter.txt", "OFL-SpaceGrotesk.txt", "OFL-JetBrainsMono.txt"):
            self.assertIn("SIL OPEN FONT LICENSE", (root / "fonts" / licence).read_text(encoding="utf-8").upper(), licence)
        # nothing may fall back to a font host
        self.assertNotIn("fonts.googleapis", page)
        self.assertNotIn("fonts.gstatic", page)


class Page(unittest.TestCase):
    def test_the_real_page_has_no_outside_files_or_forms(self):
        text = S.assemble_page(Path(__file__).resolve().parent.parent / "flickrsync" / S.PAGE).decode("utf-8")
        for bad in ("http://", "https://", "<form", "<link", "src=", "@import", "eval("):
            self.assertNotIn(bad, text, bad)
        self.assertIn("X-FlickrSync-Dashboard", text)


class Policy(Base):
    """Only the page's own script may run (decision #150)."""

    def test_the_header_names_the_hash_of_the_script_that_is_sent(self):
        _status, headers, body = self.call("GET", "/")
        headers = dict(headers)
        script = body.split(b"<script>", 1)[1].split(b"</script>", 1)[0]
        self.assertNotIn(b"\r", script)  # the browser hashes the text with LF endings
        wanted = "script-src 'sha256-%s';" % base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
        self.assertIn(wanted, headers["Content-Security-Policy"])

    def test_no_script_may_be_run_for_being_inline(self):
        csp = dict(self.call("GET", "/")[1])["Content-Security-Policy"]
        script_src = [d for d in csp.split(";") if d.strip().startswith("script-src")][0]
        for bad in ("unsafe-inline", "unsafe-eval", "unsafe-hashes", "'self'", "http"):
            self.assertNotIn(bad, script_src)
        self.assertEqual(S.policy(b"<p>no script</p>").split(";")[1].strip(), "script-src 'none'")

    def test_the_page_sets_no_handler_as_an_attribute(self):
        page = S.assemble_page(Path(S.__file__).parent / S.PAGE).decode("utf-8")
        self.assertIsNone(re.search(r"<[a-z][^<>\n]*\son[a-z]+=", page), "an on...= attribute in markup is blocked")
        self.assertIn('else if (k.startsWith("on")) e[k] = v;', page)  # h() sets every handler as a property
        self.assertIsNone(re.search(r"setAttribute\(\s*[\"']on", page))
        self.assertNotIn("javascript:", page)


class Pieces(unittest.TestCase):
    """The page is kept as a shell, a stylesheet and scripts (decision #150)."""

    root = Path(__file__).resolve().parent.parent / "flickrsync"

    def test_the_list_and_the_folder_agree(self):
        self.assertEqual(sorted(p.name for p in (self.root / "ui").iterdir()), sorted((S.STYLE,) + S.SCRIPTS))

    def test_the_assembled_page_holds_every_piece_in_order_and_no_marker(self):
        page = S.assemble_page(self.root / S.PAGE).decode("utf-8")
        self.assertNotIn("@@", page)
        self.assertEqual((page.count("<style>"), page.count("</style>"), page.count("<script>"), page.count("</script>")), (1, 1, 1, 1))
        at = [page.index((self.root / "ui" / n).read_text(encoding="utf-8")) for n in (S.STYLE,) + S.SCRIPTS]
        self.assertEqual(at, sorted(at))
        self.assertTrue(page[page.index("<script>") + len("<script>"):].startswith('\n"use strict";\n'))

    def test_windows_line_endings_and_a_missing_last_newline(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "ui").mkdir()
            (root / "page.html").write_bytes(b"<style>\r\n@@STYLE@@\r\n</style><script>\r\n@@SCRIPT@@\r\n</script>\r\n")
            for name in (S.STYLE,) + S.SCRIPTS:
                (root / "ui" / name).write_bytes(b"// " + name.encode() + b"\r\nx();")
            page = S.assemble_page(root / "page.html")
            self.assertNotIn(b"\r", page)
            self.assertIn(b"x();\n// header.js\n", page)


if __name__ == "__main__":
    unittest.main()
