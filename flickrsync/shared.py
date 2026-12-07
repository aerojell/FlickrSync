"""Regular sharing between computers (PLAN.md -> *Multiple computers (n)*).

Everything here follows the shared-folder rules: **each computer writes only
its own files**, appends lines or replaces a whole file in one step, and
readers ignore partial last lines, unknown fields and ``[Conflict]`` copies.

This part covers the heartbeat (and what it tells the budget), clone and key
checks, claims and their resolution, and shared settings. Ledger and decision
lines come from ``flickrcommon.exchange``; other apps' files, drive lists,
snapshots and the new-computer package are separate parts of step 4.
"""

import datetime
import json
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from cedarwoodcommon import files
from cedarwoodcommon.files import StreamPos, StreamRead
from flickrcommon import exchange
from flickrcommon.exchange import COMPUTERS_DIR, SHARED, valid_computer_id
from flickrsync import budget
from flickrsync.config import Settings
from flickrsync.db import DECISION, PEER, REASON, STATUS, Database

CLAIMS_DIR = "claims"
SETTINGS_DIR = "settings"
HEARTBEAT_MIN_S = 60  #: a changed heartbeat is written at most this often
HEARTBEAT_MAX_S = 240  #: an unchanged one is still rewritten this often
CLAIM_KEEP_DAYS = 2  #: an owner deletes its own claim files older than this
CLAIM_TTL_S = 6 * 3600  #: a claim only blocks another computer's claim made within this long after it
PEER_STARTED_KEEP_S = 2 * 86400  #: "upload started" rows of other computers are dropped after this
PEER_DONE_KEEP_S = 30 * 86400  #: ... "upload finished" rows after this (the library list has them by then)
PEER_POSITIONS_KEY = "peer_ledger_positions"
PEER_CLAIM_POSITIONS_KEY = "peer_claim_positions"
PEER_CLAIM_KEEP_S = 24 * 3600  #: other computers' claim rows are dropped after this, or later if one of our own claims is older (see Claims.prune)
DECISION_POSITIONS_KEY = "decision_positions"
FORGOTTEN_KEY = "forgotten_computers"  #: {computer: [time, who decided, 1 forgotten / 0 undone]}
MAX_FORGOTTEN = 200
DECISION_READER_KEY = "decision_reader"
DECISION_READER = "2"  #: raise it when a new ``e`` value must be looked for in lines already passed (v1.8)
INACTIVE_S = 30 * 86400  #: a computer not seen for this long no longer says which account is in use
_CLAIM_KEY_RE = re.compile(r"^[0-9a-z-]{1,64}$")
_CLAIM_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")
_SHA1_HEX_RE = re.compile(r"^[0-9a-f]{40}$")
CATALOG_REREAD = "catalog-reread"  #: the claim key for the weekly full re-read (one computer does it)


def shared_folder(drive_folder: Path) -> Path:
    """``<chosen location>/FlickrSync/shared`` from the ``FlickrSync`` folder."""
    return Path(drive_folder) / SHARED


def _day(t: int) -> str:
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d")


# --------------------------------------------------------------------------- heartbeats


@dataclass(frozen=True)
class PeerInfo:
    """One computer's heartbeat: the contract part plus FlickrSync's own fields."""

    hb: exchange.Heartbeat
    machine: Optional[str] = None  #: fingerprint of the machine it runs on (clone protection)
    key_fp: Optional[str] = None  #: short hash of its API key (never the key)
    calls_hour: int = 0
    busy: bool = False
    allowance: int = 0
    finish_t: Optional[int] = None  #: its estimated finish time
    setup_token: Optional[str] = None  #: a test token it published while in Setup (see :class:`SetupEcho`)
    setup_token_t: Optional[int] = None  #: when it published it
    seen_tokens: Tuple[str, ...] = ()  #: other computers' live test tokens it has seen

    @property
    def id(self) -> str:
        return self.hb.id

    def budget_peer(self) -> budget.Peer:
        return budget.Peer(self.hb.id, self.hb.last_seen_t, self.calls_hour, self.busy)


_TOKEN_RE = re.compile(r"^[0-9a-f]{16}$")
MAX_SEEN_TOKENS = 5


def _token(v: object) -> Optional[str]:
    return v if isinstance(v, str) and _TOKEN_RE.match(v) else None


