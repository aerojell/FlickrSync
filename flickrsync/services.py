"""The real services: every module of steps 1 to 7 built and wired together (PLAN.md -> *Build order* step 8d).

``build(context)`` returns a :class:`RealServices`, which is what ``__main__`` runs (``start``, ``stop``, ``flush``,
``shutdown_backup``, ``close``, ``import_package``, ``new_computer_package``).

This is **8d-1**: the object graph and the plain methods. The engine's jobs come in 8d-2 and the pause rules and
hooks in 8d-3, so for now the engine runs with no jobs and no upload workers.

* Nothing here calls Flickr. The client is built from ``login.json`` with FlickrSync's allowlist
  (``flickr.new_client``) and only the later parts use it. Tests inject their own ``client_factory``.
* Anything that needs the shared Google Drive folder exists only while ``drive_location`` is set and the
  ``shared`` folder is there; until then uploads are paused with a reason (``set_pause("shared", ...)``).
  :meth:`RealServices.rewire` builds them again after Setup changes the location or the login.
* Nothing is kept in memory but small objects: the catalog and the file index stay in SQLite.
"""
from __future__ import annotations

import contextlib
import dataclasses
import datetime
import os
import platform
import threading
import time
from pathlib import Path
from typing import Any, Callable, FrozenSet, List, Optional, Sequence

from cedarwoodcommon import apps, files, memory, power, volumes
from flickrcommon import exchange, match
from flickrsync import budget, config, flickr, log, people, scanner, setupcheck, stats, transfer
from flickrsync import backup as backup_mod
from flickrsync import catalog as catalog_mod
from flickrsync import drivebackup, drives, drivespace, engine as engine_mod, jobs as jobs_mod
from flickrsync import matcher as matcher_mod
from flickrsync import api, localapi, otherapps, parallel, pickfolder, server as server_mod, shared as shared_mod, snapshots, suggestions, views
from flickrsync import uploader as uploader_mod
from flickrsync.db import MODE, REASON, STATE_VERSION, STATUS
from flickrsync.__main__ import VERSION_FILE, Context, Services, StartupError
from flickrsync.memwatch import MemoryWatch

_LOG = log.get("services")


WORK_DIR = "work"  #: temporary files of ours in the data folder (cleaned at start-up)
MEMORY_FILE = "memory-restarts.json"
GB = 1 << 30
SPEC_SOURCE = Path(__file__).resolve().parent.parent / "spec" / "v1" / otherapps.SPEC_NAME  #: the spec shipped with the code
VOLUME_TTL_S = 600  #: how long a volume lookup (mount point) is remembered
BUDGET_WAIT_S = 60  #: how long an upload waits when this computer's hourly API allowance is used up
NO_DRIVE = "Choose your Google Drive folder in Setup before uploading."
NO_SHARED = "The shared Google Drive folder isn't there yet (finish Setup, or wait for Google Drive to sync)."
NEWER_FORMAT = "Another computer runs a newer FlickrSync. Update this copy (git pull and restart) before uploading."
NO_SPACE = "Google Drive is full: FlickrSync can't share its work with your other computers until there is room."
SERVE_DASHBOARD = True  #: tests turn it off (tests/support.py) so they never bind the real ports
#: Uploads wait for every required Setup step (decision #142). Only tests of other things turn this off.
REQUIRE_SETUP = True
SETUP_CHECK_S = 10  #: how long the answer is kept (a Setup button drops it at once)
STALE_CHECK_S = 60  #: how often the library list is looked at for a shared folder that stopped syncing
STALE = ("{name} has uploaded to Flickr, but its files aren\u2019t reaching this computer. Check that Google "
         "Drive is syncing on both. If {name} is gone for good, forget it in Settings.")
USER_PAUSE = "You paused uploads."
#: While this file is in the data folder the user has uploads paused (decision #273). Not part of any backup.
PAUSE_FILE = "pause.json"
MOVED = ("This FlickrSync data folder was made on a different computer. Say which this is at the top of the "
         "page.")
OTHER_ACCOUNT = ("{name} uses a different Flickr account ({nsid}). Connect both computers to the same one, "
                 "or forget it in Settings.")
NO_LOGIN = "Connect FlickrSync to your Flickr account in Setup before uploading."


class _Idle:
    kind = "idle"


_IDLE = _Idle()


