"""The general parts of a localhost API that other apps on the same computer can call
(spec 12.1-12.2): request checks, pairing, tokens, permissions and rate limits.

It has no HTTP server and no endpoints of its own; an app's server uses these
pieces. Nothing here knows about Flickr; the client header name, the port and
the permission names are passed in by the app.

Security rules (CLAUDE.md, safety rule 14):

* Only ``127.0.0.1`` / ``localhost`` Host headers on the app's port.
* The app's custom header on every call, JSON content type on every POST, and no
  ``Origin`` header: browsers send one on cross-site requests and can't add a
  custom header without permission, so web pages are kept out.
* Tokens are 32 random bytes, handed out once, and stored only as SHA-256 hashes.
* Pending pairings live only in memory: at most 5, gone after 10 minutes.
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from .apps import valid_app_name

PAIRING_TTL = 10 * 60
MAX_PENDING_PAIRINGS = 5
MAX_PAIRED_APPS = 20
_LAST_USED_RESOLUTION = 3600  # update last_used_t at most hourly, to avoid a write per call


class ApiError(Exception):
    """An error answer: HTTP status, spec error code and a message for people."""

    def __init__(self, status: int, code: str, message: str, retry_after: Optional[int] = None):
        super().__init__(message)
        self.status, self.code, self.message, self.retry_after = status, code, message, retry_after

    def body(self) -> dict:
        return {"error": self.code, "message": self.message}


def bad_request(msg: str) -> ApiError:
    return ApiError(400, "bad_request", msg)


def unauthorized(msg: str = "Missing, wrong or revoked token; pair again") -> ApiError:
    return ApiError(401, "unauthorized", msg)


def not_allowed(msg: str) -> ApiError:
    return ApiError(403, "not_allowed", msg)


def slow_down(retry_after: int, msg: str = "Too many calls") -> ApiError:
    return ApiError(429, "slow_down", f"{msg}; wait {retry_after} seconds", retry_after)


# --------------------------------------------------------------------------- request checks


def check_request(
    method: str,
    headers: Mapping[str, str],
    *,
    port: int,
    client_header: str,
) -> str:
    """Check a request's headers before anything else; return the calling app's name.

    Raises :class:`ApiError` (400/401-style refusals are all 400 here, so a web
    page learns nothing) if the Host isn't this computer on ``port``, the
    custom header is missing or not an app name, a browser ``Origin`` is
    present, or a POST isn't JSON. ``headers`` must be case-insensitive (like
    ``http.client.HTTPMessage``) or use the canonical capitalisation.
    """
    host = (headers.get("Host") or "").strip().lower()
    if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
        raise bad_request("Requests must be addressed to this computer")
    if headers.get("Origin") is not None:
        raise bad_request("Browser requests aren't accepted")
    app = (headers.get(client_header) or "").strip()
    if not valid_app_name(app):
        raise bad_request(f"The {client_header} header must name the calling app")
    if method.upper() in ("POST", "PUT", "PATCH"):
        ctype = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise bad_request("POST bodies must be application/json")
    return app


def bearer_token(headers: Mapping[str, str]) -> Optional[str]:
    value = (headers.get("Authorization") or "").strip()
    if value[:7].lower() != "bearer ":
        return None
    token = value[7:].strip()
    return token or None


# --------------------------------------------------------------------------- permissions


class Permissions:
    """Maps permission names to bits. The app defines the names (e.g. ``check``, ``upload``)."""

    def __init__(self, names: Iterable[str]):
        self.bits = {name: 1 << i for i, name in enumerate(names)}

    def to_bits(self, names: Iterable[str]) -> int:
        out = 0
        for n in names:
            if n not in self.bits:
                raise bad_request(f"Unknown permission {n!r}")
            out |= self.bits[n]
        return out

    def to_names(self, bits: int) -> List[str]:
        return [n for n, b in self.bits.items() if bits & b]


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


# --------------------------------------------------------------------------- paired apps (stored)

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_apps (
  app         TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  version     TEXT NOT NULL,
  token_hash  BLOB NOT NULL UNIQUE,
  perms       INTEGER NOT NULL,
  paired_t    INTEGER NOT NULL,
  last_used_t INTEGER
) WITHOUT ROWID;
"""


