"""The Setup tab, part 1 (PLAN.md -> *Build order* 9d-1, decision #127): the page's data, the path choice, "Install for
me" and the final check. The judging of the ten steps, the fixed HEIC install and the final check themselves are in
:mod:`setupcheck`; this module only gathers what they need from the running app and keeps ``setup.json``.

Nothing here runs by itself. A page read, a button or the once-a-day health check starts a check; the numbers on the
tab bar come from a read-only look that is remembered for half a minute. No route here accepts a package name or any
other argument for the install (safety rule 7), and nothing here can change anything on Flickr.
"""
from __future__ import annotations

import dataclasses
import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from flickrsync import config, drivecheck, ffmpegsetup, flickr, pickfolder, settingstab, setupcheck, setupflickr, takeover
from flickrsync import shared as shared_mod
from flickrsync.db import STATUS
from flickrsync.setupcheck import ANOTHER, DONE, FIRST, START_STEP

TOTAL_STEPS = 12
#: The pause reason (and the status bar) when only the press is left.
READY_TO_START = "Ready: press Start upload now on Setup"
PROGRESS_KEEP_S = 30  #: the tab bar's "7/10" is recomputed at most this often
HEAD_TRIES = 5  #: library photos the final check may ask the image server about

#: Steps whose buttons are built in a later part of 9d (none left).
LATER_STEPS: tuple = ()

#: "Before uploads can start" (a side card): the required steps, in the words of the mockup.
BEFORE = ((1, "Python 3.14 or newer"), (3, "Video support (ffmpeg) installed"), (4, "Google Drive folders tested"),
          (5, "Flickr API key"), (6, "Flickr account connected"), (7, "This computer named"),
          (8, "Flickr library read"), (9, "At least one folder (watched or upload once)"),
          (12, "Start upload now pressed (step 12)"))


class SetupError(ValueError):
    """The request can't be done; the text is shown to the user."""


# --------------------------------------------------------------------------------------------------- the facts


def _installer(services: Any) -> setupcheck.HeicInstaller:
    return services.heic_installer


def _ffmpeg_installer(services: Any) -> Any:
    return services.ffmpeg_installer


def _note_earlier_uploads(services: Any) -> None:
    """A computer that has already uploaded something counts as started, so an update doesn't stop it."""
    if services.setup.uploads_started is not None:
        return
    # the status is written into the query so that the partial index of uploaded files answers it
    if services.db.con.execute(f"SELECT 1 FROM files WHERE status = {STATUS.UPLOADED} LIMIT 1").fetchone():
        services.setup.uploads_started = {"t": None}
        services.setup.save(Path(services.data))


def _facts(services: Any) -> setupcheck.Facts:
    _note_earlier_uploads(services)
    login = services.login
    facts = setupcheck.gather(
        data_dir=Path(services.data), settings=services.settings, login=login, state=services.setup, db=services.db,
        catalog=services.catalog, findings=services.findings, me=services.me,
        library_reading=services.client is not None and not services.catalog.ready,
        installing=_installer(services).running, ffmpeg_installing=_ffmpeg_installer(services).running)
    facts = dataclasses.replace(facts, drive_test=_last_test(services))
    # Step 10 is judged from the start-up entry itself, so its pill can't disagree with the status under it.
    return dataclasses.replace(facts, start_at_login=settingstab._startup(services)["state"] == "on")


def _test_is_current(services: Any, test: Dict[str, Any]) -> bool:
    return (test.get("location") == services.settings.get("drive_location")
            and test.get("path") == (services.setup.path or FIRST))


def _last_test(services: Any) -> Optional[Dict[str, Any]]:
    """The stored Google Drive test, if it was for this location and path. Its account check, and a "seen by another
    computer" check still under way, are made again from the computers as they are now: they change without anyone
    pressing Test access here."""
    test = services.setup.drive_test
    if not test or not _test_is_current(services, test):
        return None
    test = _follow_echo(services, test)
    checks = _checks(test)
    if not any(c.key == "account" for c in checks):
        return test
    live = drivecheck.account_check(services.peer_info, services.me, services.nsid, int(services.clock()),
                                    forgotten(services))
    return _with_check(test, live)


