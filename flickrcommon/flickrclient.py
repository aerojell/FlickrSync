"""A small Flickr client shared by the Flickr apps.

* **Allowlist with no default.** Each app passes the exact set of API methods
  it may call (and :data:`UPLOAD` if it may upload). Anything else is refused
  with :class:`NotAllowed` before a request is built. This module contains no
  method names at all; FlickrSync's own list lives in ``flickrsync/flickr.py``.
* **OAuth 1.0a** (HMAC-SHA1) for every request, and the three-step login.
  The permission level is passed in by the app; nothing here picks one.
* **Persistent connections** per host (HTTP keep-alive), ``Accept-Encoding:
  gzip``, and a cap on how much of a reply is read.
* **HTTP 429**: the client stops sending API requests for ``Retry-After`` or
  an exponential back-off (1 minute doubling to 1 hour), whichever is longer,
  and raises :class:`RateLimited` until then. Server errors on reads are
  retried a couple of times with a short back-off. Uploads are never retried
  here: the caller decides, because the upload may have arrived.
* **Streaming uploads**: the file is sent in 64 KB pieces and never held in
  memory.
* **Image servers** (not API calls): picture downloads, and HEAD size checks,
  at most 10 a second.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import math
import re
import secrets
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass
from typing import IO, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Tuple


#: Allowlist entry for the upload endpoint (not an API method).
UPLOAD = "upload"
#: Permission levels an app may ask for at login. The app chooses one.
PERMS = ("read", "write", "delete")

_METHOD_RE = re.compile(r"^flickr(\.[A-Za-z]+){2,}$")
_CHUNK = 1 << 16
MAX_API_REPLY = 16 << 20  #: decompressed bytes of one API reply
MAX_SMALL_REPLY = 64 << 10  #: upload and login replies
BACKOFF_START = 60
BACKOFF_MAX = 3600
HEAD_MIN_INTERVAL = 0.1  #: at most 10 requests a second to the image servers
MAX_IMAGE = 20 << 20  #: the largest picture downloaded to be compared
UNKNOWN_SIZE = -1  #: from :meth:`FlickrClient.head_size`: the original isn't there
READ_RETRIES = 2


@dataclass(frozen=True)
class Endpoints:
    rest: str = "https://api.flickr.com/services/rest"
    upload: str = "https://up.flickr.com/services/upload/"
    oauth: str = "https://www.flickr.com/services/oauth/"
    #: HEAD size checks may only go to these hosts (exact, or a ``.suffix``) over ``image_scheme``.
    image_hosts: Tuple[str, ...] = (".staticflickr.com",)
    image_scheme: str = "https"


# --------------------------------------------------------------------------- errors


class FlickrClientError(Exception):
    pass


class NotAllowed(FlickrClientError):
    """The method isn't in this app's allowlist. Nothing was sent."""


class RateLimited(FlickrClientError):
    """Flickr said 429; wait ``retry_after`` seconds before any API request."""

    def __init__(self, retry_after: int):
        super().__init__(f"Flickr asked us to slow down; next try in {retry_after} s")
        self.retry_after = retry_after


class TransientError(FlickrClientError):
    """A network problem or server error; worth trying again later."""


class HttpError(FlickrClientError):
    def __init__(self, status: int, message: str = ""):
        super().__init__(f"HTTP {status} {message}".strip())
        self.status = status


UNKNOWN_CODE = -1  #: a failure reply with no usable error code (Flickr's own codes are 0 and up)


class FlickrError(FlickrClientError):
    """Flickr answered with ``stat: fail``. ``code`` is :data:`UNKNOWN_CODE` if the reply didn't carry one."""

    def __init__(self, code: int, message: str):
        super().__init__(f"Flickr error {code}: {message}")
        self.code = code
        self.message = message


class ReplyTooLarge(FlickrClientError):
    pass


# --------------------------------------------------------------------------- OAuth 1.0a


def percent_encode(value: object) -> str:
    """RFC 5849 3.6 encoding."""
    return urllib.parse.quote(str(value), safe="-._~")