@dataclass(frozen=True)
class Grant:
    app: str
    perms: int


@dataclass(frozen=True)
class PairedApp:
    app: str
    name: str
    version: str
    perms: int
    paired_t: int
    last_used_t: Optional[int]


class PairedApps:
    """Paired apps in the app's own SQLite database (``api_apps``).

    Only the SHA-256 of each token is stored, so a copy of the database can't be
    used to call the API. The caller owns the connection and its transactions
    are committed here per change.
    """

    def __init__(self, con: sqlite3.Connection):
        self.con = con
        con.executescript(SCHEMA)

    def save(self, app: str, name: str, version: str, token: str, perms: int, now: int) -> None:
        with self.con:
            exists = self.con.execute("SELECT 1 FROM api_apps WHERE app = ?", (app,)).fetchone()
            if not exists:
                n = self.con.execute("SELECT count(*) FROM api_apps").fetchone()[0]
                if n >= MAX_PAIRED_APPS:
                    raise ApiError(409, "not_ready", f"At most {MAX_PAIRED_APPS} apps can be paired; revoke one first")
            self.con.execute(
                "INSERT INTO api_apps (app, name, version, token_hash, perms, paired_t, last_used_t) VALUES (?,?,?,?,?,?,NULL) "
                "ON CONFLICT(app) DO UPDATE SET name=excluded.name, version=excluded.version, "
                "token_hash=excluded.token_hash, perms=excluded.perms, paired_t=excluded.paired_t, last_used_t=NULL",
                (app, name, version, hash_token(token), perms, now),
            )

    def authenticate(self, token: Optional[str], app: str, now: int) -> Grant:
        """The grant for ``token``, which must belong to ``app`` (the custom header).
        Raises a 401 :class:`ApiError` otherwise."""
        if not token:
            raise unauthorized()
        row = self.con.execute(
            "SELECT app, perms, last_used_t FROM api_apps WHERE token_hash = ?", (hash_token(token),)
        ).fetchone()
        if row is None or row[0] != app:
            raise unauthorized()
        if row[2] is None or now - row[2] >= _LAST_USED_RESOLUTION:
            with self.con:
                self.con.execute("UPDATE api_apps SET last_used_t = ? WHERE app = ?", (now, app))
        return Grant(row[0], row[1])

    def set_perms(self, app: str, perms: int) -> bool:
        with self.con:
            return self.con.execute("UPDATE api_apps SET perms = ? WHERE app = ?", (perms, app)).rowcount == 1

    def revoke(self, app: str) -> bool:
        with self.con:
            return self.con.execute("DELETE FROM api_apps WHERE app = ?", (app,)).rowcount == 1

    def list(self) -> List[PairedApp]:
        rows = self.con.execute(
            "SELECT app, name, version, perms, paired_t, last_used_t FROM api_apps ORDER BY app"
        ).fetchall()
        return [PairedApp(*r) for r in rows]


def require(grant: Grant, perms: Permissions, name: str) -> None:
    if not grant.perms & perms.bits[name]:
        raise not_allowed(f"This app hasn't been allowed to {name}")


# --------------------------------------------------------------------------- pairing (in memory)


@dataclass
class Pairing:
    id: str
    app: str
    name: str
    version: str
    wants: int
    created_t: int
    state: str = "pending"  #: pending, approved, denied (spec 12.2)
    token: Optional[str] = field(default=None, repr=False)  #: held only until collected once
    allowed: int = 0