def _uint(v: object) -> Optional[int]:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def parse_peer(rec: Mapping) -> Optional[PeerInfo]:
    hb = exchange.parse_heartbeat(rec)
    if hb is None:
        return None
    machine, key_fp = rec.get("machine"), rec.get("key_fp")
    return PeerInfo(hb,
                    machine if isinstance(machine, str) else None,
                    key_fp if isinstance(key_fp, str) else None,
                    _uint(rec.get("calls_hour")) or 0,
                    rec.get("busy") is True,
                    _uint(rec.get("allowance")) or 0,
                    _uint(rec.get("finish_t")),
                    _token(rec.get("setup_token")),
                    _uint(rec.get("setup_token_t")),
                    tuple(t for t in (_token(x) for x in (rec.get("seen_tokens") or [])[:MAX_SEEN_TOKENS]
                                      if isinstance(rec.get("seen_tokens"), list)) if t))


@dataclass
class Findings:
    """Things the dashboard must tell the user about, from the heartbeats."""

    clone: bool = False  #: another machine is writing this computer's own heartbeat
    key_mismatch: List[str] = field(default_factory=list)  #: computers whose API key differs from ours
    duplicate_names: List[str] = field(default_factory=list)  #: computer IDs sharing a display name
    unreadable: List[Tuple[str, str]] = field(default_factory=list)  #: (file, status) of heartbeats we couldn't use
    crowded: bool = False  #: more than 10 computers online


_ECHO_KEYS = frozenset({"setup_token", "setup_token_t", "seen_tokens"})
ECHO_TTL_S = 3600  #: a test token is published, and echoed, for this long at most


class SetupEcho:
    """The Setup "seen by another computer" check (PLAN.md -> *Setup tab*, Google Drive test, item 6).

    While this computer is in Setup it publishes a random token in its heartbeat. Every other running FlickrSync
    lists the live tokens it has seen in its own heartbeat, and when ours comes back the check passes. Nothing is
    kept: a token is only written for an hour, and the ``seen_tokens`` list is rebuilt from the heartbeats every
    time, so a token that has expired or been withdrawn disappears from every file within a minute or two.
    """

    WAITING, SEEN, EXPIRED, IDLE = "waiting", "seen", "expired", "idle"

    def __init__(self, me: str):
        self.me = me
        self.token: Optional[str] = None
        self.started = 0
        self.confirmed_t: Optional[int] = None
        self._seen: List[str] = []

    def start(self, now: int) -> str:
        self.token, self.started, self.confirmed_t = secrets.token_hex(8), int(now), None
        return self.token

    def stop(self) -> None:
        """Leave Setup: our token is withdrawn from the next heartbeat."""
        self.token, self.confirmed_t = None, None

    def observe(self, peers: Sequence[PeerInfo], now: int) -> str:
        """Look at the heartbeats just read. Returns waiting / seen / expired, or idle if no check is running."""
        others = [p for p in peers if p.id != self.me]
        self._seen = [p.setup_token for p in others
                      if p.setup_token and p.setup_token_t is not None and 0 <= now - p.setup_token_t < ECHO_TTL_S
                      ][:MAX_SEEN_TOKENS]
        if self.token is None:
            return self.IDLE
        if self.confirmed_t is None and any(self.token in p.seen_tokens for p in others):
            self.confirmed_t = int(now)
        if self.confirmed_t is not None:
            return self.SEEN
        return self.EXPIRED if now - self.started >= ECHO_TTL_S else self.WAITING

    def heartbeat_fields(self, now: int) -> Dict[str, object]:
        """What to add to this computer's heartbeat (``Heartbeats.write(extra=...)``); empty when nothing is going on."""
        out: Dict[str, object] = {}
        if self.token is not None and now - self.started < ECHO_TTL_S:
            out["setup_token"], out["setup_token_t"] = self.token, self.started
        if self._seen:
            out["seen_tokens"] = list(self._seen)
        return out


