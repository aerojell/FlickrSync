"""The "Names to remove" list: how names are compared, and how the list is locked before it is stored (decision #217).

The list is one shared setting, ``remove_names``, so it reaches the other computers like any other. Its stored value
is never readable text: ``settings.json``, the shared folder, the backups and the new-computer package all hold only
the locked value. The lock is made from the Flickr **API secret**, which FlickrSync never puts in Google Drive.

The standard library has no cipher, so this is built from HMAC-SHA256: a keystream in counter mode, then a second
HMAC over the result, so a changed or wrongly keyed value is refused. The list is padded to one fixed size, so the
stored value doesn't show how many names it holds.
"""
from __future__ import annotations

import base64
import binascii
import functools
import hashlib
import hmac
import json
import re
import secrets
import struct
import unicodedata
from typing import List, Tuple

PREFIX = "n1:"
MAX_NAMES = 100
MAX_NAME = 64
PADDED = 8192  # bytes of the list before locking: its length, the names, then zeros
_NONCE = 16
_TAG = 32
MAX_SEALED = len(PREFIX) + 4 * ((_NONCE + PADDED + _TAG + 2) // 3)
_ROUNDS = 200_000


class Unreadable(Exception):
    """The stored list can't be opened with this computer's API secret."""


def normalize(name: str) -> str:
    """How names and tags are compared: no case, spaces or punctuation. An accented letter is the same whether it is
    stored as one character or as a letter followed by the accent."""
    folded = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", name).casefold())
    return re.sub(r"[\W_]+", "", folded)


def clean_list(value: object) -> List[str]:
    """The names as they will be kept. Raises ``ValueError`` with a message for the user."""
    if not isinstance(value, list) or not all(isinstance(n, str) for n in value):
        raise ValueError("Names to remove must be a list of names.")
    out: List[str] = []
    seen = set()
    for name in value:
        name = name.strip()
        if not name:
            continue
        if len(name) > MAX_NAME or any(ord(c) < 32 for c in name):
            raise ValueError(f"A name can be at most {MAX_NAME} characters.")
        key = normalize(name)
        if not key:
            raise ValueError("A name needs at least one letter or number.")
        if key not in seen:
            seen.add(key)
            out.append(name)
    if len(out) > MAX_NAMES or len(_plain(out)) > PADDED - 4:
        raise ValueError(f"The list is full ({MAX_NAMES} names at most).")
    return out


def _plain(names: List[str]) -> bytes:
    return json.dumps(names, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "surrogatepass")


@functools.lru_cache(maxsize=4)
def _keys(secret: str) -> Tuple[bytes, bytes]:
    both = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), b"flickrsync-names-v1", _ROUNDS, 64)
    return both[:32], both[32:]


def _xor(key: bytes, nonce: bytes, data: bytes) -> bytes:
    stream = b"".join(hmac.digest(key, nonce + struct.pack(">I", i), "sha256")
                      for i in range((len(data) + 31) // 32))
    return bytes(a ^ b for a, b in zip(data, stream))


def seal(names: List[str], secret: str) -> str:
    plain = _plain(names)
    padded = (struct.pack(">I", len(plain)) + plain).ljust(PADDED, b"\x00")
    enc, mac = _keys(secret)
    nonce = secrets.token_bytes(_NONCE)
    body = nonce + _xor(enc, nonce, padded)
    return PREFIX + base64.b64encode(body + hmac.digest(mac, PREFIX.encode() + body, "sha256")).decode("ascii")


def open_sealed(blob: str, secret: str) -> List[str]:
    """The names in ``blob`` (none for an empty value). Raises :class:`Unreadable`."""
    if not blob:
        return []
    try:
        if not blob.startswith(PREFIX):
            raise ValueError("unknown format")
        raw = base64.b64decode(blob[len(PREFIX):], validate=True)
        if len(raw) != _NONCE + PADDED + _TAG:
            raise ValueError("wrong length")
        enc, mac = _keys(secret)
        body, tag = raw[:-_TAG], raw[-_TAG:]
        if not hmac.compare_digest(tag, hmac.digest(mac, PREFIX.encode() + body, "sha256")):
            raise ValueError("wrong key or changed")
        padded = _xor(enc, body[:_NONCE], body[_NONCE:])
        size = struct.unpack(">I", padded[:4])[0]
        return clean_list(json.loads(padded[4:4 + size].decode("utf-8", "surrogatepass")))
    except (ValueError, binascii.Error, struct.error) as exc:
        raise Unreadable(str(exc)) from None
