"""The command line and the start-up and shutdown order (PLAN.md -> *Build order* 8c, decision #91).

``run.py`` calls :func:`main`. Everything with an outside effect (the services, the browser, the re-launch,
process priority, signals) comes in through :class:`Hooks`, so the order of things is tested without starting
anything. The real services are built by ``flickrsync/services.py`` (step 8d); until then a plain start says so.

Start-up order: log, single-instance lock, low priority, ``recovery.startup`` (before the database, with
``Backups.before_migrate``), open the databases, build the services, record a ``--from-login`` start, run.
Shutdown order: stop the engine, flush the ledger, the shutdown backup, close the activity clock, close the
backups and the databases, release the lock, and only then re-launch if memory asked for it.
"""
import argparse
import contextlib
import importlib
import os
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator, Optional, Sequence

from cedarwoodcommon import files

from . import autostart as autostart_mod
from . import backup, backuptab, config, db, footprint, log, recovery, setupcheck
from .instance import Instance, PROBE_WAIT_S, RESTART_WAIT_S

PROG = "FlickrSync"
VERSION_FILE = "VERSION"
_LOG = log.get("main")


class StartupError(Exception):
    """Something that stops FlickrSync starting, in plain words."""


# --------------------------------------------------------------------------------------------- services contract


class Services:
    """What step 8d's ``services.build(context)`` returns. The methods run in this order at shutdown:
    :meth:`stop`, :meth:`flush`, :meth:`shutdown_backup`, :meth:`close`. Each is allowed to fail; the next still runs.
    """

    dashboard_url: Optional[str] = None
    restart_ready: threading.Event

    def start(self) -> None:  # start the engine
        raise NotImplementedError

    def stop(self) -> None:  # stop the engine; a running upload finishes first
        raise NotImplementedError

    def flush(self) -> None:  # ``flush_ledger()``
        raise NotImplementedError

    def shutdown_backup(self) -> None:
        raise NotImplementedError

    def close(self) -> None:  # ``ActivityClock.close`` and anything else the services own
        raise NotImplementedError

    def import_package(self, source: Optional[str]) -> str:  # ``--import``; returns what to tell the user
        raise NotImplementedError

    def new_computer_package(self) -> str:  # ``--new-computer-package``
        raise NotImplementedError

    def add_folder(self, path: str, mode: int, tags: Optional[list] = None) -> int:  # ``--add-folder``
        raise NotImplementedError


@dataclass
class Context:
    """What the services are built from: everything opened at start-up."""
    data: Path
    now: int
    identity: config.Identity
    settings: config.Settings
    database: db.Database
    backups: backup.Backups
    recovery: Optional[recovery.Recovery]
    args: argparse.Namespace


Factory = Callable[[Context], Services]


def default_factory(context: Context) -> Services:
    try:
        module = importlib.import_module("flickrsync.services")
    except ImportError as exc:
        raise StartupError("FlickrSync's services aren't built yet (build step 8d), so it can't run yet") from exc
    return module.build(context)


# ------------------------------------------------------------------------------------------------- real effects


def lower_priority() -> None:
    """Below-normal priority on every system, so FlickrSync never slows the computer down."""
    try:
        if os.name == "nt":
            import ctypes

            kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
            kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x00004000)  # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(5)
    except (OSError, AttributeError, ImportError):
        pass


def restart_interpreter(data: Path) -> str:
    """What a restart should run: FlickrSync's own environment once HEIC support is installed in it, else the Python
    running now (decision #159). An environment that can't load the packages isn't used: the app must come back."""
    py = setupcheck.venv_python(data)
    if setupcheck.venv_has_packages(data) and py.is_file():
        try:
            done = subprocess.run([str(py), "-c", "import PIL, pillow_heif"], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
                                  creationflags=0x08000000 if os.name == "nt" else 0)  # NO_WINDOW
            if done.returncode == 0:
                return str(py)
        except (OSError, subprocess.SubprocessError):
            pass
        _LOG.warning("FlickrSync's own Python environment doesn't work; restarting with %s", sys.executable)
    return sys.executable


