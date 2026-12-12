"""Setup steps 4, 5 and 7 (PLAN.md -> *Build order* 9d-3; decisions #138, #139): the Flickr API key, connecting the
account, and how the first library read is getting on.

The only Flickr traffic from here is the OAuth login steps and ``flickr.test.login``; the library itself is read by
the engine's ``library-first`` job. After saving, only the last four characters of the key are ever sent to the page,
never the whole key, the secret or a token. A key or a login is saved only after Flickr has accepted it.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Optional

from flickrcommon import flickrclient as fc
from flickrsync import config, flickr, shared
from flickrsync.db import REASON, STATUS

_CREDENTIAL = re.compile(r"^[0-9A-Za-z]{8,128}$")
_CODE = re.compile(r"^[0-9A-Za-z-]{4,64}$")

KEY_REFUSED = ("Flickr didn't accept that key and secret. Copy both again from your Flickr apps page. "
               "Nothing was saved.")
#: The page holds no outside address of its own; it is given these (all plain links the user clicks).
CREATE_APP = "https://www.flickr.com/services/apps/create/"
MY_APPS = "https://www.flickr.com/services/apps/by/me"
PHOTOS = "https://www.flickr.com/photos/"

NO_CONNECTION = "The connection to Flickr failed. Nothing was saved. Try again in a moment."
STILL_SENDING = "An upload is still being sent. Wait for it to finish, then try again."
LOST_AFTER_CODE = ("Flickr accepted the code, but the connection failed before the account could be checked. "
                   "Nothing was saved. Press Connect to Flickr to get a new code.")
CODE_REFUSED = ("That code wasn't accepted. Check it, or press Cancel and then Connect to Flickr to get a new one. "
                "Nothing was saved.")


class FlickrSetupError(ValueError):
    """The request can't be done; the text is shown to the user. ``extra`` goes to the page with it."""

    def __init__(self, message: str, extra: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.extra = extra or {}


def _lost(exc: Exception) -> bool:
    """Did the connection or Flickr's server fail?"""
    return isinstance(exc, (fc.TransientError, fc.RateLimited, fc.HttpError, OSError))


def read_failure(exc: BaseException) -> str:
    """Why a library read failed, for step 7: ``login``, ``connection`` or ``other``."""
    if isinstance(exc, fc.HttpError) and exc.status == 401:
        return "login"
    if isinstance(exc, fc.FlickrError) and exc.code in (96, 97, 98, 99):  # not 100, a bad key: connecting again can't help
        return "login"
    return "connection" if _lost(exc) else "other"


def _refused(exc: Exception) -> bool:
    """Did Flickr say no (rather than fail to answer)?"""
    if isinstance(exc, fc.HttpError):
        return exc.status in (400, 401, 403)
    return isinstance(exc, fc.FlickrError)


def _client(services: Any, login: config.Login) -> Any:
    return services._client_factory(login, on_call=services._on_call)


def _close(client: Any) -> None:
    close = getattr(client, "close", None)
    if close is not None:
        close()


def _changed(services: Any) -> None:
    services.setup_login = None  # a login that was half done belongs to the old key or account
    services.setup_list_in_way = False
    services.rewire()
    services._setup_progress = None
    services._setup_gate = None


# ------------------------------------------------------------------------------------------------------ step 4


def save_key(services: Any, key: Any, secret: Any) -> None:
    """Check the key with Flickr, then keep it. A new key drops the saved login (it belongs to the old key)."""
    key = key.strip() if isinstance(key, str) else ""
    secret = secret.strip() if isinstance(secret, str) else ""
    if not (_CREDENTIAL.match(key) and _CREDENTIAL.match(secret)):
        raise FlickrSetupError("Paste both the key and the secret, exactly as Flickr shows them.")
    login = config.Login(key, secret)
    client = _client(services, login)
    try:
        client.request_token("oob")
    except (fc.FlickrClientError, OSError) as exc:
        raise FlickrSetupError(KEY_REFUSED if _refused(exc) else NO_CONNECTION) from exc
    finally:
        _close(client)
    old = services.login
    if old is not None and (old.api_key, old.api_secret) == (key, secret):
        return  # the same key again: keep the login
    config.save_login(Path(services.data), login)
    _changed(services)


# ------------------------------------------------------------------------------------------------------ step 5


def connect(services: Any) -> str:
    """Begin a login. Returns the Flickr page where the user approves upload access."""
    login = services.login
    if login is None:
        raise FlickrSetupError("Save your Flickr API key first (step 4).")
    client = _client(services, config.Login(login.api_key, login.api_secret))
    try:
        token, secret, url = flickr.begin_login(client)
    except (fc.FlickrClientError, OSError) as exc:
        raise FlickrSetupError(KEY_REFUSED if _refused(exc) else NO_CONNECTION) from exc
    finally:
        _close(client)
    services.setup_list_in_way = False
    services.setup_login = {"token": token, "secret": secret, "url": url}  # in memory only
    return url


def cancel(services: Any) -> None:
    services.setup_login = None


def forget_library(services: Any) -> None:
    """Switch this computer to another account (decision #141). Only after a login was refused for no other reason
    than this computer's library list; the user then connects again. The file history stays. **Start upload now** has
    to be pressed again, and an upload cut off under the old account becomes a Problem rather than being queued for the
    new one (decision #151)."""
    if not getattr(services, "setup_list_in_way", False) or services.client is not None:
        raise FlickrSetupError("There is nothing to forget. Press Connect to Flickr first.")
    if services.sending():  # if its answer were lost, it could be queued again for the new account (#155)
        raise FlickrSetupError(STILL_SENDING)
    services.setup.ask_to_start_again()  # first: if a later line fails, nothing starts without a new press
    services.setup.save(Path(services.data))
    _set_aside_interrupted(services, int(services.clock()))
    services.catalog.forget()
    services.setup_list_in_way = False
    services._setup_progress = None
    services._setup_gate = None
    services._refresh_pauses()


def _set_aside_interrupted(services: Any, now: int) -> None:
    if services.uploader is not None:
        services.uploader.set_aside_interrupted(now)
        return
    with services.db.transaction() as con:  # no shared folder just now, so no history line to write
        con.execute("UPDATE files SET status = ?, status_t = ?, reason = ? WHERE status = ?",
                    (STATUS.PROBLEM, now, REASON.INTERRUPTED, STATUS.UPLOADING))


def _other_computers(services: Any, nsid: str, now: int) -> Optional[Dict[str, Any]]:
    """When a computer in use is on another account than ``nsid``: those accounts, the computer to name, and whether
    some others are on ``nsid``."""
    from flickrsync import setuptab
    peers, gone = setuptab._peers(services, now), setuptab.forgotten(services)
    odd = shared.different_accounts(peers, services.me, nsid, now, gone)
    if not odd:
        return None
    named = odd[0].hb
    return {"others": sorted({p.hb.account_nsid for p in odd}),
            "mixed": nsid in shared.accounts_in_use(peers, services.me, now, gone),
            "computer": {"name": named.name, "nsid": named.account_nsid, "seen_t": named.last_seen_t}}


def finish(services: Any, code: Any, now: int) -> None:
    """Swap the code for a login, check it, and keep it only if it is the account this setup already belongs to."""
    pending = getattr(services, "setup_login", None)
    login = services.login
    if pending is None or login is None:
        raise FlickrSetupError("Press Connect to Flickr first.")
    code = re.sub(r"\s+", "", code) if isinstance(code, str) else ""
    if not _CODE.match(code):
        raise FlickrSetupError("Type the code Flickr showed you.")
    client = _client(services, config.Login(login.api_key, login.api_secret))
    got = None
    try:
        got = flickr.finish_login(client, pending["token"], pending["secret"], code)
        nsid, user = flickr.test_login(client)
    except (fc.FlickrClientError, OSError) as exc:
        if got is not None:  # the code is used up: only a new one will do
            services.setup_login = None
            raise FlickrSetupError(LOST_AFTER_CODE if _lost(exc) and not _refused(exc)
                                   else f"{exc}. Nothing was saved.") from exc
        if _refused(exc):
            raise FlickrSetupError(CODE_REFUSED) from exc
        if _lost(exc):
            raise FlickrSetupError(NO_CONNECTION) from exc
        raise FlickrSetupError(f"{exc}. Nothing was saved.") from exc
    finally:
        _close(client)
    nsid = nsid or got.get("user_nsid", "")
    user = user or got.get("username", "")
    if not nsid:
        raise FlickrSetupError("Flickr didn't say which account this is. Nothing was saved. Try again.")
    theirs = _other_computers(services, nsid, now)
    listed = services.catalog.meta("account_nsid")  # whose library this computer's list is
    wanted = theirs["others"] if theirs else ([listed] if listed and listed != nsid else [])
    if wanted:
        services.setup_login = None
        peers = theirs is not None  # other computers on another account can't be overridden
        services.setup_list_in_way = not peers
        whose = "your other computers use" if peers else "this computer's library list belongs to"
        said = ("Not all your computers are on this account." if theirs and theirs["mixed"]
                else f"This is a different account from the one {whose}.")
        raise FlickrSetupError(f"{said} Nothing was saved.",
                               {"mismatch": {"name": user, "nsid": nsid, "others": wanted, "peers": peers,
                                             "computer": theirs["computer"] if theirs else None}})
    config.save_login(Path(services.data), config.Login(
        login.api_key, login.api_secret, got["oauth_token"], got["oauth_token_secret"], nsid, user or None))
    services.catalog.set_meta("account_nsid", nsid)
    _changed(services)
    services.engine.make_due("library-first")


# ------------------------------------------------------------------------------------------------------ step 7


def retry_library(services: Any) -> None:
    if services.client is None:
        raise FlickrSetupError("Connect your Flickr account first (step 5).")
    services.engine.make_due("library-first")


def _source(services: Any) -> Dict[str, Optional[str]]:
    """Where the library list first came from: ``flickr``, ``shared`` or ``package``, with the other computer's name
    if it is one we hear from. Both are ``None`` for a list made before this was remembered, or our own."""
    kind, _, computer = (services.catalog.meta("source") or "").partition(":")
    if kind not in ("flickr", "shared", "package") or computer == services.me:
        return {"source": None, "computer": None}
    name = next((p.hb.name for p in services.peer_info if p.id == computer), None)
    return {"source": kind, "computer": name}


def library(services: Any, now: int) -> Dict[str, Any]:
    """``waiting`` (not connected), ``reading``, ``failed`` or ``done``, with what the progress bar needs."""
    catalog = services.catalog
    if catalog.ready:
        count = services.db.con.execute("SELECT COUNT(*) FROM cat.photos").fetchone()[0]
        return {"state": "done", "count": count, **_source(services)}
    if services.client is None:
        return {"state": "waiting"}
    got = catalog.progress
    if got is None:
        job = services.engine.job("library-first")
        if job is not None and job.failures:
            return {"state": "failed", "why": getattr(services.jobs, "library_error", None) or "other"}
        return {"state": "reading", "done": 0, "total": 0, "left_s": None}
    done, total, since = got["done"], got["total"], got["since"]
    if total:
        done = min(done, total)
    left = None
    if total and done and now - since >= 20:  # too early to guess before then
        left = int((total - done) * (now - since) / done)
    return {"state": "reading", "done": done, "total": total, "left_s": left}


def page(services: Any, now: int) -> Dict[str, Any]:
    """Steps 4, 5 and 7. Nothing secret is in it."""
    login = services.login
    pending = getattr(services, "setup_login", None)
    connected = bool(login is not None and login.connected and services.client is not None)
    other = None  # a computer in use on another account than this one: uploads are paused until that is settled
    if connected and login.user_nsid:
        theirs = _other_computers(services, login.user_nsid, now)
        if theirs:
            other = {k: theirs["computer"][k] for k in ("name", "nsid")}
    return {"other": other,
            "key_tail": login.api_key[-4:] if login is not None else None,
            "connected": connected,
            "name": login.user_name if connected else None,
            "nsid": login.user_nsid if connected else None,
            "approve_url": pending["url"] if pending else None,
            "create_url": CREATE_APP, "apps_url": MY_APPS, "photos_url": PHOTOS, "site_url": PHOTOS.split("photos/")[0],
            "library": library(services, now)}