def _checks(test: Dict[str, Any]) -> List[drivecheck.Check]:
    return [drivecheck.Check(c["key"], c["title"], c["state"], c.get("detail", "")) for c in test.get("checks", ())]


def _with_check(test: Dict[str, Any], new: drivecheck.Check) -> Dict[str, Any]:
    checks = [new if c.key == new.key else c for c in _checks(test)]
    return dict(test, **drivecheck.DriveTestResult(test.get("t", 0), checks, test.get("path", FIRST)).to_json())


def _follow_echo(services: Any, test: Dict[str, Any]) -> Dict[str, Any]:
    """Bring "seen by another computer" up to date (decisions #166, #169). It is judged as of the last time the other
    computers were read, so a sleep or a Drive that stopped can't settle it. A pass or a warning is final; after a
    failure only the answer, or a new test, changes it."""
    run = test.get("echo")
    stored = next((c for c in _checks(test) if c.key == "echo"), None)
    if not run or stored is None or stored.state not in (drivecheck.WAITING, drivecheck.FAIL):
        return test
    echo = services.setup_echo
    token = echo.token  # read once: another thread may withdraw it
    if token is None or echo.started != run["started"]:  # FlickrSync was closed, or the check was dropped
        if stored.state == drivecheck.FAIL:
            return test
        return _with_check(test, drivecheck.Check("echo", drivecheck.ECHO_TITLE, drivecheck.FAIL,
                                                  "The check was interrupted. Press Test access again."))
    live = drivecheck.echo_check(token, run["started"], services.peers_read_t, services.peer_info,
                                 services.me, forgotten(services), echo.confirmed_t is not None)
    if live.state == drivecheck.WAITING or (stored.state == drivecheck.FAIL and live.state != drivecheck.OK):
        return test
    new = _with_check(test, live)
    with services.setup_lock:  # not if a button replaced the test or the token meanwhile
        if services.setup.drive_test is not test or echo.token != token:
            return test
        services.setup.drive_test = new
        services.setup.save(Path(services.data))
        if live.state != drivecheck.FAIL:  # a failure keeps the token, for a late answer
            echo.stop()
    return new


def _drive(services: Any) -> Dict[str, Any]:
    """Step 4: the chosen location, what is in it, the tick box and the last test."""
    loc = services.settings.get("drive_location")
    root = Path(loc) / setupcheck.FOLDER_NAME if loc else None
    exists = bool(root and root.is_dir())
    return {"location": loc, "exists": exists,
            "folders": [{"name": n, "there": bool(exists and (root / n).is_dir())} for n in setupcheck.SUBFOLDERS],
            "root": str(root) if root else None,
            "needs_box": sys.platform != "darwin",  # macOS can be asked, so it isn't
            "linux": sys.platform.startswith("linux"),
            "confirmed": services.setup.shared_offline_confirmed(loc),
            "test": _last_test(services)}


def steps(services: Any) -> List[setupcheck.Step]:
    return setupcheck.evaluate(_facts(services))


def progress(services: Any, now: int) -> Dict[str, Any]:
    """What the tab bar shows ("7/10"). A read-only look, remembered for half a minute."""
    got = getattr(services, "_setup_progress", None)
    if got is not None and 0 <= now - got[0] < PROGRESS_KEEP_S:
        return got[1]
    sts = steps(services)
    value = {"done": sum(1 for s in sts if s.state == DONE), "total": TOTAL_STEPS,
             "complete": setupcheck.setup_complete(sts)}
    services._setup_progress = (now, value)
    return value


def _forget_progress(services: Any) -> None:
    services._setup_progress = None
    services._setup_gate = None
    services._refresh_pauses()


# --------------------------------------------------------------------------------------------------- the page