def relaunch(extra: Sequence[str] = ()) -> None:
    """Start a new copy that waits for the lock (the caller has released it)."""
    cmd = [restart_interpreter(config.data_dir()), str(config.CODE_DIR / "run.py"), "--after-restart", *extra]
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED, NEW_PROCESS_GROUP, NO_WINDOW
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, **kw)


def install_signals(stop: threading.Event) -> None:
    names = ["SIGINT", "SIGTERM"] + (["SIGBREAK"] if os.name == "nt" else [])
    for name in names:
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        with contextlib.suppress(ValueError, OSError):  # not the main thread
            signal.signal(sig, lambda *_: stop.set())


@dataclass
class Hooks:
    factory: Factory = default_factory
    open_browser: Callable[[str], Any] = webbrowser.open
    relaunch: Callable[[Sequence[str]], None] = relaunch
    lower_priority: Callable[[], None] = lower_priority
    install_signals: Callable[[threading.Event], None] = install_signals
    clock: Callable[[], float] = time.time
    out: Callable[[str], None] = print
    env: Optional[dict] = None
    #: how the run loop waits; returns when it is time to shut down. Tests replace it.
    wait: Optional[Callable[[Services, threading.Event], None]] = None
    instance_wait_s: float = RESTART_WAIT_S
    sleep: Callable[[float], None] = time.sleep


# ------------------------------------------------------------------------------------------------------ arguments


def version_text() -> str:
    try:
        text = (config.CODE_DIR / VERSION_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        text = "unknown"
    return f"{PROG} {text}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.py", description="FlickrSync: uploads photos and videos to Flickr.")
    p.add_argument("--version", action="store_true", help="print the version and stop")
    p.add_argument("--from-login", action="store_true", help="started by the start-at-login entry (no browser)")
    p.add_argument("--no-browser", action="store_true", help="don't open the dashboard")
    p.add_argument("--debug", action="store_true", help="write more detail to the log")
    p.add_argument("--after-restart", action="store_true", help=argparse.SUPPRESS)
    ex = p.add_argument_group("needs FlickrSync closed")
    ex.add_argument("--restore", metavar="latest|FILE", help="restore this computer from a local backup")
    ex.add_argument("--import", dest="import_", nargs="?", const="", metavar="FILE",
                    help="import the new-computer package (the one in Google Drive when no file is given)")
    ex.add_argument("--install-heic", action="store_true", help="install pillow and pillow-heif into FlickrSync's own environment")
    ex.add_argument("--add-folder", metavar="PATH", help="add a watched folder (for a computer with no screen for Browse)")
    ex.add_argument("--once", action="store_true", help="with --add-folder: upload the folder once")
    ex.add_argument("--tags", metavar="TAGS", help="with --once: tags for its uploads, separated by commas")
    ex.add_argument("--drive-location", metavar="PATH", help="use the FlickrSync folder in this Google Drive location")
    ex.add_argument("--create", action="store_true",
                    help="with --drive-location, on your first computer: make the FlickrSync folder")
    be = p.add_argument_group("may run beside the app")
    be.add_argument("--footprint", action="store_true", help="show what FlickrSync stores")
    be.add_argument("--backup-now", action="store_true", help="make a local backup now")
    be.add_argument("--new-computer-package", action="store_true", help="make the package for a new computer")
    be.add_argument("--install-autostart", action="store_true", help="start FlickrSync at login")
    be.add_argument("--systemd", action="store_true", help="with --install-autostart on Linux: a systemd user service")
    be.add_argument("--uninstall-autostart", action="store_true", help="remove the start-at-login entry")
    return p


def parse(argv: Sequence[str]) -> argparse.Namespace:
    args = build_parser().parse_args(list(argv))
    if args.systemd and not args.install_autostart:
        build_parser().error("--systemd goes with --install-autostart")
    if args.once and args.add_folder is None:
        build_parser().error("--once goes with --add-folder")
    if args.tags is not None and not args.once:
        build_parser().error("--tags goes with --add-folder and --once")
    if args.create and args.drive_location is None:
        build_parser().error("--create goes with --drive-location")
    chosen = [name for name, _fn in COMMANDS if getattr(args, name) not in (None, False)]
    if len(chosen) > 1:
        build_parser().error("give one command at a time (" + ", ".join("--" + n.strip("_").replace("_", "-")
                                                                      for n in chosen) + ")")
    return args


