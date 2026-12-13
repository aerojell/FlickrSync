"""The dashboard's HTTP server (PLAN.md -> *Build order* 9a, decision #100).

Standard library only. It listens on 127.0.0.1 and nothing else, and every request is checked before anything runs:

* the ``Host`` header must be this computer on our port (keeps DNS-rebinding pages out);
* a request that carries an ``Origin`` must carry our own (a page on another site can't pass);
* every POST needs the custom header ``X-FlickrSync-Dashboard`` and a JSON content type (a web page can't add a
  custom header without our permission), and a body of at most :data:`MAX_BODY` bytes.

At most :data:`MAX_CONNECTIONS` requests are handled at once; one more is answered 503 at once, so memory stays flat.

The page is plain HTML, CSS and script with no framework and no outside files. It is kept as a shell
(``dashboard.html``) with a stylesheet and ten scripts in ``ui/``, which :func:`assemble_page` puts back into one page
when the server starts, so the browser asks for one file. ``GET /api/state`` sends only
the sections that changed since the version the browser last saw. Later parts add routes with :meth:`Dashboard.get`
and :meth:`Dashboard.post`; no route here can change anything on Flickr (safety rule 1).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import parse_qs, urlsplit

from . import config, log

_LOG = log.get("server")

HOST = "127.0.0.1"
POLL_S = 0.5  #: how soon the serving thread notices it should stop (the tests shorten it)
PORTS = tuple(range(8765, 8775))  #: the first free one is used
HEADER = "X-FlickrSync-Dashboard"  #: required on every POST
MAX_BODY = 1 << 20
API_MAX_BODY = 4 << 20  #: the local API's limit: 5,000 requested files with long paths
MAX_CONNECTIONS = 8
PAGE = "dashboard.html"
#: The pieces of the page, in the ``ui`` folder beside the shell. The scripts are one program: the order matters.
STYLE = "dashboard.css"
SCRIPTS = ("core.js", "header.js", "overview.js", "folders.js", "skipped.js", "review.js", "backups.js", "settings.js",
           "setup.js", "app.js")
#: The only files served besides the page and the API: the three fonts of the design (docs/DESIGN.md, *Type*), from
#: ``flickrsync/fonts``. A request is answered only for a name in this list; nothing is looked up from the request.
FONTS = frozenset({"Inter-cyrillic-ext.woff2", "Inter-cyrillic.woff2", "Inter-greek-ext.woff2", "Inter-greek.woff2",
                   "Inter-latin-ext.woff2", "Inter-latin.woff2", "Inter-vietnamese.woff2",
                   "JetBrainsMono-cyrillic-ext.woff2", "JetBrainsMono-cyrillic.woff2", "JetBrainsMono-greek.woff2",
                   "JetBrainsMono-latin-ext.woff2", "JetBrainsMono-latin.woff2", "JetBrainsMono-vietnamese.woff2",
                   "SpaceGrotesk-latin-ext.woff2", "SpaceGrotesk-latin.woff2", "SpaceGrotesk-vietnamese.woff2"})
SOCKET_TIMEOUT_S = 15
DOWNLOAD_MAX_S = 600  #: a download that is still going after this long is ended
DRAIN_MAX = 1 << 16  #: a refused POST's body up to this size is read first; a larger one just ends the connection

Reply = Tuple[int, Any]  #: (HTTP status, JSON-able body)
GetRoute = Callable[[Dict[str, str]], Reply]
PostRoute = Callable[[Any], Reply]
StateProvider = Callable[[], Dict[str, Any]]


class Download:
    """A route's answer that is a file to save, sent in pieces so nothing large is held in memory."""

    def __init__(self, chunks: Iterable[bytes], filename: str, ctype: str = "text/csv; charset=utf-8",
                 failure_tail: bytes = b"", *, inline: bool = False):
        self.inline = inline  #: shown in the browser (a full-size picture), not saved
        self.chunks = chunks
        self.failure_tail = failure_tail  #: written last if the pieces stop with an error, so a cut-short file says so
        self.filename = "".join(c for c in filename if c.isalnum() or c in "-_.") or "download"
        self.ctype = ctype


class Binary:
    """A route's answer that is a small file shown in the page (a preview picture), sent whole."""

    def __init__(self, body: bytes, ctype: str):
        self.body = body
        self.ctype = ctype


