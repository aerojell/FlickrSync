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
from pathlib import Path
from typing import Any, Dict, List, Optional

from flickrsync import config, flickr, pickfolder, settingstab, setupcheck
from flickrsync.setupcheck import ANOTHER, DONE, FIRST

TOTAL_STEPS = 10
PROGRESS_KEEP_S = 30  #: the tab bar's "7/10" is recomputed at most this often
HEAD_TRIES = 5  #: library photos the final check may ask the image server about

#: Steps whose buttons are built in a later part of 9d (3 Google Drive: 9d-2; 4, 5, 7: 9d-3 and 9d-4).
LATER_STEPS = (3, 4, 5, 7)

#: "Before uploads can start" (a side card): the required steps, in the words of the mockup.
BEFORE = ((1, "Python 3.10 or newer"), (3, "Google Drive folders tested"), (4, "Flickr API key"),
          (5, "Flickr account connected"), (6, "This computer named"), (7, "Flickr library read or imported"),
          (8, "At least one folder (watched or upload once)"))


class SetupError(ValueError):
    """The request can't be done; the text is shown to the user."""


# --------------------------------------------------------------------------------------------------- the facts


def _installer(services: Any) -> setupcheck.HeicInstaller:
    return services.heic_installer


def _facts(services: Any) -> setupcheck.Facts:
    login = services.login
    facts = setupcheck.gather(
        data_dir=Path(services.data), settings=services.settings, login=login, state=services.setup, db=services.db,
        catalog=services.catalog, findings=services.findings, me=services.me,
        library_reading=services.client is not None and not services.catalog.ready,
        installing=_installer(services).running)
    # Step 9 is judged from the start-up entry itself, so its pill can't disagree with the status under it.
    return dataclasses.replace(facts, start_at_login=settingstab._startup(services)["state"] == "on")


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
        "python": _python(facts, services), "heic": _heic(services, facts),
        "name": {"value": name, "default": config.default_computer_name(), "clash": bool(facts.name_clash)},
        "folders": facts.folders,
        "startup": settingstab._startup(services),
        "final": state.final_check,
    }


# --------------------------------------------------------------------------------------------------- the buttons


def set_path(services: Any, path: Any) -> None:
    """First computer / Adding another computer. After step 3 FlickrSync may correct it (9d-2)."""
    if path not in (FIRST, ANOTHER):
        raise SetupError("Choose First computer or Adding another computer.")
    services.setup.path = path
    services.setup.save(Path(services.data))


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


def final_check(services: Any, now: int) -> Dict[str, Any]:
    """Step 10: uploads nothing and writes no claim. The Google Drive part writes and removes its own small test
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
            if url is not None and client.head_size(url) is not None:
                return True
        return False

    def drive_checks() -> List[setupcheck.Check]:
        loc = services.settings.get("drive_location")
        res = setupcheck.run_drive_test(
            Path(loc) if loc else None, now, path=state.path or FIRST, peers=list(services.peer_info), me=services.me,
            my_nsid=services.nsid, offline_ack=state.shared_offline_confirmed(loc))
        return res.checks[:5]

    from cedarwoodcommon import memory
    result = setupcheck.final_check(
        now, first_computer=(state.path or FIRST) == FIRST, login_check=login_check, budget_status=budget_status,
        head_check=head_check, drive_checks=drive_checks, free_memory=memory.free_bytes,
        dry_run=lambda: services.matcher.dry_run(now))
    state.final_check = result.to_json()
    state.save(Path(services.data))
    _forget_progress(services)
    return state.final_check