# --------------------------------------------------------------------------------------------- opening everything


def _drive_folder(data: Path) -> Optional[Path]:
    """The ``FlickrSync`` folder in Google Drive, read from ``settings.json`` before anything is repaired (a
    damaged file just gives None)."""
    obj, _status = files.read_json(data / config.SETTINGS_FILE)
    try:
        loc = obj[config.LOCAL].get("drive_location") if obj else None
    except (KeyError, AttributeError, TypeError):
        loc = None
    return Path(loc) / setupcheck.FOLDER_NAME if isinstance(loc, str) and loc else None


@contextlib.contextmanager
def opened(data: Path, args: argparse.Namespace, hooks: Hooks, *, repair: bool,
           new_location: Optional[str] = None) -> Iterator[Context]:
    """Recovery (only when ``repair``: never beside a running copy), the identity, settings, backups and the
    databases. Closes what it opened, in reverse, when it ends. ``new_location`` is the Google Drive location about
    to replace the saved one: the databases are checked against it, so a bad saved one can be put right."""
    now = int(hooks.clock())
    rec = recovery.startup(data, now, drive_folder=_drive_folder(data)) if repair else None
    ident = config.load_identity(data, now)
    settings = config.Settings(data, ident.computer_id)
    backups = backup.Backups(data, ident.computer_id, settings.get)
    drive = new_location or settings.get("drive_location")
    try:
        database = db.Database(data, drive_location=str(drive) if drive else None, before_migrate=backups.before_migrate)
    except db.NewerDatabase as exc:
        backups.close()
        raise StartupError(f"{exc}\nTo go back to the copy made before the update, close FlickrSync and run: "
                           "run.py --restore latest") from exc
    except BaseException:
        backups.close()
        raise
    try:
        yield Context(data, now, ident, settings, database, backups, rec, args)
    finally:
        with contextlib.suppress(Exception):
            backups.close()
        with contextlib.suppress(Exception):
            database.close()


# ---------------------------------------------------------------------------------------------------- commands