class StateTracker:
    """Numbers the sections of the dashboard's state so a poll can be answered with only what changed.

    ``update(sections)`` compares each section with the last one (as JSON text); a changed or new section gets the
    next version number. ``since(v)`` returns the sections newer than ``v``. A browser that knows a different
    ``epoch`` (this process started again) gets everything. Only the JSON text of each section is kept.
    """

    def __init__(self) -> None:
        self.epoch = "%08x" % random.getrandbits(32)
        self._lock = threading.Lock()
        self._version = 0
        self._text: Dict[str, str] = {}
        self._at: Dict[str, int] = {}
        self._gone: Dict[str, int] = {}  # a section that went away -> the version at which it did (at most a few)

    def refresh(self, provider: Callable[[], Dict[str, Any]]) -> None:
        """Read the state and record it as one step, so two polls at once can't apply an older reading over a newer."""
        with self._lock:
            self._update(provider())

    def update(self, sections: Dict[str, Any]) -> None:
        with self._lock:
            self._update(sections)

    def _update(self, sections: Dict[str, Any]) -> None:
        for name, value in sections.items():
            text = json.dumps(value, separators=(",", ":"), sort_keys=True, default=str)
            if self._text.get(name) != text:
                self._version += 1
                self._text[name] = text
                self._at[name] = self._version
                self._gone.pop(name, None)
        for name in [n for n in self._text if n not in sections]:  # a section that went away
            self._version += 1
            del self._text[name], self._at[name]
            self._gone[name] = self._version
        while len(self._gone) > 32:  # kept small: only recent removals are remembered
            del self._gone[next(iter(self._gone))]

    def since(self, version: int, epoch: Optional[str]) -> Dict[str, Any]:
        with self._lock:
            everything = epoch != self.epoch or version > self._version
            return {"epoch": self.epoch, "version": self._version, "full": everything,
                    "sections": {n: json.loads(t) for n, t in self._text.items()
                                 if everything or self._at[n] > version},
                    "removed": [] if everything else [n for n, v in self._gone.items() if v > version]}