class PairingBook:
    """Pending pairing requests, held only in memory.

    * :meth:`request` (an app asks), at most 5 waiting at once.
    * :meth:`approve` / :meth:`deny` (the user decides on the dashboard).
    * :meth:`poll` (the app asks how it went). The token is handed over once;
      after that, or 10 minutes after the request, or after a restart, the
      answer is ``expired``.
    """

    def __init__(self, paired: PairedApps, perms: Permissions, max_pending: int = MAX_PENDING_PAIRINGS,
                 ttl: int = PAIRING_TTL):
        self.paired, self.perms = paired, perms
        self.max_pending, self.ttl = max_pending, ttl
        self._items: Dict[str, Pairing] = {}
        self._lock = threading.Lock()

    def _expire(self, now: int) -> None:
        for pid in [p.id for p in self._items.values() if now - p.created_t >= self.ttl]:
            del self._items[pid]

    def request(self, body: object, header_app: str, now: int) -> dict:
        if not isinstance(body, dict):
            raise bad_request("Expected a JSON object")
        app, name, version, wants = body.get("app"), body.get("name"), body.get("version"), body.get("wants")
        if app != header_app or not valid_app_name(app):
            raise bad_request("'app' must be the app name, the same as in the client header")
        for label, value, limit in (("name", name, 100), ("version", version, 40)):
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise bad_request(f"'{label}' must be text of at most {limit} characters")
        if not isinstance(wants, list) or not wants or not all(isinstance(w, str) for w in wants):
            raise bad_request("'wants' must list the permissions asked for")
        bits = self.perms.to_bits(wants)
        with self._lock:
            self._expire(now)
            waiting = [p for p in self._items.values() if p.state == "pending"]
            for p in waiting:
                if p.app == app:  # asking again replaces the earlier request
                    del self._items[p.id]
                    waiting.remove(p)
                    break
            if len(waiting) >= self.max_pending:
                raise slow_down(60, "Too many pairing requests are waiting")
            pid = "p_" + secrets.token_hex(8)
            self._items[pid] = Pairing(pid, app, name.strip(), version.strip(), bits, now)
        return {"pairing_id": pid, "state": "pending"}

    def poll(self, pairing_id: str, header_app: str, now: int) -> dict:
        with self._lock:
            self._expire(now)
            p = self._items.get(pairing_id)
            if p is None or p.app != header_app:
                return {"state": "expired"}
            if p.state == "approved":
                del self._items[pairing_id]  # the token is handed out once
                return {"state": "approved", "token": p.token, "allowed": self.perms.to_names(p.allowed)}
            if p.state == "denied":
                del self._items[pairing_id]
                return {"state": "denied"}
            return {"state": "pending"}

    def pending(self, now: int) -> List[Pairing]:
        """Requests waiting for the user, oldest first (for the dashboard)."""
        with self._lock:
            self._expire(now)
            return sorted((p for p in self._items.values() if p.state == "pending"), key=lambda p: p.created_t)

    def approve(self, pairing_id: str, allowed: Iterable[str], now: int) -> bool:
        """The user allowed the app, with ``allowed`` permissions (a subset of what it asked for)."""
        bits = self.perms.to_bits(allowed)
        with self._lock:
            self._expire(now)
            p = self._items.get(pairing_id)
            if p is None or p.state != "pending":
                return False
            bits &= p.wants
            if not bits:
                p.state = "denied"
                return True
            token = secrets.token_urlsafe(32)
            self.paired.save(p.app, p.name, p.version, token, bits, now)
            p.state, p.token, p.allowed = "approved", token, bits
            return True

    def deny(self, pairing_id: str, now: int) -> bool:
        with self._lock:
            self._expire(now)
            p = self._items.get(pairing_id)
            if p is None or p.state != "pending":
                return False
            p.state = "denied"
            return True


# --------------------------------------------------------------------------- rate limits


