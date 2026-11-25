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

import datetime
import threading
import time
from pathlib import Path
from typing import Any, Callable, List, Optional

from cedarwoodcommon import apps, memory
from flickrcommon import exchange
from flickrsync import budget, config, flickr, log, setupcheck, stats, transfer
from flickrsync import catalog as catalog_mod
from flickrsync import drivebackup, drivespace, engine as engine_mod
from flickrsync import matcher as matcher_mod
from flickrsync import otherapps, parallel, shared as shared_mod, snapshots, uploader as uploader_mod
from flickrsync.__main__ import Context, Services, StartupError
from flickrsync.memwatch import MemoryWatch

_LOG = log.get("services")

WORK_DIR = "work"  #: temporary files of ours in the data folder (cleaned at start-up)
MEMORY_FILE = "memory-restarts.json"
BUDGET_WAIT_S = 60  #: how long an upload waits when this computer's hourly API allowance is used up
NO_DRIVE = "Choose your Google Drive folder in Setup before uploading."
NO_SHARED = "The shared Google Drive folder isn't there yet (finish Setup, or wait for Google Drive to sync)."
NEWER_FORMAT = "Another computer runs a newer FlickrSync. Update this copy (git pull and restart) before uploading."
NO_LOGIN = "Connect FlickrSync to your Flickr account in Setup before uploading."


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
                 memory_reader: Callable[[], Optional[int]] = memory.used_bytes):
        self.ctx = ctx
        self.data = Path(ctx.data)
        self.db = ctx.database
        self.settings = ctx.settings
        self.me = ctx.identity.computer_id
        self.clock = clock
        self._client_factory = client_factory
        self._utc_offset = utc_offset
        self._local_root = Path(local_apps_root) if local_apps_root is not None else apps.local_exchange_root()
        self.version = _version()
        self.work = self.data / WORK_DIR
        self.dashboard_url: Optional[str] = None  # step 9 publishes it
        self._closed = False
        self._started = False
        self.guard = FormatGuard()

        # --- what needs neither the login nor the shared folder
        self.catalog = catalog_mod.Catalog(self.db)
        self.counter = budget.CallCounter()
        self._counter_lock = threading.Lock()
        self.peers: List[budget.Peer] = []  # the other computers' last heartbeats (the shared job keeps it fresh)
        self.peers_fresh = False  # until a heartbeat read has happened, assume everyone is busy
        self.backups = ctx.backups
        self.recovery = ctx.recovery
        self.activity = stats.ActivityClock(self.db)
        self.estimator = stats.Estimator(self.db, utc_offset)
        self.limiter = parallel.SpeedLimiter(self._cap_kbs)
        self.parallelism = parallel.Parallelism(lambda: self.settings.get("parallel"), self._cap_kbs, self.api_room)
        self.presence = otherapps.LocalPresence(self._local_root, self.version)
        self.matcher = matcher_mod.Matcher(
            self.db, self.catalog, uncertain=lambda: self.settings.get("uncertain"),
            head_size=self._head_size, peer_check=self._peer_check, decision_check=self._decision_check)
        self.memory = MemoryWatch(self.data / MEMORY_FILE, reader=memory_reader)
        self.engine = engine_mod.Engine(clock=clock, on_event=engine_mod.event_sink(self.db), memory=self.memory,
                                        on_restart=lambda: _LOG.info("memory use stayed high: ready to restart"))
        self.restart_ready: threading.Event = self.engine.restart_ready

        # --- what depends on the login and on the shared folder
        self.client: Any = None
        self.login: Optional[config.Login] = None
        self.drive_folder: Optional[Path] = None
        self.shared: Optional[Path] = None
        self.uploader: Optional[uploader_mod.Uploader] = None
        self.claims = self.ledger = self.decisions = self.peer_ledger = self.heartbeats = None
        self.settings_sync = self.snapshots = self.packages = self.importer = None
        self.remote_apps = self.local_apps = self.drive_space = self.drive_backups = None
        self.rewire()

    # ------------------------------------------------------------------------------------------------- wiring

    def rewire(self) -> None:
        """(Re)build everything that depends on the login or on ``drive_location``. Call it after Setup changes
        either. Engine jobs find these through ``self``, never through a captured copy."""
        self._wire_login()
        self._wire_shared()
        self._refresh_pauses()

    def _wire_login(self) -> None:
        login = config.load_login(self.data)
        self.login = login
        if login is not None and login.token and login.token_secret:
            self.client = self._client_factory(login, on_call=self._on_call)
        else:
            self.client = None
        if self.uploader is not None:
            self.uploader.client = self.client

    def _wire_shared(self) -> None:
        loc = self.settings.get("drive_location")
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
        self.heartbeats = shared_mod.Heartbeats(sh, me, self.ctx.identity.machine, self.version)
        self.settings_sync = shared_mod.SettingsSync(sh, me)
        self.snapshots = snapshots.SharedSnapshots(sh, me, self.work, self.catalog)
        self.packages = transfer.Packages(drive, sh, me, self.work)
        self.importer = transfer.Importer(self.db, self.catalog, me, self.work)
        self.uploader = uploader_mod.Uploader(
            self.db, self.matcher, self.client, self.claims, self.ledger, me, self.computer_name,
            self.settings.get, pause_reason=self.engine.pause_reason, budget_wait=self.budget_wait,
            parallel=self.parallelism, limiter=self.limiter, cap_kbs=self._cap_kbs,
            is_removable=self._is_removable)

    def _refresh_pauses(self) -> None:
        """Pause uploads while something basic is missing. 8d-3 adds the recovery and Drive-space reasons."""
        eng = self.engine
        eng.set_pause("login", None if self.client is not None else NO_LOGIN)
        eng.set_pause("drive", None if self.drive_folder is not None else NO_DRIVE)
        eng.set_pause("shared", None if self.shared is not None or self.drive_folder is None else NO_SHARED)
        eng.set_pause("format", self.guard.reason())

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

    def _head_size(self, url: str) -> Optional[int]:
        return self.client.head_size(url) if self.client is not None else None

    def _peer_check(self, local: Any) -> Any:
        ledger = self.peer_ledger
        return ledger.check(local) if ledger is not None else None

    def _decision_check(self, sha1: bytes) -> Any:
        decisions = self.decisions
        return decisions.lookup(sha1) if decisions is not None else None

    def _app_allowed(self, vol: str) -> bool:
        return True  # 8d-3: the exchange with other apps waits while hashing runs on the drive (spec 11.8)

    def _is_removable(self, root: str) -> bool:
        from cedarwoodcommon import volumes
        info = volumes.volume_for_path(root)
        return bool(info is not None and getattr(info, "removable", False))

    # ------------------------------------------------------------------------------------ the Services contract

    def start(self) -> None:
        """Clean up our own leftovers, finish the first recovery pass, then start the engine."""
        if self._started:
            raise RuntimeError("already started")
        self._started = True
        now = int(self.clock())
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
        self.engine.start()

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
        if self._started:
            self.engine.stop()

    def flush(self) -> None:
        if self.uploader is not None:
            self.uploader.flush_ledger()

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