def _python(facts: setupcheck.Facts, services: Any) -> Dict[str, Any]:
    ok = facts.python[:2] >= setupcheck.MIN_PYTHON
    return {"version": ".".join(str(x) for x in facts.python), "path": facts.python_path, "ok": ok,
            "help": setupcheck.python_help(),
            "picker": {"available": bool(services.picker.available), "fix": pickfolder.FIX,
                       "no_screen": pickfolder.no_screen()}}


def _heic(services: Any, facts: setupcheck.Facts) -> Dict[str, Any]:
    def have(module: str) -> bool:
        try:
            return importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            return False
    status = _installer(services).status()
    return {"status": facts.heic, "pillow": have("PIL"), "pillow_heif": have("pillow_heif"),
            "installing": bool(status["running"]), "manual": setupcheck.manual_command()}


def _ffmpeg(services: Any, facts: setupcheck.Facts) -> Dict[str, Any]:
    status = _ffmpeg_installer(services).status()
    return {"status": facts.ffmpeg, "installing": bool(status["running"]), "bytes": status["bytes"],
            "size": status["size"], "failed": status["hint"] if status["ok"] is False else None,
            "version": ffmpegsetup.VERSION_TEXT.replace("ffmpeg version ", "ffmpeg "),
            "download_mb": round(ffmpegsetup.ZIP_SIZE / (1 << 20))}


def page(services: Any, now: int) -> Dict[str, Any]:
    """Everything the Setup tab shows."""
    facts = _facts(services)
    sts = setupcheck.evaluate(facts)
    state = services.setup
    done = sum(1 for s in sts if s.state == DONE)
    by_n = {s.number: s for s in sts}
    out_steps = []
    for s in sts:
        d = s.to_json()
        d["later"] = s.number in LATER_STEPS
        out_steps.append(d)
    complete = setupcheck.setup_complete(sts)
    services._setup_progress = (now, {"done": done, "total": TOTAL_STEPS, "complete": complete})
    name = services.settings.get("name") or ""
    return {
        "path": state.path or FIRST, "path_chosen": state.path is not None,
        "steps": out_steps, "done": done, "total": TOTAL_STEPS, "complete": complete,
        "before": [{"n": n, "label": label, "done": by_n[n].state == DONE} for n, label in BEFORE],
        "python": _python(facts, services), "heic": _heic(services, facts), "video": _ffmpeg(services, facts),
        "name": {"value": name, "default": config.default_computer_name(), "clash": bool(facts.name_clash)},
        "folders": facts.folders,
        "known_drives": services.suggestions.drive_count(),
        "drive": _drive(services),
        "flickr": setupflickr.page(services, now),
        "startup": settingstab._startup(services),
        "final": state.final_check,
        "started": state.uploads_started if state.started else None,
        "restore": takeover.offer(services, now), "restored_as": state.restored_as,
        "restore_failed": state.restore_failed,
    }


# --------------------------------------------------------------------------------------------------- the buttons


def start_uploading(services: Any, now: int) -> None:
    """Step 12, **Start upload now**: remembered for good. Refused while another required step doesn't pass."""
    missing = [str(s.number) for s in steps(services)
               if s.required and s.number != START_STEP and s.state != DONE]
    if missing:
        raise SetupError("Finish the required steps first: step " + ", ".join(missing) + ".")
    if not services.setup.started:
        services.setup.uploads_started = {"t": int(now)}
        services.setup.save(Path(services.data))
    _forget_progress(services)


def restore_computer(services: Any, computer: Any, now: int) -> None:
    """Step 8's **Restore and restart** (:mod:`flickrsync.takeover`)."""
    try:
        takeover.request(services, computer, now)
    except takeover.TakeoverError as exc:
        raise SetupError(str(exc)) from exc


def set_path(services: Any, path: Any) -> None:
    """First computer / Adding another computer. After step 4 FlickrSync may correct it (9d-2)."""
    if path not in (FIRST, ANOTHER):
        raise SetupError("Choose First computer or Adding another computer.")
    with services.setup_lock:
        if path != services.setup.path:
            services.setup_echo.stop()
        services.setup.path = path
        services.setup.save(Path(services.data))