class RateLimiter:
    """Token buckets per key (e.g. per app and endpoint), with a fixed number of keys.

    ``allow`` returns 0 if the call may go ahead, or the whole seconds to wait.
    The least recently used key is dropped when ``max_keys`` is reached, so
    memory stays bounded.
    """

    def __init__(self, rate_per_s: float, burst: float, max_keys: int = 128):
        self.rate, self.burst, self.max_keys = rate_per_s, burst, max_keys
        self._buckets: Dict[str, Tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, now: float, cost: float = 1.0) -> int:
        with self._lock:
            tokens, last = self._buckets.pop(key, (self.burst, now))
            tokens = min(self.burst, tokens + max(0.0, now - last) * self.rate)
            if tokens >= cost:
                self._buckets[key] = (tokens - cost, now)
                wait = 0
            else:
                self._buckets[key] = (tokens, now)
                wait = max(1, int(-(-(cost - tokens) // self.rate)))
            while len(self._buckets) > self.max_keys:
                del self._buckets[next(iter(self._buckets))]
            return wait

    def check(self, key: str, now: float, cost: float = 1.0) -> None:
        wait = self.allow(key, now, cost)
        if wait:
            raise slow_down(wait)


# --------------------------------------------------------------------------- lookup limits (spec 12.4, 12.7)

MAX_UNKNOWN_CHECKS = 200  # files not in the app's records that one call may check
LOOKUP_CACHE_MAX = 5000
LOOKUP_CACHE_TTL = 30.0  # seconds
MAX_CONCURRENT_LOOKUPS = 2
UNKNOWN_CHECKS_PER_S = 50  # for ``RateLimiter(UNKNOWN_CHECKS_PER_S, burst)``; cost = files checked


def split_unknown(indexes: Iterable[int], limit: int = MAX_UNKNOWN_CHECKS) -> Tuple[List[int], List[int]]:
    """Split the positions of unknown files into (to check now, to answer ``not_checked``)."""
    items = list(indexes)
    return items[:limit], items[limit:]


class LookupCache:
    """Short-lived answers for files the app doesn't track, with a fixed size.

    The key should include the file's ``size`` and ``mtime`` so a changed file
    never hits. Upload requests must not use it (spec 12.5). Time is passed in.
    """

    def __init__(self, max_entries: int = LOOKUP_CACHE_MAX, ttl: float = LOOKUP_CACHE_TTL):
        self.max_entries, self.ttl = max_entries, ttl
        self._items: Dict[object, Tuple[float, object]] = {}
        self._lock = threading.Lock()

    def get(self, key: object, now: float):
        with self._lock:
            hit = self._items.get(key)
            if hit is None:
                return None
            if now - hit[0] >= self.ttl or now < hit[0]:
                del self._items[key]
                return None
            return hit[1]

    def put(self, key: object, value: object, now: float) -> None:
        with self._lock:
            self._items.pop(key, None)
            self._items[key] = (now, value)
            while len(self._items) > self.max_entries:
                del self._items[next(iter(self._items))]  # oldest first

    def __len__(self) -> int:
        return len(self._items)


class ConcurrencyGate:
    """At most ``limit`` lookups at once; a further one is refused with 429 ``slow_down``."""

    def __init__(self, limit: int = MAX_CONCURRENT_LOOKUPS, retry_after: int = 1):
        self._sem = threading.BoundedSemaphore(limit)
        self.retry_after = retry_after

    def __enter__(self):
        if not self._sem.acquire(blocking=False):
            raise slow_down(self.retry_after, "Too many lookups at once")
        return self

    def __exit__(self, *exc) -> None:
        self._sem.release()


class WaitTicket:
    """One waiting long-poll call. ``superseded`` is set when a newer call replaces it."""

    def __init__(self) -> None:
        self.superseded = threading.Event()


class OneWaiter:
    """At most one waiting call per app (spec 12.7): a new one ends the older with an empty answer."""

    def __init__(self) -> None:
        self._current: Dict[str, WaitTicket] = {}
        self._lock = threading.Lock()

    def begin(self, app: str) -> WaitTicket:
        ticket = WaitTicket()
        with self._lock:
            old = self._current.get(app)
            self._current[app] = ticket
        if old is not None:
            old.superseded.set()
        return ticket

    def end(self, app: str, ticket: WaitTicket) -> None:
        with self._lock:
            if self._current.get(app) is ticket:
                del self._current[app]