def cmd_restore(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    try:
        hooks.out(recovery.restore_cli(data, args.restore, int(hooks.clock())))
    except recovery.RecoveryError as exc:
        hooks.out(f"Could not restore: {exc}")
        return 1
    return 0


def cmd_install_heic(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    with Instance(data, clock=hooks.clock) as _held:  # FlickrSync is closed while its environment changes
        result = setupcheck.HeicInstaller(data).run()
    for line in result.output:
        hooks.out(line)
    if result.ok:
        hooks.out("HEIC support is installed. Start FlickrSync again.")
        return 0
    hooks.out(f"Could not install HEIC support ({result.step}). {result.hint}".strip())
    return 1


def cmd_footprint(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    ident = config.load_identity(data, int(hooks.clock()))
    folder = _drive_folder(data)
    drv = footprint.drive(folder, ident.computer_id) if folder is not None and folder.is_dir() else None
    hooks.out(footprint.format_report(footprint.local(data), drv))
    return 0


def cmd_backup_now(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    ident = config.load_identity(data, int(hooks.clock()))
    settings = config.Settings(data, ident.computer_id)
    backups = backup.Backups(data, ident.computer_id, settings.get)
    try:
        res = backups.backup(int(hooks.clock()), "manual")
    finally:
        backups.close()
    hooks.out({"backed_up": f"Backed up: {res.name}", "skipped": "Nothing changed since the last backup.",
               "held": f"Not now: {res.why}", "failed": f"The backup failed: {res.why}"}.get(res.status, res.status))
    return 1 if res.status == "failed" else 0


def cmd_import(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    with Instance(data, clock=hooks.clock) as _held:
        with opened(data, args, hooks, repair=True) as ctx:
            services = hooks.factory(ctx)
            hooks.out(services.import_package(args.import_ or None))
    return 0


def _typed_path(text: str) -> Optional[str]:
    """A folder typed in a terminal, in full (None for nothing typed, which would otherwise mean the current folder)."""
    return os.path.abspath(os.path.expanduser(text.strip())) if text.strip() else None


@contextlib.contextmanager
def _closed_app(data: Path, args: argparse.Namespace, hooks: Hooks,
                new_location: Optional[str] = None) -> Iterator[Services]:
    """The services, never started, while no copy of FlickrSync runs: only one process writes."""
    with Instance(data, clock=hooks.clock) as _held:
        with opened(data, args, hooks, repair=True, new_location=new_location) as ctx:
            services = hooks.factory(ctx)
            try:
                yield services
            finally:
                _guard("close", services.close)


def cmd_add_folder(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    from . import scanner  # here, so the other commands don't load it

    path = _typed_path(args.add_folder)
    if path is None:
        hooks.out("Give the folder's path after --add-folder.")
        return 1
    # The dashboard's own rule for the tags box: commas separate, blanks and repeats are dropped.
    tags = list(dict.fromkeys(t.strip() for t in (args.tags or "").split(",") if t.strip()))
    with _closed_app(data, args, hooks) as services:
        try:
            services.add_folder(path, db.MODE.ONCE if args.once else db.MODE.WATCHED, tags)
        except scanner.FolderError as exc:
            hooks.out(f"Not added: {exc}")
            return 1
    kind = "an Upload once folder" if args.once else "a watched folder"
    tagged = f", with the tags {', '.join(tags)}" if tags else ""
    hooks.out(f"Added {path} as {kind}{tagged}. Start FlickrSync to scan it.")
    return 0


def cmd_drive_location(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    from . import settingstab, setuptab  # here, so the other commands don't load them

    path = _typed_path(args.drive_location)
    if path is None or not config.storable_path(path) or not os.path.isdir(path):
        hooks.out("Give a folder that exists after --drive-location.")
        return 1
    location = setuptab.location_for(Path(path))
    if not args.create and not (location / setupcheck.FOLDER_NAME).is_dir():
        hooks.out(f"There is no FlickrSync folder in {location}. On your first computer, add --create. Otherwise give "
                  "the location you chose there, or wait for your sync tool to bring the folder over.")
        return 1
    if settingstab.holds_data(location, data):  # before the databases are checked against it
        hooks.out(settingstab.HOLDS_DATA)
        return 1
    with _closed_app(data, args, hooks, str(location)) as services:
        old = services.settings.get("drive_location")
        if args.create and services.setup.path == setupcheck.ANOTHER:
            hooks.out("This computer is set to Adding another computer, so it doesn't make the folders. Leave out "
                      "--create and give the location you chose on your first computer.")
            return 1
        try:
            setuptab.set_drive_location(services, str(location), args.create, int(hooks.clock()))
        except setuptab.SetupError as exc:
            hooks.out(str(exc))
            return 1
    was = (f" It was {old}. Your other computers must use the same Google Drive folder, or the same photos could be "
           "uploaded twice." if old and old != str(location) else "")
    hooks.out(f"The Google Drive location is {location}.{was} Start FlickrSync, then finish step 3 on its Setup tab.")
    return 0


def cmd_new_computer_package(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    if _running_here(data, hooks):  # opening the databases could migrate them under the running copy
        hooks.out("FlickrSync is running; close it first, or make the package from the dashboard.")
        return 1
    with opened(data, args, hooks, repair=False) as ctx:
        hooks.out(hooks.factory(ctx).new_computer_package())
    return 0


def _running_here(data: Path, hooks: Hooks) -> bool:
    return Instance(data, clock=hooks.clock).running() is not None


def cmd_install_autostart(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    auto = autostart_mod.Autostart(data)
    kind = autostart_mod.SYSTEMD if args.systemd else None
    res = auto.install(kind, start_now=bool(args.systemd) and not _running_here(data, hooks))
    hooks.out(res.message)
    return 0 if res.ok else 1


def cmd_uninstall_autostart(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    res = autostart_mod.Autostart(data).uninstall()
    hooks.out(res.message)
    return 0 if res.ok else 1


# ---------------------------------------------------------------------------------------------------- the app


def _wait_for_end(services: Services, stop: threading.Event) -> None:
    quit_ready = getattr(services, "quit_ready", None)  # the Quit button; absent on a test double
    while not stop.is_set() and not services.restart_ready.is_set() and not (quit_ready is not None and quit_ready.is_set()):
        stop.wait(0.5)


def _guard(step: str, fn: Callable[[], Any]) -> None:
    try:
        fn()
    except Exception:  # a failed step never keeps the later ones from running
        _LOG.exception("shutdown step failed: %s", step)


def run_app(data: Path, args: argparse.Namespace, hooks: Hooks) -> int:
    inst = Instance(data, clock=hooks.clock, sleep=hooks.sleep)
    manual = not (args.from_login or args.no_browser or args.after_restart)
    got = inst.acquire(hooks.instance_wait_s if args.after_restart else PROBE_WAIT_S)
    info: Optional[dict] = None
    while not got:
        info = inst.running()
        if info is not None:
            break
        got = inst.acquire()  # the other copy ended (or was only a status probe) a moment ago
    if not got:
        url = (info or {}).get("dashboard_url")
        if url and manual:
            hooks.open_browser(url)
        hooks.out(f"FlickrSync is already running{f' at {url}' if url else ''}.")
        return 0  # not an error: a service with Restart=on-failure would loop on a non-zero exit

    stop = threading.Event()
    services: Optional[Services] = None
    again = False
    try:
        hooks.lower_priority()
        hooks.install_signals(stop)  # from here a SIGTERM runs the shutdown order
        done = backuptab.apply_pending_restore(data, int(hooks.clock()), relaunched=args.after_restart)  # a restore asked for on the Backups tab
        if done:
            _LOG.info("%s", done)
        with opened(data, args, hooks, repair=True) as ctx:
            try:
                services = hooks.factory(ctx)
                services.start()
                inst.publish(services.dashboard_url)
                if args.from_login:
                    with contextlib.suppress(Exception):
                        autostart_mod.Autostart(data).record_login_start(int(hooks.clock()))
                if manual and services.dashboard_url:
                    hooks.open_browser(services.dashboard_url)
                if not stop.is_set():
                    (hooks.wait or _wait_for_end)(services, stop)
                quit_asked = getattr(services, "quit_ready", None) is not None and services.quit_ready.is_set()
                again = services.restart_ready.is_set() and not stop.is_set() and not quit_asked  # Quit wins over a restart that was also pending
            finally:
                if services is not None:
                    _guard("stop the engine", services.stop)
                    _guard("flush the ledger", services.flush)
                    _guard("shutdown backup", services.shutdown_backup)
                    _guard("close the activity clock", services.close)
    finally:
        inst.release()
    if not again:
        backuptab.cancel_request(data)  # closed for good: nobody is coming back to carry out a restore
    if again:
        extra = ["--debug"] if args.debug else []
        try:
            hooks.relaunch(extra)
        except OSError as exc:
            _LOG.error("could not start FlickrSync again: %s", exc)
            backuptab.cancel_request(data)
            hooks.out(f"FlickrSync closed to free memory but could not start again ({exc}). Start it again by hand.")
    return 0


COMMANDS = (
    ("restore", cmd_restore), ("install_heic", cmd_install_heic), ("import_", cmd_import),
    ("add_folder", cmd_add_folder), ("drive_location", cmd_drive_location),
    ("footprint", cmd_footprint), ("backup_now", cmd_backup_now),
    ("new_computer_package", cmd_new_computer_package),
    ("install_autostart", cmd_install_autostart), ("uninstall_autostart", cmd_uninstall_autostart),
)


def main(argv: Optional[Sequence[str]] = None, hooks: Optional[Hooks] = None) -> int:
    hooks = hooks or Hooks()
    args = parse(sys.argv[1:] if argv is None else argv)
    if args.version:
        hooks.out(version_text())
        return 0
    try:
        data = config.data_dir(env=hooks.env)
        data.mkdir(parents=True, exist_ok=True)
        log.setup(data, debug=args.debug)
        for name, fn in COMMANDS:
            if getattr(args, name) not in (None, False):
                return fn(data, args, hooks)
        return run_app(data, args, hooks)
    except (StartupError, config.ConfigError, db.DatabaseError, recovery.RecoveryError) as exc:
        _LOG.error("%s", exc)
        hooks.out(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