def _base_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
    port = parts.port
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        host = f"{host}:{port}"
    return f"{scheme}://{host}{parts.path or '/'}"


def signature_base(method: str, url: str, params: Mapping[str, object]) -> str:
    """The OAuth signature base string. ``params`` holds every query, form
    (except a file) and ``oauth_*`` parameter, one value each."""
    pairs = sorted((percent_encode(k), percent_encode(v)) for k, v in params.items())
    joined = "&".join(f"{k}={v}" for k, v in pairs)
    return "&".join((method.upper(), percent_encode(_base_url(url)), percent_encode(joined)))


def hmac_sha1(base: str, consumer_secret: str, token_secret: str = "") -> str:
    key = f"{percent_encode(consumer_secret)}&{percent_encode(token_secret)}".encode()
    return base64.b64encode(hmac.new(key, base.encode(), hashlib.sha1).digest()).decode()


# --------------------------------------------------------------------------- connections


@dataclass
class Reply:
    status: int
    headers: Dict[str, str]  #: lower-case names
    body: bytes


_RECONNECT_ERRORS = (http.client.RemoteDisconnected, http.client.CannotSendRequest, BrokenPipeError,
                     ConnectionResetError, ConnectionAbortedError)


class HttpPool:
    """Keeps up to ``per_host`` idle keep-alive connections per host.

    Thread-safe: each request takes a connection for itself and puts it back
    when the reply has been read, so up to ``per_host`` requests to one host
    can run at once.
    """

    def __init__(self, per_host: int = 4, timeout: float = 60.0):
        self.per_host = per_host
        self.timeout = timeout
        self._idle: Dict[Tuple[str, str, int], List[http.client.HTTPConnection]] = {}
        self._lock = threading.Lock()
        self.opened = 0  #: connections made so far (tests check reuse)

    def _take(self, key, reuse: bool = True) -> Tuple[http.client.HTTPConnection, bool]:
        with self._lock:
            idle = self._idle.get(key)
            if reuse and idle:
                return idle.pop(), True
        scheme, host, port = key
        cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        with self._lock:
            self.opened += 1
        return cls(host, port, timeout=self.timeout), False

    def _give_back(self, key, conn) -> None:
        with self._lock:
            idle = self._idle.setdefault(key, [])
            if len(idle) < self.per_host:
                conn.idle_since = time.monotonic()  # for ``idle_s`` on a failed request
                idle.append(conn)
                return
        conn.close()

    def close(self) -> None:
        with self._lock:
            conns = [c for cs in self._idle.values() for c in cs]
            self._idle.clear()
        for c in conns:
            c.close()

    def request(self, method: str, url: str, headers: Mapping[str, str], body=None,
                max_bytes: int = MAX_API_REPLY) -> Reply:
        """Send one request and read the whole (decompressed) reply, up to ``max_bytes``.

        A stale keep-alive connection is retried once on a fresh one. A body
        that can't be sent again (not ``None`` or ``bytes``: an upload) can't
        be retried, so it always gets a new connection, closed afterwards.
        """
        parts = urllib.parse.urlsplit(url)
        scheme = parts.scheme.lower()
        if scheme not in ("http", "https"):
            raise ValueError("only http(s) URLs")
        key = (scheme, parts.hostname or "", parts.port or (443 if scheme == "https" else 80))
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        replayable = body is None or isinstance(body, (bytes, bytearray))
        for attempt in (0, 1):
            conn, reused = self._take(key, reuse=replayable)
            idle_s = time.monotonic() - conn.idle_since if reused else None
            try:
                conn.request(method, target, body=body, headers=dict(headers))
                resp = conn.getresponse()
                try:
                    reply = self._read(resp, method, max_bytes)
                except BaseException:
                    resp.close()
                    raise
            except _RECONNECT_ERRORS as exc:
                exc.idle_s = idle_s  # None: a new connection
                conn.close()
                if reused and attempt == 0:
                    continue
                raise
            except BaseException as exc:
                exc.idle_s = idle_s
                conn.close()
                raise
            if resp.will_close or not replayable:
                conn.close()
            else:
                self._give_back(key, conn)
            return reply
        raise AssertionError("unreachable")

    @staticmethod
    def _read(resp: http.client.HTTPResponse, method: str, max_bytes: int) -> Reply:
        headers = {k.lower(): v for k, v in resp.getheaders()}
        if method == "HEAD":
            resp.read()
            return Reply(resp.status, headers, b"")
        raw = resp.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ReplyTooLarge(f"reply over {max_bytes} bytes")
        if headers.get("content-encoding", "").lower() == "gzip":
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            try:
                raw = d.decompress(raw, max_bytes + 1)
            except zlib.error as exc:
                raise TransientError(f"bad gzip reply: {exc}") from exc
            if len(raw) > max_bytes or d.unconsumed_tail:
                raise ReplyTooLarge(f"reply over {max_bytes} bytes")
        return Reply(resp.status, headers, raw)