class Heartbeats:
    """Writes this computer's heartbeat and reads everyone's."""

    def __init__(self, shared: Path, me: str, machine: str, version: str):
        if not valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.shared, self.me, self.machine, self.version = Path(shared), me, machine, version
        self._last: Optional[dict] = None  #: what was last written, without the time
        self._last_t = 0

    # ---- writing

    def write(self, now: int, name: str, status: str, key_fp: Optional[str], calls_hour: int, busy: bool,
              allowance: int, account_nsid: Optional[str] = None, finish_t: Optional[int] = None,
              force: bool = False, extra: Optional[Mapping[str, object]] = None) -> bool:
        """Write the heartbeat if it changed (at most once a minute) or is 4 minutes old.

        ``extra`` is :meth:`SetupEcho.heartbeat_fields` (only those three keys are accepted).
        Returns True if a file was written. Raises ``OSError`` if the shared folder
        can't be written: the caller then treats it as unreachable.
        """
        hb = exchange.Heartbeat(self.me, name, now, status, self.version, account_nsid)
        rec = hb.contract_fields()
        rec["machine"] = self.machine
        if key_fp is not None:
            rec["key_fp"] = key_fp
        rec["calls_hour"] = -(-max(0, calls_hour) // 10) * 10  # rounded up to 10: it changes all the time while uploading
        rec["busy"] = bool(busy)
        rec["allowance"] = max(0, int(allowance)) // 10 * 10
        if finish_t is not None:
            rec["finish_t"] = finish_t // 600 * 600  # to 10 minutes, so the estimate doesn't rewrite the file each minute
        for key, value in (extra or {}).items():
            if key not in _ECHO_KEYS:
                raise ValueError(f"not an echo field: {key!r}")
            rec[key] = value
        body = {k: v for k, v in rec.items() if k != "last_seen_t"}
        age = now - self._last_t
        if not force and self._last is not None:
            if body == self._last and age < HEARTBEAT_MAX_S:
                return False
            if body != self._last and age < HEARTBEAT_MIN_S:
                return False
        files.atomic_write_json(exchange.heartbeat_file(self.shared, self.me), rec)
        self._last, self._last_t = body, now
        return True

    # ---- reading

    def read(self, now: int, my_key_fp: Optional[str] = None, my_name: Optional[str] = None,
             forgotten=frozenset()) -> Tuple[List[PeerInfo], Findings]:
        """Every computer's heartbeat (this one's included, if its file exists), and what they tell us.

        A forgotten computer's name and key are not compared. It is still returned, and still counts for
        ``crowded`` and the API budget."""
        peers: List[PeerInfo] = []
        found = Findings()
        for p in files.list_files(self.shared / COMPUTERS_DIR, (".json",)):
            obj, status = files.read_json(p)
            if obj is None:
                found.unreadable.append((p.name, status))
                continue
            peer = parse_peer(obj)
            if peer is None:
                found.unreadable.append((p.name, files.JSON_INVALID))
            elif peer.id != p.stem:
                found.unreadable.append((p.name, "mismatch"))
            else:
                peers.append(peer)
        mine = next((p for p in peers if p.id == self.me), None)
        # Another machine with our ID writes our file with its own machine fingerprint.
        found.clone = mine is not None and mine.machine is not None and mine.machine != self.machine
        compared = [p for p in peers if p.id == self.me or p.id not in forgotten]
        online = [p for p in compared if p.id != self.me and p.hb.online(now)]
        if my_key_fp is not None:
            found.key_mismatch = sorted(p.id for p in online if p.key_fp is not None and p.key_fp != my_key_fp)
        names: Dict[str, List[str]] = {}
        for p in compared:
            names.setdefault(p.hb.name.casefold(), []).append(p.id)
        if my_name is not None and not any(p.id == self.me for p in peers):
            names.setdefault(my_name.casefold(), []).append(self.me)
        found.duplicate_names = sorted(i for ids in names.values() if len(ids) > 1 for i in ids)
        found.crowded = budget.crowded([p.budget_peer() for p in peers], self.me, now)
        return peers, found


# --------------------------------------------------------------------------- claims


class Claims:
    """"I intend to upload X" lines, one file per UTC day in ``claims/<computer>/``.

    ``key`` is the file's SHA-1 as 40 hex characters, or a token such as
    ``catalog-reread``. Resolution never keeps other computers' claims in memory.
    Without a ``database`` it streams their files each time and looks only at the keys being asked
    about. With one (what the app uses), new claim lines are folded into ``peer_claims`` once (one
    position per file, unchanged files not opened) and a resolution is a few indexed lookups; rows
    are dropped after 24 hours, or later while one of our own claims is older than 18 hours (a claim
    counts peer lines up to 6 hours before it, and ours are normally renewed at 5 hours; a paused
    or sleeping computer can hold older ones). Both give the same answers (decision #77).
    """

    def __init__(self, shared: Path, me: str, database: Optional[Database] = None):
        if not valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.root = Path(shared) / CLAIMS_DIR
        self.me = me
        self.db = database

    def folder(self, computer: str) -> Path:
        return self.root / computer

    def claim(self, keys: Iterable[str], now: int) -> None:
        """Write a claim line for each key (made in batches, ahead of the upload queue)."""
        recs = []
        for key in keys:
            if not _CLAIM_KEY_RE.match(key):
                raise ValueError(f"bad claim key: {key!r}")
            recs.append({"v": 1, "t": now, "computer": self.me, "key": key})
        if recs:
            files.append_jsonl(self.folder(self.me) / f"{_day(now)}.jsonl", recs)

    def resolve(self, mine: Mapping[str, int], ignore: Sequence[str] = (),
                ttl: int = CLAIM_TTL_S) -> Dict[str, Optional[str]]:
        """After the claim wait: who won each key in ``mine`` (key -> the time we claimed it)?

        The earliest claim wins; equal times go to the smaller computer ID, so every
        computer reaches the same answer. Returns ``key -> winner`` for keys another
        computer won, and ``key -> None`` for keys we won. ``ignore`` lists computer IDs
        to leave out (none normally). A claim made more than ``ttl`` (6 hours) before ours is
        ignored, so a computer that claimed files and then went away can't hold them for ever.
        """
        result: Dict[str, Optional[str]] = {k: None for k in mine}
        if not mine:
            return result
        if self.db is not None:
            return self._resolve_table(mine, ignore, ttl, result)
        best: Dict[str, Tuple[int, str]] = {k: (t, self.me) for k, t in mine.items()}
        try:
            computers = sorted(e.name for e in os.scandir(self.root) if e.is_dir())
        except (FileNotFoundError, NotADirectoryError):
            return result
        for c in computers:
            if c == self.me or c in ignore or not valid_computer_id(c) or files.is_ignored_name(c):
                continue
            for path in files.list_files(self.root / c, (".jsonl",)):
                if not _CLAIM_FILE_RE.match(path.name):
                    continue  # an owner keeps only about 3 days of files, so all of them are read
                for rec, _end in files.iter_jsonl(path):
                    key, t = rec.get("key"), _uint(rec.get("t"))
                    if key not in best or t is None or rec.get("computer") != c:
                        continue  # not a key we asked about; or a line written under the wrong computer
                    if t >= mine[key] - ttl and (t, c) < best[key]:
                        best[key] = (t, c)
        for key, (t, c) in best.items():
            result[key] = None if c == self.me else c
        return result

    # ---- the incremental table (peer_claims)

    @staticmethod
    def _key_bytes(key: str) -> bytes:
        return bytes.fromhex(key) if _SHA1_HEX_RE.match(key) else key.encode("ascii")

    def fold_in(self, floor: int = 0) -> bool:
        """Read other computers' new claim lines into ``peer_claims``. Every line is stored (``floor`` is
        for tests): a position moves past a line for good, and a claim of ours that is still waiting can
        need a peer line of any age the files still hold (owners keep about 3 days). :meth:`prune` is what
        drops rows. Returns False if the claims folder can't be listed."""
        assert self.db is not None
        try:
            computers = sorted(e.name for e in os.scandir(self.root) if e.is_dir())
        except (FileNotFoundError, NotADirectoryError):
            return False
        with self.db.transaction() as con:
            try:
                raw = json.loads(self.db.get_state(PEER_CLAIM_POSITIONS_KEY) or "{}")
            except ValueError:
                raw = {}
            positions = {}
            for k, v in (raw.items() if isinstance(raw, dict) else ()):
                pos = StreamPos.from_json(v)
                if pos is not None:
                    positions[k] = pos
            before = {k: v.as_json() for k, v in positions.items()}
            seen = set()
            for c in computers:
                if c == self.me or not valid_computer_id(c) or files.is_ignored_name(c):
                    continue
                for path in files.list_files(self.root / c, (".jsonl",)):
                    if not _CLAIM_FILE_RE.match(path.name):
                        continue
                    key = f"{c}/{path.name}"
                    seen.add(key)
                    rd = StreamRead(path, positions.get(key))
                    if rd.unchanged:
                        continue
                    stats = files.ReadStats()
                    end = rd.offset
                    for rec, end in rd.lines(stats):
                        k, t = rec.get("key"), _uint(rec.get("t"))
                        if (not isinstance(k, str) or not _CLAIM_KEY_RE.match(k) or t is None or t < floor
                                or rec.get("computer") != c):
                            continue  # a line written under the wrong computer is ignored
                        con.execute("INSERT OR IGNORE INTO peer_claims (key, computer, t) VALUES (?,?,?)",
                                    (self._key_bytes(k), c, t))
                    positions[key] = rd.position(end, complete=not (stats.unreadable or stats.damaged))
            for key in list(positions):
                if key not in seen:
                    del positions[key]
            after = {k: v.as_json() for k, v in positions.items()}
            if after != before:
                self.db.set_state(PEER_CLAIM_POSITIONS_KEY, json.dumps(after, sort_keys=True, separators=(",", ":")))
        return True

    def _resolve_table(self, mine: Mapping[str, int], ignore: Sequence[str], ttl: int,
                       result: Dict[str, Optional[str]]) -> Dict[str, Optional[str]]:
        assert self.db is not None
        if not self.fold_in():
            return result
        skip = sorted(set(ignore))
        extra = f" AND computer NOT IN ({','.join('?' * len(skip))})" if skip else ""
        con = self.db.con
        for key, claimed in mine.items():
            row = con.execute("SELECT t, computer FROM peer_claims WHERE key = ? AND t >= ?" + extra +
                              " ORDER BY t, computer LIMIT 1", (self._key_bytes(key), claimed - ttl, *skip)).fetchone()
            if row is not None and (row[0], row[1]) < (claimed, self.me):
                result[key] = row[1]
        return result

    def prune(self, now: int, oldest_own: Optional[int] = None, ttl: int = CLAIM_TTL_S) -> int:
        """Drop other computers' claim rows older than 24 hours. ``oldest_own`` is the time of this computer's
        oldest claim still waiting (see ``Uploader.oldest_claim_t``): rows that could still decide it are kept.
        Returns how many were dropped."""
        if self.db is None:
            return 0
        cutoff = now - PEER_CLAIM_KEEP_S
        if oldest_own is not None:
            cutoff = min(cutoff, oldest_own - ttl)
        with self.db.transaction() as con:
            return con.execute("DELETE FROM peer_claims WHERE t < ?", (cutoff,)).rowcount

    def clean(self, now: int) -> int:
        """Delete this computer's own claim files older than 2 days. Returns how many."""
        cutoff = _day(now - CLAIM_KEEP_DAYS * 86400)
        removed = 0
        try:
            names = os.listdir(self.folder(self.me))
        except (FileNotFoundError, NotADirectoryError):
            return 0
        for name in names:
            m = _CLAIM_FILE_RE.match(name)
            if m and m.group(1) < cutoff:
                try:
                    os.unlink(self.folder(self.me) / name)
                    removed += 1
                except OSError:
                    pass
        return removed


# --------------------------------------------------------------------------- shared settings


class SettingsSync:
    """This computer's copy of the shared settings, and adopting the others' changes."""

    def __init__(self, shared: Path, me: str):
        if not valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.dir = Path(shared) / SETTINGS_DIR
        self.me = me

    def publish(self, settings: Settings) -> bool:
        """Write ``settings/<me>.json`` with each shared setting changed from its default and when.
        Returns True if the file changed."""
        shared = {k: {"value": v.value, "t": v.t, "by": v.by} for k, v in sorted(settings.shared_changes().items())}
        return files.write_json_if_changed(self.dir / f"{self.me}.json", {"v": 1, "computer": self.me, "shared": shared})

    def adopt(self, settings: Settings) -> List[Tuple[str, str]]:
        """Take every newer shared setting from the other computers' files.

        Returns ``(key, computer that changed it)`` for each one adopted, so Activity
        can say "changed on LAPTOP". The caller saves the settings afterwards.
        """
        adopted: List[Tuple[str, str]] = []
        for p in files.list_files(self.dir, (".json",)):
            if p.stem == self.me or not valid_computer_id(p.stem):
                continue
            obj, _status = files.read_json(p)
            shared = obj.get("shared") if obj else None
            if not isinstance(shared, dict) or obj.get("computer") != p.stem:
                continue
            for key, rec in sorted(shared.items()):
                if isinstance(rec, dict) and settings.adopt(key, rec.get("value"), rec.get("t"), rec.get("by")):
                    adopted.append((key, rec["by"]))
        return adopted


# --------------------------------------------------------------------------- other computers' upload history


def _compared(peers, me: str, now: int, forgotten) -> list:
    """The other computers whose account counts: not forgotten, connected, and seen in the last 30 days."""
    return [p for p in peers if p.id != me and p.id not in forgotten and p.hb.account_nsid
            and now - p.hb.last_seen_t < INACTIVE_S]


def accounts_in_use(peers, me: str, now: int, forgotten=frozenset()) -> list:
    """The Flickr accounts of the other computers that still count."""
    return sorted({p.hb.account_nsid for p in _compared(peers, me, now, forgotten)})


def different_accounts(peers, me: str, my_nsid: Optional[str], now: int, forgotten=frozenset()) -> list:
    """The counted computers that are not on ``my_nsid``, most recently seen first. FlickrSync works with one Flickr
    account (decision #154), so any one of them is a mismatch."""
    if not my_nsid:
        return []
    return sorted((p for p in _compared(peers, me, now, forgotten) if p.hb.account_nsid != my_nsid),
                  key=lambda p: (p.hb.last_seen_t, p.id), reverse=True)


def forgotten_state(database: Database) -> Dict[str, Tuple[int, str, bool]]:
    """What is known about forgetting, ``computer -> (time, who decided, forgotten)``. Read from this computer's own
    database, so it holds while the shared folder is away."""
    raw = database.get_state(FORGOTTEN_KEY)
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    if isinstance(got, list):  # written before v1.8: just the IDs
        got = {c: [0, "", 1] for c in got if isinstance(c, str)}
    if not isinstance(got, dict):
        return {}
    return {c: (v[0], v[1], bool(v[2])) for c, v in got.items()
            if isinstance(v, list) and len(v) == 3 and isinstance(v[0], int) and isinstance(v[1], str)}


def forgotten_computers(database: Database) -> set:
    """Computers hidden from the dashboard, by any computer's choice."""
    return {c for c, v in forgotten_state(database).items() if v[2]}


class PeerLedger:
    """Other computers' ledgers, folded into ``peer_ledger`` in ``state.db``.

    One row per fingerprint, so "has another computer uploaded or matched this
    file?" is one indexed lookup and nothing is held in memory. Only new lines are
    read (one byte position per file, kept in ``state``). This computer's own lines
    are never copied in. See PLAN.md -> *Storage*.
    """

    def __init__(self, database: Database, shared: Path, me: str):
        self.db, self.shared, self.me = database, Path(shared), me

    def _positions(self) -> Dict[str, int]:
        raw = self.db.get_state(PEER_POSITIONS_KEY)
        try:
            pos = json.loads(raw) if raw else {}
        except ValueError:
            return {}
        return {k: v for k, v in pos.items() if isinstance(k, str) and isinstance(v, int)} if isinstance(pos, dict) else {}

    def poll(self, now: int, limit: int = 20_000) -> int:
        """Read new lines from the other computers' ledgers. Returns how many lines were read.
        Call again while it returns ``limit`` to catch up (a new computer reads everything once)."""
        reader = exchange.LedgerReader(self.shared, self._positions())
        paths = exchange.ledger_paths(self.shared, exclude=[self.me])
        n = 0
        with self.db.transaction() as con:
            for _key, line in reader.read(paths, limit):
                n += 1
                self._apply(con, line, now)
            self.db.set_state(PEER_POSITIONS_KEY, json.dumps(reader.positions, sort_keys=True, separators=(",", ":")))
        return n

    @staticmethod
    def _apply(con, line: exchange.LedgerLine, now: int) -> None:
        if line.e == "start":
            if line.t >= now - PEER_STARTED_KEEP_S:
                con.execute("INSERT INTO peer_ledger (sha1, e, flickr_id, computer, t) VALUES (?,?,NULL,?,?) "
                            "ON CONFLICT (sha1) DO NOTHING", (line.sha1, PEER.STARTED, line.computer, line.t))
        elif line.e == "done":
            if line.t >= now - PEER_DONE_KEEP_S:
                con.execute("INSERT INTO peer_ledger (sha1, e, flickr_id, computer, t) VALUES (?,?,?,?,?) "
                            "ON CONFLICT (sha1) DO UPDATE SET e = excluded.e, flickr_id = excluded.flickr_id, "
                            "computer = excluded.computer, t = excluded.t WHERE peer_ledger.e = ?",
                            (line.sha1, PEER.DONE, line.id, line.computer, line.t, PEER.STARTED))
        elif line.e == "match":
            con.execute("INSERT INTO peer_ledger (sha1, e, flickr_id, computer, t) VALUES (?,?,?,?,?) "
                        "ON CONFLICT (sha1) DO UPDATE SET e = excluded.e, flickr_id = excluded.flickr_id, "
                        "computer = excluded.computer, t = excluded.t WHERE peer_ledger.e < ?",
                        (line.sha1, PEER.MATCH, line.id, line.computer, line.t, PEER.MATCH))
        elif line.e == "fail":  # the writer gave up on that upload
            con.execute("DELETE FROM peer_ledger WHERE sha1 = ? AND e = ? AND computer = ?",
                        (line.sha1, PEER.STARTED, line.computer))

    def prune(self, now: int) -> int:
        """Drop old "started" and "finished" rows. Returns how many."""
        with self.db.transaction() as con:
            a = con.execute("DELETE FROM peer_ledger WHERE e < 2 AND e = ? AND t < ?",
                            (PEER.STARTED, now - PEER_STARTED_KEEP_S)).rowcount
            b = con.execute("DELETE FROM peer_ledger WHERE e < 2 AND e = ? AND t < ?",
                            (PEER.DONE, now - PEER_DONE_KEEP_S)).rowcount
        return a + b

    def lookup(self, sha1: bytes) -> Optional[Tuple[int, Optional[int], str]]:
        """``(PEER code, Flickr ID or None, computer)`` for a fingerprint another computer has dealt with."""
        row = self.db.con.execute("SELECT e, flickr_id, computer FROM peer_ledger WHERE sha1 = ?", (sha1,)).fetchone()
        return tuple(row) if row else None

    def check(self, local) -> Optional[Tuple[int, str, Optional[int]]]:
        """The matcher's hook (``matcher.PeerCheck``): skip a file another computer has uploaded, is
        uploading, or has matched. Returns ``(reason, computer ID, Flickr ID or None)``."""
        if not local.sha1:
            return None
        row = self.lookup(local.sha1)
        return (REASON.BY_OTHER, row[2], row[1]) if row else None


# --------------------------------------------------------------------------- the user's Review decisions


_DECISION_CODE = {"same": DECISION.SAME, "upload": DECISION.UPLOAD, "upload_again": DECISION.UPLOAD_AGAIN}
_DECISION_NAME = {code: name for name, code in _DECISION_CODE.items()}


class Decisions:
    """The user's Review choices from every computer, keyed by file content (spec 4.3).

    "Decide once, applied everywhere": a decision made on any computer applies to every
    file with the same fingerprint, now or when it turns up later. The newest decision for
    a fingerprint wins (ties go to the larger computer ID, so every computer agrees).
    """

    def __init__(self, database: Database, shared: Path, me: str):
        self.db, self.shared, self.me = database, Path(shared), me
        self._writer = exchange.DecisionWriter(shared, me)

    def _state(self, key: str, default):
        raw = self.db.get_state(key)
        try:
            return json.loads(raw) if raw else default
        except ValueError:
            return default

    def poll(self, now: int, limit: int = 20_000) -> int:
        """Read the new decision lines, this computer's own included: after a database is restored or rebuilt, that is
        where its later choices come back from. Returns how many lines were read."""
        # An older version skipped lines it didn't know and moved past them, so after an update they are all read
        # once more. Safe: the newest decision still wins.
        current = self.db.get_state(DECISION_READER_KEY) == DECISION_READER
        positions = self._state(DECISION_POSITIONS_KEY, {}) if current else {}
        reader = exchange.DecisionReader(self.shared, {k: v for k, v in positions.items() if isinstance(v, int)})
        n = 0
        with self.db.transaction() as con:
            forgotten = forgotten_state(self.db)  # inside the transaction: a button press must not be written over
            for _key, d in reader.read(exchange.decision_paths(self.shared), limit):
                n += 1
                if d.e in ("forget_computer", "restore_computer"):
                    self._note(forgotten, d.forget or d.restore, d.t, d.computer, d.e == "forget_computer")
                else:
                    self._upsert(con, d.sha1, _DECISION_CODE[d.e], d.id, d.t, d.computer)
            self.db.set_state(DECISION_POSITIONS_KEY, json.dumps(reader.positions, sort_keys=True, separators=(",", ":")))
            self._save_forgotten(forgotten)
            self.db.set_state(DECISION_READER_KEY, DECISION_READER)
        return n

    @staticmethod
    def _upsert(con, sha1: bytes, code: int, flickr_id: Optional[int], t: int, computer: str) -> None:
        con.execute("INSERT INTO decisions (sha1, e, flickr_id, t, computer) VALUES (?,?,?,?,?) "
                    "ON CONFLICT (sha1) DO UPDATE SET e = excluded.e, flickr_id = excluded.flickr_id, "
                    "t = excluded.t, computer = excluded.computer "
                    "WHERE (excluded.t, excluded.computer) > (decisions.t, decisions.computer)",
                    (sha1, code, flickr_id, t, computer))

    def record(self, sha1: bytes, code: int, flickr_id: Optional[int], now: int) -> None:
        """The user decided on this computer: tell the others (this computer's own decisions file)
        and remember it here. ``code`` is a ``db.DECISION`` value."""
        name = _DECISION_NAME[code]
        if name != "upload" and flickr_id is None:
            raise ValueError(f"a {name!r} decision needs the Flickr ID")
        self._writer.append([exchange.Decision(now, name, self.me, sha1, None if name == "upload" else flickr_id)])
        with self.db.transaction() as con:
            self._upsert(con, sha1, code, flickr_id, now, self.me)

    def lookup(self, sha1: bytes) -> Optional[Tuple[int, Optional[int]]]:
        """``(DECISION code, Flickr ID)`` for a fingerprint the user decided on, from any computer."""
        row = self.db.con.execute("SELECT e, flickr_id FROM decisions WHERE sha1 = ?", (sha1,)).fetchone()
        return (row[0], row[1]) if row else None

    def apply_to_files(self, matcher, now: int) -> int:
        """Apply decisions to files already waiting for one (in Review, a possible match, or deleted
        on Flickr) whose fingerprint is known. Returns how many files changed."""
        rows = self.db.con.execute(
            "SELECT f.id, d.e, d.flickr_id FROM decisions d JOIN files f ON f.sha1 = d.sha1 "
            "WHERE f.status = ? OR (f.status = ? AND f.reason IN (?, ?))",
            (STATUS.REVIEW, STATUS.SKIPPED, REASON.POSSIBLE_MATCH, REASON.DELETED)).fetchall()
        changed = 0
        for fid, code, flickr_id in rows:
            if code == DECISION.SAME and flickr_id is not None:
                changed += matcher.decide_same(fid, flickr_id, now)
            elif code in (DECISION.UPLOAD, DECISION.UPLOAD_AGAIN):
                changed += matcher.decide_upload(fid, now)
        return changed

    # ---- forgotten computers (v1.4; undo v1.8)

    def forgotten(self) -> set:
        return forgotten_computers(self.db)

    def forget(self, computer: str, now: int) -> bool:
        """Hide a computer everywhere. Returns False if it was forgotten already."""
        return self._set_forgotten(computer, now, True)

    def restore(self, computer: str, now: int) -> bool:
        """Undo that. Returns False if it wasn't forgotten."""
        return self._set_forgotten(computer, now, False)

    def _set_forgotten(self, computer: str, now: int, on: bool) -> bool:
        if not valid_computer_id(computer) or computer == self.me:
            raise ValueError("can't forget that computer")
        with self.db.transaction():
            state = forgotten_state(self.db)
            before = state.get(computer)
            if (before is not None and before[2]) == on:
                return False
            if before is not None:
                now = max(now, before[0] + 1)  # this press is the newest, even if the other computer's clock is ahead
            name = "forget_computer" if on else "restore_computer"
            self._writer.append([exchange.Decision(now, name, self.me, forget=computer if on else None,
                                                   restore=None if on else computer)])
            self._note(state, computer, now, self.me, on)
            self._save_forgotten(state)
        return True

    @staticmethod
    def _note(state: dict, computer: str, t: int, by: str, on: bool) -> None:
        """The newest line about a computer wins (ties go to the larger writer, so every computer agrees)."""
        before = state.get(computer)
        if before is None or (t, by) >= (before[0], before[1]):
            state[computer] = (t, by, on)

    def _save_forgotten(self, state: dict) -> None:
        """At most ``MAX_FORGOTTEN`` rows: the forgotten ones are kept before the undone, newer before older."""
        keep = sorted(state.items(), key=lambda kv: (kv[1][2], kv[1][0], kv[0]), reverse=True)[:MAX_FORGOTTEN]
        self.db.set_state(FORGOTTEN_KEY, json.dumps({c: [v[0], v[1], int(v[2])] for c, v in sorted(keep)},
                                                    separators=(",", ":")))