def location_for(path: Path) -> Path:
    """The location a chosen folder means: choosing the FlickrSync folder itself works too, so it is never nested
    inside itself."""
    if path.name == setupcheck.FOLDER_NAME and (path / setupcheck.SHARED_DIR).is_dir():
        return path.parent
    return path


def set_drive_location(services: Any, location: Any, create: bool, now: int) -> None:
    """"Create folders" (``create``), or using the folder another computer made. Nothing but FlickrSync's own folder
    and its four subfolders is ever made there."""
    if not isinstance(location, str) or not location.strip():
        raise SetupError("Press Browse and choose the Google Drive location first.")
    path = Path(location.strip())
    if not path.is_dir():
        raise SetupError("The Google Drive location isn't a folder that exists.")
    path = location_for(path)
    if not create and not (path / setupcheck.FOLDER_NAME).is_dir():
        raise SetupError("There is no FlickrSync folder there. Choose the location you picked on your first "
                         "computer, or wait for Google Drive to bring the folder over. If this is your first computer, "
                         "choose First computer at the top of this page."
                         if (services.setup.path or FIRST) == ANOTHER else
                         "There is no FlickrSync folder there yet. Press Create folders.")
    old = services.settings.get("drive_location")
    if str(path) != old:
        try:
            settingstab.save(services, {"drive_location": str(path)}, now)
        except settingstab.SettingsError as exc:
            raise SetupError(str(exc)) from exc
        with services.setup_lock:
            services.setup.drive_test = None
            services.setup_echo.stop()
            services.setup.save(Path(services.data))
    elif create:
        try:
            setupcheck.create_folders(path)
        except (config.ConfigError, OSError) as exc:
            raise SetupError(f"The folders couldn't be made: {exc}") from exc
        services.rewire()
    _forget_progress(services)


def set_offline(services: Any, on: Any, now: int) -> None:
    """The "shared is Available offline" box, remembered for this location."""
    loc = services.settings.get("drive_location")
    if not isinstance(on, bool):
        raise SetupError("Tick or untick the box.")
    if not loc:
        raise SetupError("Choose the Google Drive location first.")
    if on:
        services.setup.confirm_shared_offline(now, loc)
    else:
        services.setup.offline_ack = None
    with services.setup_lock:
        services.setup.drive_test = None  # test again with the new answer
        services.setup_echo.stop()
        services.setup.save(Path(services.data))
    _forget_progress(services)


def forgotten(services: Any) -> set:
    """The computers the user has forgotten, as far as they are known."""
    return shared_mod.forgotten_computers(services.db)


def _peers(services: Any, now: int) -> List[Any]:
    """The heartbeats as they are now (the regular job may not have read a newly chosen folder yet)."""
    beats = services.heartbeats
    if beats is not None:
        try:
            return list(beats.read(now, None, services.computer_name)[0])
        except OSError:
            pass
    return list(services.peer_info)


def _connect_shared(services: Any) -> None:
    """Start using the shared folder if it appeared after FlickrSync last looked (Drive not mounted or still
    syncing then); until it does, uploads stay paused."""
    loc = services.settings.get("drive_location")
    if services.shared is None and loc and (Path(loc) / setupcheck.FOLDER_NAME / setupcheck.SHARED_DIR).is_dir():
        services.rewire()


