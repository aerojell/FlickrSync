"""FlickrSync's Flickr access: its allowlist on top of ``flickrcommon.flickrclient``.

Safety rules 1-3 live here. The client can only call ``flickr.test.login`` and
``flickr.people.getPhotos`` and use the upload endpoint; anything else is
refused before a request is built. Login asks for ``write`` permission, never
``delete``. There is no code for the replace endpoint, and nothing here edits,
tags, moves or deletes an existing item or touches albums.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

from typing import IO, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

from flickrcommon import flickrclient as fc
from flickrcommon.flickrclient import UPLOAD, FlickrClient

TEST_LOGIN = "flickr.test.login"
GET_PHOTOS = "flickr.people.getPhotos"

#: Everything FlickrSync may ask Flickr to do (CLAUDE.md safety rule 1).
ALLOWED = frozenset({TEST_LOGIN, GET_PHOTOS, UPLOAD})

#: The OAuth permission FlickrSync asks for (rule 2). Never "delete".
PERMISSION = "write"

PAGE_SIZE = 500
#: What the catalog needs from each library item (PLAN.md -> Duplicate detection).
EXTRAS = "date_taken,date_upload,o_dims,original_format,media,machine_tags,url_o"

_PRIVACY = {
    "private": (0, 0, 0),
    "friends": (0, 1, 0),
    "family": (0, 0, 1),
    "friends_family": (0, 1, 1),
    "public": (1, 0, 0),
}


def new_client(login, *, on_call: Optional[Callable[[str], None]] = None, **kw) -> FlickrClient:
    """A client for this account's key (a ``config.Login``), limited to FlickrSync's allowlist."""
    return FlickrClient(login.api_key, login.api_secret, allowed=ALLOWED,
                        token=login.token, token_secret=login.token_secret,
                        on_call=on_call, user_agent="FlickrSync", **kw)


# --------------------------------------------------------------------------- login


def begin_login(client: FlickrClient, callback: str = "oob") -> Tuple[str, str, str]:
    """Login steps 1-2: returns (request token, request secret, URL for the user to approve)."""
    token, secret = client.request_token(callback)
    return token, secret, client.authorize_url(token, PERMISSION)


def finish_login(client: FlickrClient, request_token: str, request_secret: str, verifier: str) -> Dict[str, str]:
    """Login step 3. Refuses a grant of anything but ``write`` (rule 2)."""
    got = client.access_token(request_token, request_secret, verifier)
    if got.get("perms") not in (None, "", PERMISSION):
        raise fc.FlickrClientError(f"Flickr granted {got.get('perms')!r} permission, not {PERMISSION!r}")
    return got


def test_login(client: FlickrClient) -> Tuple[str, str]:
    """Check the saved login works. Returns (user NSID, user name)."""
    user = client.call(TEST_LOGIN).get("user") or {}
    return str(user.get("id", "")), str((user.get("username") or {}).get("_content", ""))


# --------------------------------------------------------------------------- reading the library


def _int(v: object, default: int = 0) -> int:
    try:
        return int(v)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return default


def parse_item(raw: Mapping[str, object]) -> Optional[dict]:
    """One library item from a ``people.getPhotos`` page, with plain types. Items without an ID are dropped."""
    fid = _int(raw.get("id"))
    if fid <= 0:
        return None
    return {
        "id": fid,
        "title": str(raw.get("title") or ""),
        "taken": str(raw.get("datetaken") or ""),
        "taken_gran": _int(raw.get("datetakengranularity")),
        "server": str(raw.get("server") or ""),
        "osecret": str(raw.get("originalsecret") or ""),
        "secret": str(raw.get("secret") or ""),
        "uploaded": _int(raw.get("dateupload")),
        "width": _int(raw.get("o_width")),
        "height": _int(raw.get("o_height")),
        "format": str(raw.get("originalformat") or ""),
        "media": str(raw.get("media") or "photo"),
        "machine_tags": str(raw.get("machine_tags") or ""),
        "url_o": str(raw.get("url_o") or ""),
    }


def get_photos_page(client: FlickrClient, page: int = 1, *, min_upload: Optional[int] = None,
                    max_upload: Optional[int] = None,
                    totals: Optional[List[int]] = None) -> Tuple[List[dict], int]:
    """One page (500 items) of the account's library, optionally within an upload-date window.
    Returns (items, number of pages). One API call."""
    params: Dict[str, object] = {"user_id": "me", "per_page": PAGE_SIZE, "page": page, "extras": EXTRAS,
                                 "min_upload_date": min_upload, "max_upload_date": max_upload}
    photos = client.call(GET_PHOTOS, params).get("photos") or {}
    items = [i for i in (parse_item(r) for r in photos.get("photo") or [] if isinstance(r, dict)) if i]
    if totals is not None:
        totals.append(_int(photos.get("total")))  # how many items the whole window holds
    return items, _int(photos.get("pages"), 1)


# --------------------------------------------------------------------------- uploading


def _quoted(tag: str) -> str:
    tag = tag.replace('"', "")
    return f'"{tag}"' if " " in tag else tag


def machine_tag(predicate: str, value: str) -> str:
    """``flickrsync:<predicate>=<value>``, quoted when it has spaces."""
    return _quoted(f"flickrsync:{predicate}={value}")


def upload_params(*, privacy: str, tags: Iterable[str], sha1_hex: str, computer_id: str,
                  title: Optional[str] = None) -> Dict[str, object]:
    """Upload fields for a new item: the user's privacy and tags plus FlickrSync's two
    machine tags (``flickrsync:sha1`` and ``flickrsync:by``, this computer's ID and never its name: decision
    #225). Applied only to new items."""
    if privacy not in _PRIVACY:
        raise ValueError(f"unknown privacy {privacy!r}")
    public, friends, family = _PRIVACY[privacy]
    own = [_quoted(t) for t in tags]
    own += [machine_tag("sha1", sha1_hex), machine_tag("by", computer_id)]
    params: Dict[str, object] = {"tags": " ".join(own), "is_public": public, "is_friend": friends,
                                 "is_family": family}
    if title:
        params["title"] = title
    return params


def upload(client: FlickrClient, fileobj: IO[bytes], size: int, filename: str, params: Mapping[str, object], *,
           content_type: str = "application/octet-stream",
           on_progress: Optional[Callable[[int], None]] = None) -> int:
    """Upload one new item from an open stream and return its Flickr ID.
    Not retried: the upload may have arrived."""
    return client.upload(fileobj, size, filename, params, content_type=content_type, on_progress=on_progress)