def assemble_page(shell: Path) -> bytes:
    """The page as it is served: the shell with the stylesheet and the scripts in place of its two markers.

    Line endings are made LF (a Windows checkout has CR LF). A page without markers is returned as it is.
    """
    def text(path: Path) -> str:
        try:  # universal newlines: CR LF is read as LF. A byte-order mark in a piece would break the style sheet.
            t = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"{path.name} isn't UTF-8 text ({exc.reason})") from exc
        return t if t.endswith("\n") else t + "\n"  # or a piece's last comment could swallow the next one's first line

    page = text(shell)
    ui = shell.parent / "ui"
    for marker, names in (("@@STYLE@@\n", (STYLE,)), ("@@SCRIPT@@\n", SCRIPTS)):
        if marker in page:
            page = page.replace(marker, "".join(text(ui / n) for n in names), 1)
    return page.encode("utf-8")


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16
    allow_reuse_address = os.name != "nt"  # on Windows this would let a second program share the port

    def __init__(self, address: Tuple[str, int], handler: type, dash: "Dashboard"):
        self.dash = dash
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(address, handler)

    def process_request(self, request: socket.socket, client_address: Any) -> None:
        if not self._slots.acquire(blocking=False):  # too many at once: refuse this one, quickly and cheaply
            try:
                request.settimeout(1)
                request.recv(4096)  # read the request first: closing with it unread would reset the connection
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nRetry-After: 1\r\nContent-Length: 0\r\n"
                                b"Connection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request: socket.socket, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()
            try:
                self.dash.cleanup()  # e.g. close the database connection this request's thread opened
            except Exception:
                _LOG.debug("dashboard clean-up failed", exc_info=True)

    def handle_error(self, request: Any, client_address: Any) -> None:  # a dropped connection is not news
        _LOG.debug("dashboard connection error", exc_info=True)


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    protocol_version = "HTTP/1.1"
    server_version = "FlickrSync"
    sys_version = ""
    timeout = SOCKET_TIMEOUT_S
    _body_read = False

    def log_message(self, format: str, *args: Any) -> None:  # the default writes every request to stderr
        _LOG.debug("dashboard %s", format % args)

    # ----------------------------------------------------------------------------------------------- the checks

    def _drain(self) -> None:
        """Read a small unread POST body before refusing, so closing the connection can't reset it under the reply."""
        if self.command != "POST" or self._body_read:
            return
        self._body_read = True
        try:
            length = int(self.headers.get("Content-Length") or "0")
            if 0 < length <= DRAIN_MAX:
                self.rfile.read(length)
        except (ValueError, OSError):
            pass

    def _refuse(self, status: int, message: str) -> None:
        self._drain()
        self._send_json(status, {"error": message})

    def _checked(self, post: bool) -> bool:
        dash = self.server.dash
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in dash.hosts():
            self._refuse(400, "Requests must be addressed to this computer")
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin.strip().lower() not in {f"http://{h}" for h in dash.hosts()}:
            self._refuse(400, "Requests from other sites aren't accepted")
            return False
        if post:
            if self.headers.get(HEADER) is None:
                self._refuse(400, f"The {HEADER} header is required")
                return False
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                self._refuse(400, "POST bodies must be application/json")
                return False
        return True

    # ---------------------------------------------------------------------------------------------- the answers

    def _send(self, status: int, body: bytes, ctype: str, extra: Sequence[Tuple[str, str]] = (), cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("Connection", "close")  # one request per connection: no idle socket ever holds a slot
        self.close_connection = True
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_download(self, d: Download) -> None:
        self.send_response(200)
        self.send_header("Content-Type", d.ctype)
        if not d.inline:
            self.send_header("Content-Disposition", f'attachment; filename="{d.filename}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")  # no length is known: the end of the connection ends the file
        self.close_connection = True
        self.end_headers()
        # A slow reader is cut off by the socket timeout (each write waits at most SOCKET_TIMEOUT_S); this limit
        # stops a reader that takes a piece now and then from holding one of the few connections for ever.
        deadline = time.monotonic() + DOWNLOAD_MAX_S
        chunks = iter(d.chunks)
        while True:
            try:
                chunk = next(chunks)
            except StopIteration:
                return
            except Exception:  # the pieces broke part-way (for example the database was busy): don't pass it off as whole
                _LOG.exception("dashboard download stopped part-way: %s", self.path)
                self.wfile.write(d.failure_tail)
                return
            self.wfile.write(chunk)
            if time.monotonic() > deadline:
                _LOG.warning("dashboard download took too long and was ended: %s", self.path)
                self.wfile.write(d.failure_tail)
                return

    def _send_json(self, status: int, obj: Any) -> None:
        self._send(status, json.dumps(obj, separators=(",", ":"), default=str).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _send_page(self) -> None:
        try:
            body = self.server.dash.page_bytes()
        except (OSError, ValueError) as exc:
            _LOG.error("the dashboard page couldn't be read: %s", exc)
            self._refuse(500, "The dashboard page couldn't be read. The log says which file.")
            return
        self._send(200, body, "text/html; charset=utf-8", [("Content-Security-Policy", policy(body))])

    def _send_font(self, name: str) -> None:
        if name not in FONTS:
            self._refuse(404, "Not found")
            return
        try:
            body = self.server.dash.font_bytes(name)
        except OSError:
            self._refuse(404, "Not found")
            return
        # A font changes only when FlickrSync is updated, so the browser may keep it for a day.
        self._send(200, body, "font/woff2", cache="public, max-age=86400")

    # ------------------------------------------------------------------------------------------------- methods

    def do_HEAD(self) -> None:
        self.do_GET()

    def _serve_api(self, method: str) -> None:
        """A call to the local API for other apps (``/api/v1/``, decisions #178 onward). It has its own checks (the
        app's client header and a token, not the dashboard's header; :mod:`flickrsync.localapi`), made before the
        body is read. Errors are the API's own: ``{"error": code, "message": text}``."""
        from cedarwoodcommon.localapi import ApiError
        dash = self.server.dash
        api = dash.api
        url = urlsplit(self.path)
        try:
            app = api.check(method, self.headers, dash.port)
            grant = api.admit(app, url.path, self.headers)  # the token first: nobody without one makes us read a body
            raw = b""
            if method == "POST":
                try:
                    length = int(self.headers.get("Content-Length") or "")
                except ValueError:
                    self.close_connection = True
                    raise ApiError(411, "bad_request", "A Content-Length is required")
                limit = api.body_limit(url.path)
                if length < 0 or length > limit:
                    self.close_connection = True
                    raise ApiError(413, "too_many_files" if limit == API_MAX_BODY else "bad_request",
                                   "The request is too large")
                raw = self.rfile.read(length) if length else b""
                self._body_read = True
            try:
                query = {k: v[0] for k, v in parse_qs(url.query, max_num_fields=20).items()}
            except ValueError:
                raise ApiError(400, "bad_request", "Too many query fields")
            status, obj = api.call(app, method, url.path, query, self.headers, raw, grant)
            self._send_json(status, obj)
        except ApiError as exc:
            self._drain()
            extra = [("Retry-After", str(exc.retry_after))] if exc.retry_after else []
            self._send(exc.status, json.dumps(exc.body(), separators=(",", ":")).encode("utf-8"),
                       "application/json; charset=utf-8", extra)
        except Exception:
            _LOG.exception("local API call failed: %s", url.path)
            self._drain()
            self._send_json(500, {"error": "server_error", "message": "Something went wrong; see FlickrSync's log"})

    def do_GET(self) -> None:
        if self.server.dash.api is not None and urlsplit(self.path).path.startswith("/api/v1/"):
            self._serve_api("GET")
            return
        if not self._checked(False):
            return
        url = urlsplit(self.path)
        dash = self.server.dash
        if url.path in ("/", "/index.html"):
            self._send_page()
            return
        if url.path.startswith("/fonts/"):
            self._send_font(url.path[len("/fonts/"):])
            return
        try:
            query = {k: v[0] for k, v in parse_qs(url.query, max_num_fields=20).items()}
        except ValueError:
            self._refuse(400, "Too many query fields")
            return
        route = dash.gets.get(url.path)
        if route is None:
            self._refuse(404, "Not found")
            return
        self._run(route, query)

    def do_POST(self) -> None:
        if self.server.dash.api is not None and urlsplit(self.path).path.startswith("/api/v1/"):
            self._serve_api("POST")
            return
        if not self._checked(True):
            self.close_connection = True  # the body was not read
            return
        url = urlsplit(self.path)
        route = self.server.dash.posts.get(url.path)
        if route is None:
            self.close_connection = True
            self._refuse(404, "Not found")
            return
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            self.close_connection = True
            self._refuse(411, "A Content-Length is required")
            return
        if length < 0 or length > MAX_BODY:
            self.close_connection = True
            self._refuse(413, "The request is too large")
            return
        raw = self.rfile.read(length) if length else b""
        self._body_read = True
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (ValueError, UnicodeDecodeError):
            self._refuse(400, "The body isn't valid JSON")
            return
        self._run(route, body)

    def _run(self, route: Callable[[Any], Reply], arg: Any) -> None:
        try:
            status, obj = route(arg)
        except Exception:  # a broken route never takes the server down, and never shows its insides
            _LOG.exception("dashboard route failed: %s", self.path)
            self._refuse(500, "Something went wrong; see FlickrSync's log")
            return
        if isinstance(obj, Binary):
            self._send(200, obj.body, obj.ctype)
            return
        if isinstance(obj, Download):
            try:
                self._send_download(obj)
            except OSError:  # the browser went away
                self.close_connection = True
            except Exception:
                _LOG.exception("dashboard download failed: %s", self.path)
                self.close_connection = True
            return
        self._send_json(status, obj)

    def _unsupported(self) -> None:
        self.close_connection = True
        self._refuse(405, "Method not allowed")

    def do_DELETE(self) -> None:
        """Only the local API has a DELETE (cancel an upload request, spec 12.6); the dashboard has none."""
        if self.server.dash.api is not None and urlsplit(self.path).path.startswith("/api/v1/"):
            if (self.headers.get("Content-Length") or "0").strip() not in ("", "0"):
                self.close_connection = True  # a body isn't read for a DELETE
            self._serve_api("DELETE")
            return
        self._unsupported()

    do_PUT = do_PATCH = do_OPTIONS = _unsupported


#: The page's own script and one inline style, no framing, no forms. The one outside address is Flickr's image server,
#: for the Review tab's previews of photos that are already on Flickr (decision #108).
CSP = ("default-src 'none'; script-src {script}; style-src 'unsafe-inline'; connect-src 'self'; "
       "img-src 'self' data: https://live.staticflickr.com; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def policy(page: bytes) -> str:
    """The page's Content-Security-Policy. The browser runs only the scripts whose SHA-256 is named here, taken from
    the very bytes being sent, so a script that got into the page any other way does not run (decision #150)."""
    hashes = ["'sha256-%s'" % base64.b64encode(hashlib.sha256(s).digest()).decode("ascii")
              for s in re.findall(rb"<script>(.*?)</script>", page, re.S)]
    return CSP.format(script=" ".join(hashes) or "'none'")


class Dashboard:
    """The server plus its routes. ``start()`` binds the first free port; ``url`` is then the dashboard's address."""

    def __init__(self, state: StateProvider, *, ports: Sequence[int] = PORTS, page: Optional[Path] = None,
                 cleanup: Callable[[], None] = lambda: None):
        self.state_provider = state
        self.cleanup = cleanup
        self.tracker = StateTracker()
        self.ports = tuple(ports)
        self.page = Path(page) if page is not None else config.CODE_DIR / "flickrsync" / PAGE
        self.gets: Dict[str, GetRoute] = {"/api/state": self._state}
        self.posts: Dict[str, PostRoute] = {}
        self.api: Optional[Any] = None  #: the local API for other apps (:class:`flickrsync.localapi.LocalApi`)
        self.port: Optional[int] = None
        self._page: Optional[bytes] = None
        self._server: Optional[_Server] = None
        self._thread: Optional[threading.Thread] = None

    # ----------------------------------------------------------------------------------------------- routing

    def get(self, path: str, fn: GetRoute) -> None:
        self.gets[path] = fn

    def post(self, path: str, fn: PostRoute) -> None:
        self.posts[path] = fn

    def hosts(self) -> List[str]:
        return [f"127.0.0.1:{self.port}", f"localhost:{self.port}"]

    def page_bytes(self) -> bytes:
        """The page as put together when the server started, so it always matches the code that serves it: a
        ``git pull`` takes effect at the next restart."""
        if self._page is None:
            self._page = assemble_page(self.page)
        return self._page

    def font_bytes(self, name: str) -> bytes:
        """One of the ``FONTS`` (the caller has checked the name), read from the ``fonts`` folder beside the page."""
        return (self.page.parent / "fonts" / name).read_bytes()

    def _state(self, query: Dict[str, str]) -> Reply:
        self.tracker.refresh(self.state_provider)
        try:
            since = int(query.get("since", "-1"))
        except ValueError:
            since = -1
        return 200, self.tracker.since(since, query.get("epoch"))

    # ----------------------------------------------------------------------------------------------- running

    @property
    def url(self) -> Optional[str]:
        return f"http://localhost:{self.port}/" if self.port is not None else None

    def start(self) -> Optional[str]:
        """Bind the first free port and serve in a background thread. Returns the address, or ``None`` if every
        port is taken (FlickrSync then runs without a dashboard, and says so in its log)."""
        if self._server is not None:
            return self.url
        self._page = None
        try:
            self.page_bytes()
        except (OSError, ValueError) as exc:  # tried again, and reported, when the page is asked for
            _LOG.error("the dashboard page couldn't be read: %s", exc)
        for port in self.ports:
            try:
                server = _Server((HOST, port), _Handler, self)
            except OSError:
                continue
            self._server = server
            self.port = server.server_address[1]  # a port of 0 (tests) is turned into the real one
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": POLL_S},
                                      name="dashboard", daemon=True)
            try:
                thread.start()
            except BaseException:  # never leave the port bound without a thread to serve it
                self._server, self.port = None, None
                server.server_close()
                raise
            self._thread = thread
            return self.url
        _LOG.warning("no free port from %s to %s for the dashboard", self.ports[0] if self.ports else "?",
                     self.ports[-1] if self.ports else "?")
        return None

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is None:
            return
        server.shutdown()
        server.server_close()
        if self._thread is not None:
            self._thread.join(5)
        self._thread = None