class FormatGuard:
    """Remembers that shared files came from a newer **major** format than this copy understands (spec *Versions*).
    While it is set, uploads are paused and the dashboard says to update. Newer minor versions never set it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sources: List[str] = []

    def note(self, source: str) -> None:
        """Record a newer-format file (what it was, in a few words). At most 5 are kept."""
        with self._lock:
            if source not in self._sources and len(self._sources) < 5:
                self._sources.append(source)

    @property
    def newer(self) -> bool:
        with self._lock:
            return bool(self._sources)

    def sources(self) -> List[str]:
        with self._lock:
            return list(self._sources)

    def reason(self) -> Optional[str]:
        return NEWER_FORMAT if self.newer else None


def _utc_offset() -> int:
    off = datetime.datetime.now().astimezone().utcoffset()
    return int(off.total_seconds()) if off is not None else 0


class RealServices(Services):
    def __init__(self, ctx: Context, *, clock: Callable[[], float] = time.time,
                 client_factory: Callable[..., Any] = flickr.new_client,
                 utc_offset: Callable[[], int] = _utc_offset,
                 local_apps_root: Optional[Path] = None,
                 memory_reader: Callable[[], Optional[int]] = memory.used_bytes,
                 on_power: Callable[[], bool] = power.on_power,
                 serve: Optional[bool] = None, dashboard_ports: Sequence[int] = server_mod.PORTS):
        self.ctx = ctx
        self._serve = SERVE_DASHBOARD if serve is None else serve
        self._ports = tuple(dashboard_ports)
        self.dashboard: Optional[server_mod.Dashboard] = None
        self.data = Path(ctx.data)
        self.db = ctx.database
        self.settings = ctx.settings
        self.me = ctx.identity.computer_id
        self.moved = ctx.identity.moved  #: a data folder from another machine, not yet answered (decision #213)
        self.clock = clock
        self._client_factory = client_factory
        self._utc_offset = utc_offset
        self._local_root = Path(local_apps_root) if local_apps_root is not None else apps.local_exchange_root()
        self.local_apps_root = self._local_root  #: where Settings says other apps on this computer are looked for
        self.version = _version()
        self.work = self.data / WORK_DIR
        self.dashboard_url: Optional[str] = None  # set by start() once the dashboard has a port
        self._closed = False
        self._started = False
        self.guard = FormatGuard()
        self.local_api = localapi.LocalApi(self, clock=clock)  # the API for other apps; served by the dashboard
        self._volumes: dict = {}  # root folder -> (time, VolumeInfo or None)
        self._pause_state: dict = {}  # pause key -> reason last given to the engine
        self._pause_lock = threading.Lock()  # four threads call _refresh_pauses
        self.jobs: Optional[jobs_mod.Jobs] = None  # built at the end of __init__

        # --- what needs neither the login nor the shared folder
        self.catalog = catalog_mod.Catalog(self.db)
        self.counter = budget.CallCounter()
        self._counter_lock = threading.Lock()
        self.peers: List[budget.Peer] = []  # the other computers' last heartbeats (the shared job keeps it fresh)
        self.user_paused = False
        self._user_pause_lock = threading.Lock()
        self.lists: Any = None  # the dashboard's cached lists (views.lists_cache)
        self.picker = pickfolder.Picker()  # the Browse button's folder window (decision #104)
        self.peer_info: List[Any] = []  # the other computers' (and our own) last heartbeats, for the Computers card
        self.peers_fresh = False  # until a heartbeat read has happened, assume everyone is busy
        self.backups = ctx.backups
        self.recovery = ctx.recovery
        self.activity = stats.ActivityClock(self.db)
        self.estimator = stats.Estimator(self.db, utc_offset)
        self.limiter = parallel.SpeedLimiter(self._cap_kbs)
        self.parallelism = parallel.Parallelism(lambda: self.settings.get("parallel"), self._cap_kbs, self.api_room,
                                                heic_slots=self.heic_slots)
        self.presence = otherapps.LocalPresence(self._local_root, self.version)
        self.matcher = matcher_mod.Matcher(
            self.db, self.catalog, uncertain=lambda: self.settings.get("uncertain"),
            fetch=self._fetch_picture, peer_check=self._peer_check, decision_check=self._decision_check)
        self.memory = MemoryWatch(self.data / MEMORY_FILE, reader=memory_reader)
        self.setup_echo = shared_mod.SetupEcho(self.me)
        self.setup_lock = threading.Lock()  # held only while a Drive test result is replaced
        self.peers_read_t = 0  # when peer_info was last read from the shared folder
        self._names_cache: Optional[tuple] = None  # ((locked list, API secret), the names)
        self.estimate: Optional[stats.Estimate] = None  # the last time-to-finish estimate (the estimate job sets it)
        self.findings: Optional[shared_mod.Findings] = None  # what the last heartbeat read found
        self.engine = engine_mod.Engine(clock=clock, on_event=engine_mod.event_sink(self.db), memory=self.memory,
                                        upload_step=self.upload_step, on_power=on_power,
                                        on_restart=lambda: _LOG.info("memory use stayed high: ready to restart"))
        self.restart_ready: threading.Event = self.engine.restart_ready
        if os.path.lexists(self.data / PAUSE_FILE):  # there at all means paused, readable or not
            self.user_paused = True
            self.engine.set_pause("user", USER_PAUSE)
        #: The Restart and Quit buttons (decision #125): the same orderly close as a memory restart, never a kill.
        #: ``quit_ready`` ends FlickrSync for good (``__main__`` does not start a new copy); ``ending`` names which was asked.
        self.quit_ready: threading.Event = threading.Event()
        self.ending: Optional[str] = None
        #: The Setup tab (decision #127): what it remembers (``setup.json``) and "Install for me".
        self.setup = setupcheck.SetupState.load(self.data)
        self.heic_installer = setupcheck.HeicInstaller(self.data)
        self.setup_login: Optional[dict] = None  # a login half done (Setup step 5); never saved
        self.setup_list_in_way = False  # the last login was refused only because of the library list

        # --- what depends on the login and on the shared folder
        self.stale_name: Optional[str] = None  #: the computer whose files have stopped arriving
        self._unheard: Optional[tuple] = None  # (when, shared.unheard_uploads)
        self.client: Any = None
        self.login: Optional[config.Login] = None
        self.drive_folder: Optional[Path] = None
        self.shared: Optional[Path] = None
        self.uploader: Optional[uploader_mod.Uploader] = None  # None while there is no shared folder
        self._uploader: Optional[uploader_mod.Uploader] = None  # the one object, kept for as long as we run (#155)
        self.claims = self.ledger = self.decisions = self.peer_ledger = self.heartbeats = None
        self.settings_sync = self.snapshots = self.packages = self.importer = None
        self.remote_apps = self.local_apps = self.drive_space = self.drive_backups = None
        self.rewire()
        self.suggestions = suggestions.Suggestions(self)
        self.jobs = jobs_mod.Jobs(self)
        self.jobs.install()

    # ------------------------------------------------------------------------------------------------- wiring

    def rewire(self) -> None:
        """(Re)build everything that depends on the login or on ``drive_location``. Call it after Setup changes
        either. Engine jobs find these through ``self``, never through a captured copy."""
        self._setup_gate = None
        self._wire_login()
        self._wire_shared()
        self._publish_spec()
        if self.jobs is not None:
            self.jobs.shared_changed()
        self._refresh_pauses()

    def _publish_spec(self) -> None:
        """Put the data-exchange spec in the shared folder for the other apps to read (written only when it differs).
        It is the spec of this version, not data from the local exchange. A failure never stops FlickrSync."""
        if self.shared is None:
            return
        try:
            otherapps.publish_spec(self.shared, SPEC_SOURCE)
        except OSError as exc:
            _LOG.warning("could not write the spec to the shared folder: %s", exc)

    def _wire_login(self) -> None:
        login = config.load_login(self.data)
        self.login = login
        if login is not None and login.token and login.token_secret:
            self.client = self._client_factory(login, on_call=self._on_call)
        else:
            self.client = None
        seen = (login.api_key, login.token) if self.client is not None else None
        if seen != getattr(self, "_login_seen", None):
            self._login_seen = seen
            self.catalog.abandon()  # after the new client is in place: a read for the old one stops
        if self._uploader is not None:
            self._uploader.client = self.client

    def _wire_shared(self) -> None:
        # until the user says which computer this is, nothing under this ID may be written to Google Drive
        loc = None if self.moved else self.settings.get("drive_location")
        self.drive_folder = Path(loc) / setupcheck.FOLDER_NAME if loc else None
        shared = shared_mod.shared_folder(self.drive_folder) if self.drive_folder is not None else None
        self.shared = shared if shared is not None and shared.is_dir() else None
        me, sh, drive = self.me, self.shared, self.drive_folder
        self.drive_space = drivespace.DriveSpace(self.data, drive, me, clock=self.clock)
        self.drive_backups = drivebackup.DriveBackups(
            self.backups, drive, self.settings.get, space=self.drive_space, utc_offset=self._utc_offset)
        nsid = self.nsid
        self.local_apps = otherapps.LocalApps(self.db, self._local_root, allowed=self._app_allowed)
        self.remote_apps = (otherapps.RemoteApps(self.db, self.catalog, Path(self.settings.get("drive_location"))
                                                 / apps.DRIVE_FOLDER, nsid)
                            if self.settings.get("drive_location") else None)
        if sh is None:
            self.claims = self.ledger = self.decisions = self.peer_ledger = self.heartbeats = None
            self.settings_sync = self.snapshots = self.packages = self.importer = self.uploader = None
            return
        self.claims = shared_mod.Claims(sh, me, self.db)
        self.ledger = exchange.LedgerWriter(sh, me)
        self.decisions = shared_mod.Decisions(self.db, sh, me)
        self.peer_ledger = shared_mod.PeerLedger(self.db, sh, me)
        self.heartbeats = shared_mod.Heartbeats(sh, me, self.ctx.identity.machine, self.version,
                                                former=self.ctx.identity.was)
        self.settings_sync = shared_mod.SettingsSync(sh, me)
        self.snapshots = snapshots.SharedSnapshots(sh, me, self.work, self.catalog)
        self.packages = transfer.Packages(drive, sh, me, self.work)
        self.importer = transfer.Importer(self.db, self.catalog, me, self.work)
        if self._uploader is None:
            self._uploader = uploader_mod.Uploader(
                self.db, self.matcher, self.client, self.claims, self.ledger, me, self.computer_name,
                self.settings.get, pause_reason=self.engine.pause_reason, budget_wait=self.budget_wait,
                parallel=self.parallelism, limiter=self.limiter, cap_kbs=self._cap_kbs,
                is_removable=self.is_removable, fingerprint=self.fingerprint_for,
                people_names=self.people_names)
        else:
            self._uploader.rewire(self.client, self.claims, self.ledger, self.computer_name)
        self.uploader = self._uploader
        try:
            self.uploader.move_claims(int(self.clock()))  # at once: an upload under way needs its claim there too
        except OSError as exc:  # tried again before anything is claimed or settled
            _LOG.info("claims could not be written to the shared folder yet: %s", exc)

    def people_names(self) -> FrozenSet[str]:
        """The names to remove from uploads, as they are compared. Raises ``people.Unreadable``."""
        blob = self.settings.get("remove_names")
        if not blob:
            return frozenset()
        login = self.login
        if login is None:
            raise people.Unreadable("no API secret")
        got = self._names_cache
        if got is None or got[0] != (blob, login.api_secret):
            names = frozenset(people.normalize(n) for n in people.open_sealed(blob, login.api_secret))
            got = self._names_cache = ((blob, login.api_secret), names)
        return got[1]

    def _names_reason(self) -> Optional[str]:
        if not self.settings.get("strip_people"):
            return None
        try:
            self.people_names()
        except people.Unreadable:
            return uploader_mod.NAMES_UNREADABLE
        return None

    def _refresh_pauses(self) -> None:
        """Set or clear every basic pause reason. The engine is told only when one changes (a change wakes the
        workers), so this is cheap to call every few seconds."""
        with self._pause_lock:  # work out and give the reasons as one step, so an older answer can't overwrite a newer
            self._set_pauses()

    def _set_pauses(self) -> None:
        now = int(self.clock())
        space = self.drive_space.blocks_uploads(now) if self.drive_folder is not None else False
        want = {
            "moved": MOVED if self.moved else None,  # first: it is the one to tell
            "account": self._account_reason(now),
            "setup": self._setup_reason() if REQUIRE_SETUP else None,
            "login": None if self.client is not None else NO_LOGIN,
            "names": self._names_reason(),
            "drive": None if self.drive_folder is not None else NO_DRIVE,
            "shared": None if self.shared is not None or self.drive_folder is None else NO_SHARED,
            "format": self.guard.reason(),
            "recovery": self.recovery.pause_reason() if self.recovery is not None else None,
            "space": NO_SPACE if space else None,
            "stale": self._stale_reason(now),
        }
        for key, reason in want.items():
            if self._pause_state.get(key, "unset") != reason:
                self._pause_state[key] = reason
                self.engine.set_pause(key, reason)

    def forget_former_machine(self) -> None:
        """After "It's the same computer", our first heartbeat is written: the old fingerprint isn't accepted again,
        not even after a restart (decision #216)."""
        ident = dataclasses.replace(self.ctx.identity, was=None)
        try:
            config.save_identity(self.data, ident)
        except OSError as exc:
            _LOG.warning("could not update the computer's identity: %s", exc)
            return  # tried again at the next heartbeat
        self.ctx.identity = ident

    def answer_moved(self, choice: str, now: int) -> bool:
        """The answer to "is this a new computer?": ``"new"`` gets a fresh ID and waits for **Start upload now**;
        ``"same"`` keeps the ID and notes this machine. FlickrSync then restarts. False if there is nothing to answer."""
        if not self.moved or choice not in ("new", "same") or self.restart_ready.is_set():
            return False
        old = self.ctx.identity
        if choice == "same":
            config.save_identity(self.data, config.Identity(old.computer_id, config.machine_fingerprint(),
                                                            old.created_t, was=old.machine))
        else:
            self.setup.become_new_computer()  # first: if a later step fails, nothing starts without a new press
            self.setup.save(Path(self.data))
            self.settings.set("name", config.default_computer_name(), now)  # the old name stays with the old computer
            self.settings.save()
            with self.db.transaction() as con:  # the old ID's claims and unfinished uploads are not this computer's
                con.execute("DELETE FROM own_claims")
                con.execute("UPDATE files SET status = ? WHERE status = ?", (STATUS.QUEUED, STATUS.CLAIMED))
                con.execute("UPDATE files SET status = ?, status_t = ?, reason = ? WHERE status = ?",
                            (STATUS.PROBLEM, now, REASON.INTERRUPTED, STATUS.UPLOADING))
            new = config.become_new_computer(self.data, now, taken=(old.computer_id,))
            self.backups.computer = new.computer_id  # the backup made on closing is the new ID's
            backup_mod.remove_local(self.data, old.computer_id)  # nothing would ever list or prune them
        self.ending = "restart"
        self.restart_ready.set()
        return True

    def _account_reason(self, now: int) -> Optional[str]:
        """Uploads wait while any computer in use is on another Flickr account (decision #154)."""
        peers = self.peer_info
        if not self.peers_fresh and self.heartbeats is not None:  # just started: look before anything is uploaded
            try:
                peers = self.heartbeats.read(now)[0]
            except OSError:
                pass
        odd = shared_mod.different_accounts(peers, self.me, self.nsid, now, shared_mod.forgotten_computers(self.db))
        return OTHER_ACCOUNT.format(name=odd[0].hb.name, nsid=odd[0].hb.account_nsid) if odd else None

    @staticmethod
    def stale_reason(name: str) -> str:
        return STALE.format(name=name)

    def _stale_reason(self, now: int) -> Optional[str]:
        """Uploads wait while another computer's files have stopped arriving (decision #161). The library list is
        looked at once a minute; heartbeats and forgotten computers every time."""
        self.stale_name = None
        if self.shared is None or not self.catalog.ready:
            return None
        kept = self._unheard
        if kept is None or not 0 <= now - kept[0] < STALE_CHECK_S:
            kept = self._unheard = (now, shared_mod.unheard_uploads(self.db, now))
        if not kept[1]:
            return None
        peers = self.peer_info
        if not self.peers_fresh and self.heartbeats is not None:
            try:
                peers = self.heartbeats.read(now)[0]
            except OSError:
                return None
        self.stale_name = shared_mod.stale_computer(peers, self.me, self.computer_name,
                                                    shared_mod.forgotten_computers(self.db), kept[1])
        return self.stale_reason(self.stale_name) if self.stale_name else None

    def _setup_reason(self) -> Optional[str]:
        """Why Setup holds uploads back, or ``None`` when every required step passes. If it can't be worked out,
        uploads wait."""
        kept = getattr(self, "_setup_gate", None)
        if kept is not None and 0 <= time.monotonic() - kept[0] < SETUP_CHECK_S:
            return kept[1]
        from flickrsync import setuptab  # setuptab sits above the services
        try:
            left = [s for s in setuptab.steps(self) if s.required and s.state != setupcheck.DONE]
            missing = [f"{s.number} ({s.title})" for s in left if s.number != setupcheck.START_STEP]
            if missing:
                reason = "Setup isn't finished: step " + ", ".join(missing) + ". Open the Setup tab."
            else:
                reason = setuptab.READY_TO_START if left else None
        except Exception:  # never upload because a check broke
            _LOG.exception("the Setup steps couldn't be checked")
            reason = "Setup couldn't be checked. Open the Setup tab."
        self._setup_gate = (time.monotonic(), reason)
        return reason

    def note_newer_format(self, source: str) -> None:
        """Called wherever a shared file turns out to come from a newer major format (``SnapshotError.newer``,
        ``PackageError.newer``): pauses uploads and says to update."""
        self.guard.note(source)
        self._refresh_pauses()

    # ---------------------------------------------------------------------------------------- small helpers

    @property
    def nsid(self) -> Optional[str]:
        return self.login.user_nsid if self.login is not None else None

    @property
    def computer_name(self) -> str:
        return self.settings.get("name") or config.default_computer_name()

    def _cap_kbs(self) -> int:
        return int(self.settings.get("speed_cap_kbs") or 0)

    def _on_call(self, method: str) -> None:
        with self._counter_lock:
            self.counter.add(int(self.clock()))

    def calls_hour(self, now: Optional[int] = None) -> int:
        with self._counter_lock:
            return self.counter.last_hour(int(self.clock()) if now is None else now)

    def allowance(self, now: int, busy: bool = True) -> int:
        """This computer's API calls an hour, shared out among the computers online (decision on the budget)."""
        if self.shared is None:
            return budget.unreachable_allowance(self.me, self.peers, now)
        return budget.my_allowance(self.me, self.calls_hour(now), self.peers, busy, now, peers_fresh=self.peers_fresh)

    def budget_wait(self, now: int) -> int:
        """Seconds an upload should wait because this computer's allowance is used up (0 if there is room)."""
        return 0 if budget.calls_left(self.allowance(now), self.calls_hour(now)) > 0 else BUDGET_WAIT_S

    def api_room(self, level: int) -> bool:
        """Is there room in the hourly allowance for one more upload at a time? Each parallel upload uses
        about one call a minute at most, so ask for ``level`` minutes' worth of calls to be left."""
        now = int(self.clock())
        return budget.calls_left(self.allowance(now), self.calls_hour(now)) > 60 * level

    def _fetch_picture(self, url: str) -> Tuple[Optional[int], Optional[bytes]]:
        return self.client.get_image(url) if self.client is not None else (None, None)  # not connected

    def _peer_check(self, local: Any, now: int, after: Any = None) -> Any:
        ledger = self.peer_ledger
        return ledger.check(local, now, after) if ledger is not None else None

    def _decision_check(self, sha1: bytes) -> Any:
        decisions = self.decisions
        return decisions.dated(sha1) if decisions is not None else None

    def _app_allowed(self, folder: str) -> bool:
        """May the other apps' exchange touch this folder now? A removable drive only while one of our folders on it
        is known to be there, so a drive that has gone to sleep or been unplugged is never woken for it."""
        if not self.is_removable(folder):
            return True
        norm = os.path.normcase(os.path.abspath(folder))
        for fid, root in self.db.con.execute("SELECT id, path FROM folders WHERE mode != ?", (MODE.REQUESTED,)):
            base = os.path.normcase(os.path.abspath(root))
            offline = self.jobs.offline if self.jobs is not None else ()
            if (norm == base or norm.startswith(base + os.sep)) and fid not in offline:
                return True
        return False

    def drive_is_up(self, mount: str) -> bool:
        """May a file on this drive be read for another app that asked about it? A removable drive only while one of
        our folders on it is known to be there now, so a drive that has gone to sleep or been unplugged is never woken
        (a fixed drive always). :meth:`_app_allowed` asks the same about a folder inside one of ours; this asks about
        the drive."""
        if not self.is_removable(mount):
            return True
        base = os.path.normcase(os.path.abspath(mount))
        offline = self.jobs.offline if self.jobs is not None else ()
        for fid, root in self.db.con.execute("SELECT id, path FROM folders WHERE mode != ?", (MODE.REQUESTED,)):
            try:
                on_it = os.path.commonpath([os.path.normcase(os.path.abspath(root)), base]) == base
            except ValueError:  # another drive letter
                continue
            if on_it and fid not in offline:
                return True
        return False

    def heic_slots(self) -> int:
        """How many HEIC conversions may run at once: two only with at least 1 GB of free memory (decision #78)."""
        free = memory.free_bytes()
        return 2 if free is not None and free >= GB else 1

    def volume_for(self, root: str) -> Optional[volumes.VolumeInfo]:
        """The volume a folder is on, remembered for ten minutes (the lookup asks the system)."""
        now = self.clock()
        hit = self._volumes.get(root)
        if hit is not None and now - hit[0] < VOLUME_TTL_S:
            return hit[1]
        if len(self._volumes) > 64:
            self._volumes.clear()
        info = volumes.volume_for_path(root)
        self._volumes[root] = (now, info)
        return info

    def fingerprint_for(self, row: Any) -> Optional[bytes]:
        """Another app's SHA-1 for this file, if its fingerprint list has one for the same size and modified time."""
        local = self.local_apps
        if local is None or not row.vol:
            return None
        info = self.volume_for(row.root)
        if info is None:
            return None
        try:
            rel = volumes.path_on_volume(row.path, info.mount)
        except ValueError:
            return None
        return local.fingerprint(row.vol, rel, row.size, row.mtime)

    def sending(self) -> bool:
        """Is a file on its way to Flickr (or about to be), even if the shared folder has gone meanwhile?"""
        return self._uploader is not None and self._uploader.active_count() > 0

    def upload_step(self, now: int) -> Any:
        """What each upload worker runs: start the next ready file and finish it."""
        up = self.uploader
        if up is None:
            return _IDLE
        return up.upload_next(now)

    def is_removable(self, root: str) -> bool:
        info = self.volume_for(root)  # remembered for ten minutes: asking the system can wake a sleeping drive
        return bool(info is not None and getattr(info, "removable", False))

    # ------------------------------------------------------------------------------- what the dashboard asks for

    def set_user_pause(self, on: bool) -> None:
        """"Pause uploads" / "Resume". The pause is kept over every kind of restart; only Resume ends it (decision
        #273). ``OSError`` if it can't be saved (still paused now) or removed (still paused)."""
        path = self.data / PAUSE_FILE
        with self._user_pause_lock:  # two tabs can't leave the file and the running state disagreeing
            if not on:
                path.unlink(missing_ok=True)  # first: a pause that can't be removed stays
                uploader = self.uploader  # once: a rewire may take it away meanwhile
                if uploader is not None:
                    uploader.ask_again()  # Flickr may have room again: try now, not in an hour (decision #305)
            self.user_paused = bool(on)
            self.engine.set_pause("user", USER_PAUSE if on else None)
            if on:
                files.atomic_write_json(path, {"v": 1, "t": int(self.clock())})
        if not on and self.jobs is not None:
            self.jobs.recheck_drives()  # a drive that came back while paused is noticed at once

    def scan_now(self) -> None:
        for name in ("scan", "scan-full"):
            self.engine.make_due(name)

    def retry_problems(self, file_id: Optional[int] = None) -> int:
        """Put files that had a Problem back in the queue to be checked again. Never touches Flickr itself.
        An interrupted upload (Flickr's answer was lost) is left alone: only the user's "It's on Flickr" or
        "Upload again" settles it (``Uploader.resolve_interrupted``), because a blind retry could upload it twice."""
        now = int(self.clock())
        sql = "UPDATE files SET status = ?, status_t = ?, reason = NULL WHERE status = ? AND (reason IS NULL OR reason != ?)"
        args: list = [STATUS.PENDING, now, STATUS.PROBLEM, REASON.INTERRUPTED]
        if file_id is not None:
            sql += " AND id = ?"
            args.append(int(file_id))
        n = self.db.con.execute(sql, args).rowcount
        if n:
            self.engine.wake("uploader")
        return n

    def resolve_interrupted(self, file_id: int, on_flickr: bool) -> bool:
        """The user's answer for an upload that was interrupted: "It's on Flickr" or "Upload again"."""
        done = self.uploader.resolve_interrupted(int(file_id), bool(on_flickr), int(self.clock()))
        if done and not on_flickr:
            self.engine.wake("uploader")
        return done

    def add_folder(self, path: str, mode: int, tags: Optional[List[str]] = None) -> int:
        """Add a watched or upload-once folder (``scanner.FolderError`` says why not). Its first scan starts at once.
        An upload-once folder may carry tags for its new uploads (decision #112)."""
        fid = scanner.add_folder(self.db, path, mode, int(self.clock()), tags)
        info = volumes.volume_for_path(path)
        if info is not None and info.id:
            try:
                suggestions.remember(self.db, fid, volumes.path_on_volume(path, info.mount))
            except ValueError:
                pass  # the root of a drive: nothing to remember
        self.engine.make_due("scan")
        if tags:
            self.engine.make_due("drives")
        return fid

    def set_folder_tags(self, folder_id: int, tags: List[str]) -> bool:
        """The user changed an upload-once folder's tags (``scanner.FolderError`` says why not). Other computers hear of
        it through the drives job."""
        changed = scanner.set_folder_tags(self.db, int(folder_id), tags, int(self.clock()))
        if changed:
            self.engine.make_due("drives")
        return changed

    def dismiss_folder_tags_news(self, folder_id: int) -> None:
        scanner.dismiss_tags_news(self.db, int(folder_id))

    def dismiss_folder_moved(self, folder_id: int) -> None:
        """The user pressed Got it on *Moved from J: to K:*."""
        self.db.con.execute("DELETE FROM state WHERE key = ?", (f"moved:{int(folder_id)}",))

    def remove_folder(self, folder_id: int) -> None:
        with drives.WRITE_LOCK:  # the drives job must not write the folder back meanwhile
            row = self.db.con.execute("SELECT path, vol FROM folders WHERE id = ?", (int(folder_id),)).fetchone()
            rel = suggestions.recall(self.db, int(folder_id))
            scanner.remove_folder(self.db, int(folder_id), int(self.clock()))
            if self.jobs is not None:
                self.jobs.forget_folder(int(folder_id))
            suggestions.forget(self.db, int(folder_id))
            if row is not None and row[1] and self.shared is not None:
                try:
                    suggestions.forget_shared(self.db, self.shared, self.me, row[1], rel, row[0], int(self.clock()))
                except (OSError, ValueError) as exc:
                    _LOG.info("the removed folder is still in the shared list of drives: %s", exc)
        self.engine.make_due("known-drives")
        self.engine.make_due("estimate")

    def rescan_folder(self, folder_id: int, full: bool = False) -> bool:
        """"Rescan for new files" (or **Full rescan**, with ``full``) on an upload-once folder."""
        row = self.db.con.execute("SELECT mode FROM folders WHERE id = ?", (int(folder_id),)).fetchone()
        if row is None or row[0] != MODE.ONCE or self.jobs is None:
            return False
        self.jobs.request_rescan(int(folder_id), full)
        return True

    def full_rescan_folder(self, folder_id: int) -> bool:
        return self.rescan_folder(folder_id, True)

    # ------------------------------------------------------------------------------------ the Services contract

    def _log_header(self) -> None:
        """One line at each start with what a reader of the log needs (decision #227). Never a token, a secret,
        a name list or a folder path."""
        try:
            version = (config.CODE_DIR / VERSION_FILE).read_text(encoding="utf-8").strip()
        except OSError:
            version = "unknown"
        _LOG.info("start version=%s python=%s system=%s computer=%s match_rule=%s state_format=%s uncertain=%s",
                  version, platform.python_version(), platform.system(), self.me, matcher_mod.REVIEW_RULE,
                  STATE_VERSION, self.settings.get("uncertain"))

    def start(self) -> None:
        """Clean up our own leftovers, finish the first recovery pass, then start the engine."""
        if self._started:
            raise RuntimeError("already started")
        self._started = True
        now = int(self.clock())
        self.started_t = now  # the Backups tab's "last start-up check"
        self._log_header()
        try:
            self.backups.clean_temp()
        except OSError as exc:
            _LOG.warning("could not clean the backups folder: %s", exc)
        self._clean_work()
        if self.recovery is not None:
            try:
                self.recovery.catch_up(self.db, shared=self.shared, me=self.me, now=now,
                                       snapshots=self.snapshots, account_nsid=self.nsid)
            except Exception as exc:  # recovery must never stop the app from starting
                _LOG.error("start-up recovery could not finish: %s", exc)
        self.presence.announce(now)
        self._publish_spec()
        self.engine.start()
        self._start_dashboard()

    def _start_dashboard(self) -> None:
        if not self._serve:
            return
        try:
            self.dashboard = server_mod.Dashboard(lambda: views.all_sections(self), ports=self._ports,
                                                  cleanup=self.db.close_thread)
            api.register(self.dashboard, self)
            self.dashboard.api = self.local_api
            self.dashboard_url = self.dashboard.start()
        except Exception as exc:  # no dashboard is bad, but uploads must still work
            _LOG.error("the dashboard could not start: %s", exc)
            if self.dashboard is not None:
                self.dashboard.stop()
            self.dashboard = None
            self.dashboard_url = None
        if self.dashboard_url is None:
            _LOG.warning("FlickrSync is running without a dashboard")

    def _clean_work(self) -> None:
        """Our own temporary files only: everything in ``work/`` is rebuilt when needed."""
        import shutil
        if self.work.is_dir():
            for p in self.work.iterdir():
                try:
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
                except OSError as exc:
                    _LOG.warning("could not remove %s: %s", p.name, exc)

    def stop(self) -> None:
        self.local_api.close()  # waiting calls end now, not after their 30 seconds
        if self.dashboard is not None:
            self.dashboard.stop()
        if self._started:
            self.engine.stop()

    def flush(self, force: bool = True) -> None:
        """Write the waiting history, also while the shared folder is unwired (it may be back)."""
        if self._uploader is not None:
            self._uploader.flush_ledger(force=force)

    def shutdown_backup(self) -> None:
        res = self.backups.backup(int(self.clock()), "shutdown")  # skipped when nothing changed, or on battery
        _LOG.info("shutdown backup: %s %s", res.status, res.why)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.activity.close(self.clock())
        if self.local_apps is not None:
            self.local_apps.close()

    # ---------------------------------------------------------------------------------------- command line

    def import_package(self, source: Optional[str]) -> str:
        """``--import``: bring in a new-computer package (one found in Google Drive, or the given file)."""
        if self.importer is None or self.packages is None:
            return NO_DRIVE if self.drive_folder is None else NO_SHARED
        nsid = self.nsid
        if not nsid:
            return NO_LOGIN
        now = int(self.clock())
        try:
            if source:  # a file the user named: checked like any package, but never deleted
                with self.packages.open(Path(source)) as (manifest, root):
                    if manifest.account_nsid != nsid:
                        raise transfer.PackageError("this package belongs to a different Flickr account")
                    if manifest.creator == self.me:
                        raise transfer.PackageError("this package was made by this computer")
                    report = self.importer.run(root, nsid, now, settings=self.settings, expect=manifest)
            else:
                found = self.packages.found()
                if not found:
                    return "No new-computer package was found in Google Drive."
                _creator, path, _t = found[0]
                report = self.packages.import_package(self.importer, path, nsid, now, settings=self.settings)
        except transfer.PackageError as exc:
            if exc.newer:
                self.note_newer_format("new-computer package")
            return f"The package could not be imported: {exc}"
        return _import_text(report)

    def new_computer_package(self) -> str:
        """``--new-computer-package``: write the one-time package for another computer."""
        if self.packages is None:
            return NO_DRIVE if self.drive_folder is None else NO_SHARED
        nsid = self.nsid
        if not nsid:
            return NO_LOGIN
        now = int(self.clock())
        if not self.catalog.ready:
            return "FlickrSync hasn't read your Flickr library yet, so there is nothing to put in a package."
        why = self.drive_space.blocks_package(now)
        if why:
            return f"The package was not made: {why}"
        try:
            manifest = self.packages.create(self.catalog, nsid, now)
        except (transfer.PackageError, OSError) as exc:
            return f"The package could not be made: {exc}"
        return (f"New-computer package made ({sum(manifest.snapshot.values())} library rows). It is deleted after the "
                "other computer imports it, or after 7 days.")


def _import_text(report: transfer.ImportReport) -> str:
    parts = []
    if report.snapshot is not None:
        parts.append("library list")
    if report.ledger_lines:
        parts.append(f"{report.ledger_lines} history lines")
    if report.decision_lines:
        parts.append(f"{report.decision_lines} review decisions")
    if report.settings_adopted:
        parts.append(f"{len(report.settings_adopted)} settings")
    text = "Imported: " + (", ".join(parts) if parts else "nothing new") + "."
    if report.problems:
        text += " Problems: " + "; ".join(report.problems)
    return text


def _version() -> str:
    try:
        return (config.CODE_DIR / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def build(context: Context) -> RealServices:
    return RealServices(context)


__all__ = ["RealServices", "FormatGuard", "build", "StartupError"]