# --------------------------------------------------------------------------- the client


class FlickrClient:
    """One Flickr account, one app's API key, one app's allowlist.

    ``allowed`` is required and has no default: the API method names this app
    may call, plus :data:`UPLOAD` to allow uploads. ``on_call`` is told about
    every request that counts against Flickr's hourly limit (each API call and
    each upload), so the app can keep its budget.
    """

    def __init__(self, api_key: str, api_secret: str, *, allowed: Iterable[str],
                 token: Optional[str] = None, token_secret: Optional[str] = None,
                 endpoints: Optional[Endpoints] = None, pool: Optional[HttpPool] = None,
                 on_call: Optional[Callable[[str], None]] = None,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep,
                 user_agent: str = "Cedarwood-FlickrClient"):
        if isinstance(allowed, str):
            raise TypeError("allowed must be a collection of names, not one string")
        allowed = frozenset(allowed)
        if not allowed:
            raise ValueError("an empty allowlist")
        bad = [m for m in allowed if m != UPLOAD and not (isinstance(m, str) and _METHOD_RE.match(m))]
        if bad:
            raise ValueError(f"not API method names: {bad}")
        if not api_key or not api_secret:
            raise ValueError("an API key and secret are needed")
        self.allowed = allowed
        self._key, self._secret = api_key, api_secret
        self._token, self._token_secret = token, token_secret
        self.endpoints = endpoints or Endpoints()
        self.pool = pool or HttpPool()
        self._on_call = on_call
        self._clock, self._sleep = clock, sleep
        self._ua = user_agent
        self._lock = threading.Lock()
        self._blocked_until = 0.0
        self._backoff = BACKOFF_START
        self._head_lock = threading.Lock()
        self._head_next = 0.0

    # ----------------------------------------------------------------- state

    @property
    def has_token(self) -> bool:
        return bool(self._token and self._token_secret)

    def set_token(self, token: str, token_secret: str) -> None:
        self._token, self._token_secret = token, token_secret

    def blocked_for(self) -> int:
        """Seconds until API requests may be sent again (0 if now)."""
        with self._lock:
            return max(0, math.ceil(self._blocked_until - self._clock()))

    def close(self) -> None:
        self.pool.close()

    # ----------------------------------------------------------------- helpers

    def _check_allowed(self, name: str) -> None:
        if name not in self.allowed:
            raise NotAllowed(f"{name!r} isn't in this app's allowlist")

    def _check_not_blocked(self) -> None:
        wait = self.blocked_for()
        if wait > 0:
            raise RateLimited(wait)

    def _oauth_params(self, with_token: bool = True) -> Dict[str, str]:
        p = {
            "oauth_consumer_key": self._key,
            "oauth_nonce": secrets.token_hex(16),
            "oauth_signature_method": "HMAC-SHA1",
            "oauth_timestamp": str(int(self._clock())),
            "oauth_version": "1.0",
        }
        if with_token:
            if not self.has_token:
                raise FlickrClientError("not logged in")
            p["oauth_token"] = self._token
        return p

    def _sign(self, method: str, url: str, params: Dict[str, str], token_secret: Optional[str]) -> None:
        params["oauth_signature"] = hmac_sha1(signature_base(method, url, params), self._secret, token_secret or "")

    def _headers(self, **extra: str) -> Dict[str, str]:
        h = {"User-Agent": self._ua, "Accept-Encoding": "gzip"}
        h.update(extra)
        return h

    def _counted(self, name: str) -> None:
        if self._on_call is not None:
            self._on_call(name)

    def _rate_limited(self, reply: Reply) -> RateLimited:
        try:
            asked = int(reply.headers.get("retry-after", "0"))
        except ValueError:
            asked = 0
        with self._lock:
            wait = max(asked, self._backoff)
            self._backoff = min(self._backoff * 2, BACKOFF_MAX)
            self._blocked_until = max(self._blocked_until, self._clock() + wait)
        return RateLimited(wait)

    def _succeeded(self) -> None:
        with self._lock:
            self._backoff = BACKOFF_START

    # ----------------------------------------------------------------- API calls

    def call(self, method: str, params: Optional[Mapping[str, object]] = None, *, http_method: str = "GET") -> dict:
        """Call one allowed API method and return Flickr's JSON reply.

        GET calls are retried up to :data:`READ_RETRIES` times on network and
        server errors. Raises :class:`NotAllowed` (nothing sent),
        :class:`RateLimited`, :class:`FlickrError`, :class:`HttpError` or
        :class:`TransientError`.
        """
        self._check_allowed(method)
        if method == UPLOAD:
            raise NotAllowed("use upload() for uploads")
        if http_method not in ("GET", "POST"):
            raise ValueError(http_method)
        retries = READ_RETRIES if http_method == "GET" else 0
        for attempt in range(retries + 1):
            self._check_not_blocked()
            q = {k: str(v) for k, v in (params or {}).items() if v is not None}
            q.update(method=method, format="json", nojsoncallback="1")
            q.update(self._oauth_params())
            self._sign(http_method, self.endpoints.rest, q, self._token_secret)
            encoded = urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
            self._counted(method)
            try:
                if http_method == "GET":
                    reply = self.pool.request("GET", f"{self.endpoints.rest}?{encoded}", self._headers())
                else:
                    reply = self.pool.request("POST", self.endpoints.rest, self._headers(
                        **{"Content-Type": "application/x-www-form-urlencoded"}), encoded.encode())
            except (OSError, http.client.HTTPException) as exc:
                if attempt < retries:
                    self._sleep(2 ** attempt)
                    continue
                raise TransientError(str(exc)) from exc
            if reply.status == 429:
                raise self._rate_limited(reply)
            if reply.status >= 500:
                if attempt < retries:
                    self._sleep(2 ** attempt)
                    continue
                raise TransientError(f"HTTP {reply.status}")
            if reply.status != 200:
                raise HttpError(reply.status)
            try:
                data = json.loads(reply.body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise TransientError("Flickr's reply wasn't JSON") from exc
            if not isinstance(data, dict):
                raise TransientError("Flickr's reply wasn't a JSON object")
            if data.get("stat") != "ok":
                raise FlickrError(_error_code(data.get("code")), str(data.get("message") or ""))
            self._succeeded()
            return data
        raise AssertionError("unreachable")

    # ----------------------------------------------------------------- uploads

    def upload(self, fileobj: IO[bytes], size: int, filename: str, params: Mapping[str, object], *,
               content_type: str = "application/octet-stream",
               on_progress: Optional[Callable[[int], None]] = None) -> int:
        """Upload one new item from an open file and return its Flickr ID.

        The file is streamed from its current position; exactly ``size``
        bytes are sent. ``params`` are the upload's fields (title, tags,
        privacy and so on), chosen by the app. Not retried here.
        """
        self._check_allowed(UPLOAD)
        self._check_not_blocked()
        if size < 0:
            raise ValueError("size")
        fields = {k: str(v) for k, v in params.items() if v is not None}
        if "photo" in fields or any(k.startswith("oauth_") for k in fields):
            raise ValueError("reserved upload field")
        fields.update(self._oauth_params())
        self._sign("POST", self.endpoints.upload, fields, self._token_secret)

        boundary = "----cedarwood" + secrets.token_hex(16)
        head = b"".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{_field_name(k)}"\r\n\r\n'.encode()
            + v.encode("utf-8") + b"\r\n"
            for k, v in fields.items()
        )
        safe_name = _field_name(filename) or "file"
        head += (f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="{safe_name}"\r\n'
                 f"Content-Type: {content_type}\r\n\r\n").encode("utf-8")
        tail = f"\r\n--{boundary}--\r\n".encode()
        length = len(head) + size + len(tail)

        def body() -> Iterator[bytes]:
            yield head
            sent = 0
            while sent < size:
                chunk = fileobj.read(min(_CHUNK, size - sent))
                if not chunk:
                    raise FlickrClientError("the file got shorter while uploading")
                sent += len(chunk)
                if on_progress is not None:
                    on_progress(sent)
                yield chunk
            yield tail

        headers = self._headers(**{"Content-Type": f"multipart/form-data; boundary={boundary}",
                                   "Content-Length": str(length)})
        self._counted(UPLOAD)
        try:
            reply = self.pool.request("POST", self.endpoints.upload, headers, body(), max_bytes=MAX_SMALL_REPLY)
        except (OSError, http.client.HTTPException) as exc:
            raise TransientError(str(exc)) from exc
        if reply.status == 429:
            raise self._rate_limited(reply)
        if reply.status >= 500:
            raise TransientError(f"HTTP {reply.status}")
        if reply.status != 200:
            raise HttpError(reply.status)
        item = parse_upload_reply(reply.body)
        self._succeeded()
        return item

    # ----------------------------------------------------------------- image servers (not API calls)

    def _image_url_ok(self, url: str) -> bool:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.scheme.lower() != self.endpoints.image_scheme:
            return False
        return any(host == h or (h.startswith(".") and host.endswith(h)) for h in self.endpoints.image_hosts)

    def head_size(self, url: str) -> Optional[int]:
        """The size of an original on the image server; None if the server answers but
        gives no size; ``UNKNOWN_SIZE`` if the original isn't there. Read-only; not an API call."""
        if not self._image_url_ok(url):
            raise NotAllowed("size checks only go to Flickr's image servers")
        self._pace_images()
        try:
            reply = self.pool.request("HEAD", url, {"User-Agent": self._ua})
        except (OSError, http.client.HTTPException) as exc:
            raise TransientError(str(exc)) from exc
        try:
            n: Optional[int] = int(reply.headers.get("content-length", ""))
        except ValueError:
            n = None
        if reply.status in (404, 410):
            return UNKNOWN_SIZE
        if reply.status == 429 or reply.status >= 500:
            raise TransientError(f"HTTP {reply.status}")
        if reply.status != 200:
            raise HttpError(reply.status)
        if n is None:
            return None
        if n == 0:
            return UNKNOWN_SIZE  # no original is empty: not an answer to rule anything out with
        return n if n > 0 else None

    def _pace_images(self) -> None:
        with self._head_lock:
            now = self._clock()
            wait = self._head_next - now
            self._head_next = max(now, self._head_next) + HEAD_MIN_INTERVAL
        if wait > 0:
            self._sleep(wait)

    def get_image(self, url: str, max_bytes: int = MAX_IMAGE) -> Tuple[int, Optional[bytes]]:
        """``(HTTP status, the picture's bytes)`` from the image server; the bytes are ``None`` if it isn't there, is
        refused or is larger than ``max_bytes``. Network trouble, 429 and 5xx raise :class:`TransientError`.
        Read-only; not an API call."""
        if not self._image_url_ok(url):
            raise NotAllowed("pictures only come from Flickr's image servers")
        self._pace_images()
        try:
            reply = self.pool.request("GET", url, {"User-Agent": self._ua}, max_bytes=max_bytes)
        except ReplyTooLarge:
            return 200, None
        except (OSError, http.client.HTTPException) as exc:
            raise TransientError(str(exc)) from exc
        if reply.status == 429 or reply.status >= 500:
            error = TransientError(f"HTTP {reply.status}")
            error.status = reply.status
            if reply.status == 429:
                asked = reply.headers.get("retry-after", "")
                error.retry_after = int(asked) if asked.isdigit() else 0
            raise error
        length = reply.headers.get("content-length", "")
        if length.isdigit() and "content-encoding" not in reply.headers and len(reply.body) < int(length):
            raise TransientError("the picture's download was cut short")
        return reply.status, reply.body if reply.status == 200 and reply.body else None

    # ----------------------------------------------------------------- login (OAuth 1.0a)

    def _oauth_step(self, step: str, extra: Dict[str, str], token_secret: str) -> Dict[str, str]:
        url = self.endpoints.oauth + step
        p = self._oauth_params(with_token=False)
        p.update(extra)
        self._sign("GET", url, p, token_secret)
        try:
            reply = self.pool.request("GET", f"{url}?{urllib.parse.urlencode(p, quote_via=urllib.parse.quote)}",
                                      self._headers(), max_bytes=MAX_SMALL_REPLY)
        except (OSError, http.client.HTTPException) as exc:
            raise TransientError(str(exc)) from exc
        if reply.status == 429:
            raise self._rate_limited(reply)
        if reply.status != 200:
            raise HttpError(reply.status, reply.body[:200].decode("utf-8", "replace"))
        answer = dict(urllib.parse.parse_qsl(reply.body.decode("utf-8", "replace")))
        if "oauth_token" not in answer or "oauth_token_secret" not in answer:
            raise FlickrClientError("Flickr's login reply was incomplete")
        return answer

    def request_token(self, callback: str) -> Tuple[str, str]:
        """Login step 1: a temporary token and secret."""
        a = self._oauth_step("request_token", {"oauth_callback": callback}, "")
        return a["oauth_token"], a["oauth_token_secret"]

    def authorize_url(self, request_token: str, perms: str) -> str:
        """Login step 2: the page where the user approves. ``perms`` is chosen
        by the app (FlickrSync passes ``write``)."""
        if perms not in PERMS:
            raise ValueError(f"perms must be one of {PERMS}")
        return self.endpoints.oauth + "authorize?" + urllib.parse.urlencode(
            {"oauth_token": request_token, "perms": perms})

    def access_token(self, request_token: str, request_secret: str, verifier: str) -> Dict[str, str]:
        """Login step 3: swap the approved temporary token for the real one.
        Stores it in this client and returns Flickr's answer (token, secret,
        ``user_nsid``, ``username``)."""
        a = self._oauth_step("access_token", {"oauth_token": request_token, "oauth_verifier": verifier},
                             request_secret)
        self.set_token(a["oauth_token"], a["oauth_token_secret"])
        return a


def _field_name(name: str) -> str:
    """A multipart field or file name with quotes and line breaks removed."""
    return re.sub(r'["\r\n\\]', "_", name)


def parse_upload_reply(body: bytes) -> int:
    """The new item's ID from the upload endpoint's XML reply."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise TransientError("the upload reply wasn't XML") from exc
    if root.tag != "rsp":
        raise TransientError("unexpected upload reply")
    if root.get("stat") == "ok":
        text = (root.findtext("photoid") or "").strip()
        if text.isdigit():
            return int(text)
        raise TransientError("the upload reply had no item ID")
    err = root.find("err")
    raise FlickrError(_error_code(err.get("code") if err is not None else None),
                      err.get("msg", "") if err is not None else "")


def _error_code(value: object) -> int:
    """A reply's error code as a number, or ``UNKNOWN_CODE`` if it isn't one."""
    if isinstance(value, bool):
        return UNKNOWN_CODE
    if isinstance(value, int):
        return value if value >= 0 else UNKNOWN_CODE
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return UNKNOWN_CODE