def drive_test(services: Any, now: int) -> Dict[str, Any]:
    """"Test access". Afterwards other computers' heartbeats settle which path this is."""
    state = services.setup
    loc = services.settings.get("drive_location")
    if not loc:
        raise SetupError("Choose the Google Drive location first.")
    _connect_shared(services)
    peers = _peers(services, now)
    note = None
    shared = Path(loc) / setupcheck.FOLDER_NAME / setupcheck.SHARED_DIR
    if shared.is_dir():  # only a folder that is there can say who else uses it
        gone = forgotten(services)
        _path, note = setupcheck.choose_path(state, sum(1 for p in peers if p.id != services.me and p.id not in gone))
    services.setup_echo.stop()  # each press is a new test
    token = services.setup_echo.start(now) if (state.path or FIRST) == ANOTHER else None
    result = setupcheck.run_drive_test(
        Path(loc), now, path=state.path or FIRST, peers=peers, me=services.me, my_nsid=services.nsid,
        echo=drivecheck.echo_check(token, now, now, peers, services.me, forgotten(services)) if token else None,
        offline_ack=state.shared_offline_confirmed(loc), forgotten=forgotten(services))
    _connect_shared(services)  # the test may just have made the folder
    test = dict(result.to_json(), location=loc, note=note)
    if token and any(c.key == "echo" for c in result.checks):
        test["echo"] = {"started": int(now)}  # the token itself is never stored
        services.engine.make_due("heartbeat")  # publish the token without waiting for the next turn
    else:
        services.setup_echo.stop()
    with services.setup_lock:
        state.drive_test = test
        state.save(Path(services.data))
    _forget_progress(services)
    return state.drive_test


def heic_install(services: Any) -> bool:
    """"Install for me". Takes nothing from the request: it is always the same two commands (safety rule 7).
    Returns False if it is already running."""
    started = _installer(services).start()
    _forget_progress(services)
    return started


def heic_status(services: Any, since: int = 0) -> Dict[str, Any]:
    out = _installer(services).status(max(0, int(since)))
    if not out["running"]:
        _forget_progress(services)
    return out


def ffmpeg_download(services: Any) -> bool:
    """"Download ffmpeg". Takes nothing from the request: it is always the one pinned download (safety rule 7).
    Returns False if it is already running."""
    started = _ffmpeg_installer(services).start()
    _forget_progress(services)
    return started


def ffmpeg_status(services: Any, since: int = 0) -> Dict[str, Any]:
    out = _ffmpeg_installer(services).status(max(0, int(since)))
    if not out["running"]:
        _forget_progress(services)
    return out


def final_check(services: Any, now: int) -> Dict[str, Any]:
    """Step 11: uploads nothing and writes no claim. The Google Drive part writes and removes its own small test
    files, as the Drive test does. The result is kept in ``setup.json``."""
    state = services.setup
    client = services.client

    def login_check() -> str:
        if client is None:
            raise RuntimeError("Not connected to Flickr yet.")
        nsid, user = flickr.test_login(client)
        return f"Connected as {user or nsid} with upload-only access."

    def budget_status() -> str:
        return f"{services.calls_hour(now)} of {services.allowance(now)} calls used this hour."

    def head_check() -> Optional[bool]:
        if client is None:
            return None
        from flickrsync import matcher
        rows = services.db.con.execute(
            "SELECT id, server, osecret, format FROM cat.photos WHERE server IS NOT NULL AND osecret IS NOT NULL "
            "AND format IS NOT NULL ORDER BY id DESC LIMIT ?", (HEAD_TRIES,)).fetchall()
        if not rows:
            return None
        # One of them may have been deleted on Flickr since it was listed: any answer with a size will do.
        for row in rows:
            url = matcher.original_url(row[1], row[2], row[0], row[3])
            if url is not None and (client.head_size(url) or -1) >= 0:
                return True
        return False

    def drive_checks() -> List[setupcheck.Check]:
        loc = services.settings.get("drive_location")
        res = setupcheck.run_drive_test(
            Path(loc) if loc else None, now, path=state.path or FIRST, peers=list(services.peer_info), me=services.me,
            my_nsid=services.nsid, offline_ack=state.shared_offline_confirmed(loc), forgotten=forgotten(services))
        return res.checks[:5]

    from cedarwoodcommon import memory
    result = setupcheck.final_check(
        now, first_computer=(state.path or FIRST) == FIRST, login_check=login_check, budget_status=budget_status,
        head_check=head_check, drive_checks=drive_checks, free_memory=memory.free_bytes,
        dry_run=lambda: services.matcher.dry_run(now), waiting=services.matcher.waiting_count)
    state.final_check = result.to_json()
    state.save(Path(services.data))
    _forget_progress(services)
    return state.final_check
