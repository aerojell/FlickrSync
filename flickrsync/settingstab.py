"""The Settings tab: what to show, and the few things it can do (PLAN.md -> *Build order* 9c-3, decision #111).

:func:`page` only reads. Changes are made in one place, :func:`save`, which the **Save** button calls with every
value on the page at once; nothing is written before that. Three things act at once instead, because they are
actions and not choices: **Disconnect** (removes this computer's saved Flickr login only), **Fix** for the
start-at-login entry, and creating or deleting the one-time new-computer package.

Nothing here calls Flickr. Local photo files are not touched. Settings that other computers share go out through
the normal shared-settings file (the engine job), never straight from here.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from cedarwoodcommon import apps
from flickrcommon import exchange
from flickrsync import autostart as auto
from flickrsync import config, log, people, pickfolder, setupcheck, shared

_LOG = log.get("settingstab")

#: The settings this tab edits (the backup schedule has its own tab).
EDITABLE = ("privacy", "upload_order", "strip_people", "uncertain", "parallel", "speed_cap_kbs", "scan_min",
            "external_rescan_min", "reread_days", "name", "claim_wait_min", "drive_location", "start_at_login")

#: Number boxes: the allowed range shown beside them (the server checks the real rule again).
RANGES = {"speed_cap_kbs": (0, 10_000_000), "scan_min": (5, 240), "reread_days": (1, 30), "claim_wait_min": (2, 120)}

LOCAL_APP_URL_PREFIXES = ("http://127.0.0.1:", "http://localhost:")  #: other apps' links are shown only if local

#: "Shared automatically": what, why, and where this computer's own file is (relative to the shared folder).
SHARES = (
    ("Upload history", "So no computer uploads what another already did", ("ledger", "{me}")),
    ("Upload claims", "So two computers never upload the same new file", ("claims", "{me}")),
    ("Review decisions", "Decide once, applied everywhere", ("decisions", "{me}.jsonl")),
    ("Shared settings", "Privacy, order and rules match on every computer", ("settings", "{me}.json")),
    ("Known external drives", "Suggest folders and keep upload-once results when a drive moves",
     ("drives", "{me}.jsonl")),
    ("Library snapshot", "Shares the weekly Flickr re-read", ("snapshots", "{me}" + exchange.SNAPSHOT_SUFFIX)),
)


class SettingsError(Exception):
    """A value that can't be saved; the text is shown beside the Save button."""


# ------------------------------------------------------------------------------------------------------ page


def _newest(path: Path) -> Optional[int]:
    """When the newest file at ``path`` (a file, or a folder of files) was written, or ``None``."""
    try:
        if path.is_file():
            return int(path.stat().st_mtime)
        best = None
        for p in path.iterdir():
            if p.is_file():
                m = int(p.stat().st_mtime)
                best = m if best is None or m > best else best
        return best
    except OSError:
        return None


def _autostart(services: Any) -> auto.Autostart:
    got = getattr(services, "autostart", None)
    if got is None:
        got = services.autostart = auto.Autostart(Path(services.data))
    return got


def _startup(services: Any) -> Dict[str, Any]:
    a = _autostart(services)
    st = a.status()
    kinds = a.kinds()
    return {"platform": a.platform, "state": st.state, "kind": st.kind, "kinds": kinds, "default_kind": a.default_kind(),
            "path": str(st.path) if st.path else None, "reason": st.reason, "started_from_login": st.started_from_login,
            "data": str(services.data)}


def _account(services: Any) -> Dict[str, Any]:
    login = services.login
    return {"connected": bool(login is not None and login.connected and services.client is not None),
            "nsid": login.user_nsid if login is not None else None,
            "has_key": login is not None}


def _names(services: Any) -> Dict[str, Any]:
    """The "Names to remove" list, readable only here and in memory. ``locked``: there is no API secret yet."""
    login = services.login
    blob = services.settings.get("remove_names")
    out: Dict[str, Any] = {"list": [], "unreadable": False, "locked": login is None}
    if blob:
        try:
            out["list"] = people.open_sealed(blob, login.api_secret) if login is not None else []
            out["unreadable"] = login is None
        except people.Unreadable:
            out["unreadable"] = True
    return out


def _seal_names(services: Any, value: Any) -> Optional[str]:
    """The value to store for the names typed on the page, or None if the list is the same as before."""
    try:
        names = people.clean_list(value)
    except ValueError as exc:
        raise SettingsError(str(exc)) from None
    before = _names(services)
    if not before["unreadable"] and names == before["list"]:
        return None
    if services.login is None:
        raise SettingsError("Enter your API key in Setup first: it locks the list of names.")
    if before["unreadable"] and names:  # only "Start a new list" (an empty one) may replace a list that can't be read
        raise SettingsError("This computer can't read the list of names. Start a new list before adding to it.")
    return people.seal(names, services.login.api_secret)


def _computers(services: Any) -> Dict[str, Any]:
    """"Your other computers" and "Forgotten computers" (decisions #151 to #153)."""
    me, mine, now = services.me, services.nsid, int(services.clock())
    peers = {p.id: p for p in services.peer_info if p.id != me}
    state = shared.forgotten_state(services.db)
    others = []
    for p in sorted(peers.values(), key=lambda p: -p.hb.last_seen_t):
        if p.id in state and state[p.id][2]:
            continue
        theirs = p.hb.account_nsid
        account = "none" if not theirs else None if not mine else "same" if theirs == mine else "different"
        others.append({"id": p.id, "name": p.hb.name, "seen_t": p.hb.last_seen_t, "account": account,
                       "inactive": now - p.hb.last_seen_t >= shared.INACTIVE_S})

    def name_of(computer: str) -> str:
        if computer == me:
            return services.computer_name
        return peers[computer].hb.name if computer in peers else computer

    gone = [{"id": c, "name": name_of(c), "seen_t": peers[c].hb.last_seen_t if c in peers else None,
             "t": t or None, "by": name_of(by) if by else None}
            for c, (t, by, on) in sorted(state.items(), key=lambda kv: -kv[1][0]) if on and c != me]
    return {"others": others, "forgotten": gone}


def _drive(services: Any, now: int) -> Dict[str, Any]:
    loc = services.settings.get("drive_location")
    folder = services.drive_folder
    me = services.me
    gone = shared.forgotten_computers(services.db)
    others = [p for p in services.peer_info if p.id != me and p.id not in gone]
    seen = max((p.hb.last_seen_t for p in others), default=None)
    subs = {}
    if folder is not None:
        for name in setupcheck.SUBFOLDERS:
            subs[name] = (Path(folder) / name).is_dir()
    shares = []
    sh = services.shared
    for what, why, parts in SHARES:
        t = _newest(sh.joinpath(*[x.format(me=me) for x in parts])) if sh is not None else None
        shares.append({"what": what, "why": why, "t": t})
    f = services.findings
    return {"location": loc, "folder": str(folder) if folder is not None else None, "reachable": sh is not None,
            # sent with the page, so Browse is never offered while the dashboard's first poll is still on its way
            "no_screen": pickfolder.no_screen() and not services.picker.available,
            "subfolders": subs, "others": [p.hb.name for p in others], "seen_t": seen, "shares": shares,
            "duplicate_name": bool(f is not None and me in (f.duplicate_names or ())),
            "level": services.drive_space.level(now) if services.drive_space is not None else None}


def _package(services: Any, now: int) -> Dict[str, Any]:
    pk = services.packages
    if pk is None:
        return {"available": False, "why": "Set the Google Drive location first.", "state": "none"}
    st = pk.status(now)
    why = None
    if not services.nsid:
        why = "Connect to Flickr first."
    elif not services.catalog.ready:
        why = "FlickrSync hasn't read your Flickr library yet."
    else:
        why = services.drive_space.blocks_package(now) if services.drive_space is not None else None
    return {"available": why is None, "why": why, "state": st.state, "created_t": st.created_t,
            "expires_t": st.expires_t, "size": st.size, "imported_by": st.imported_by, "imported_t": st.imported_t,
            "folder": str(Path(services.drive_folder) / setupcheck.EXPORT_DIR) if services.drive_folder else None}


def parallel_now(services: Any, now: int) -> Optional[Dict[str, Any]]:
    """The "Now: 3 at a time" line (Settings, and this computer's card on the Overview): only while Automatic is chosen and something is uploading."""
    uploader = services.uploader  # one read: the engine can set it to None while the page is being built
    level = uploader.level_now(now) if uploader is not None else None
    if level is None:
        return None
    return {"level": level[0], "per_hour": None if level[1] is None else int(round(level[1]))}


def _app_folders(services: Any) -> Dict[str, Optional[str]]:
    """Where other apps' files are looked for: in Google Drive and on this computer."""
    loc = services.settings.get("drive_location")
    return {"drive": str(Path(loc) / apps.DRIVE_FOLDER) if loc else None, "local": str(services.local_apps_root)}


def _safe_url(url: Optional[str]) -> Optional[str]:
    return url if isinstance(url, str) and url.startswith(LOCAL_APP_URL_PREFIXES) and len(url) <= 300 else None


def _apps(services: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    remote, local = services.remote_apps, services.local_apps
    for r in (remote.reports() if remote is not None else []):
        bits = []
        if r.deleted:
            bits.append(f"{r.deleted} deletions on Flickr")
        if r.edited:
            bits.append(f"{r.edited} edits")
        out.append({"name": r.name, "version": r.version, "where": "Google Drive", "problem": r.problem,
                    "used": ", ".join(bits), "checked_t": r.checked_t, "url": _safe_url(r.dashboard_url)})
    for r in (local.reports() if local is not None else []):
        bits = []
        if r.moved:
            bits.append(f"{r.moved} moves applied")
        if r.removed:
            bits.append(f"{r.removed} local deletions")
        out.append({"name": r.name, "version": r.version, "where": "This computer", "problem": r.problem,
                    "used": ", ".join(bits), "checked_t": r.checked_t, "url": None})
    return out


def pairing(services: Any) -> Dict[str, Any]:
    """Apps waiting to be allowed, and apps that are (the local API, spec 12.2)."""
    api = getattr(services, "local_api", None)
    return api.pairing_section() if api is not None else {"pending": [], "paired": []}


def page(services: Any, now: int) -> Dict[str, Any]:
    """Everything the Settings tab shows."""
    s = services.settings
    values = {k: s.get(k) for k in EDITABLE}
    if values["drive_location"] is None:
        values["drive_location"] = ""
    scopes = {k: config.SPEC_BY_KEY[k].scope for k in EDITABLE}
    changed = {}
    for k in EDITABLE:
        if scopes[k] == config.SHARED:
            sv = s.shared_value(k)
            if sv.t:
                changed[k] = {"t": sv.t, "me": sv.by == services.me}
    heic = setupcheck.heic_status(Path(services.data))
    return {"values": values, "scopes": scopes, "ranges": {k: list(v) for k, v in RANGES.items()}, "changed": changed,
            "account": _account(services), "names": _names(services), "drive": _drive(services, now), "computers": _computers(services), "package": _package(services, now),
            "apps": _apps(services), "pairing": pairing(services), "startup": _startup(services), "heic": heic, "version": services.version,
            "parallel_now": parallel_now(services, now), "app_folders": _app_folders(services),
            "default_name": config.default_computer_name(), "problems": list(s.problems)}


# ------------------------------------------------------------------------------------------------------ save


HOLDS_DATA = ("FlickrSync's own data folder is inside that folder, so it can't be the Google Drive location. "
              "Choose your Google Drive folder.")


def holds_data(location: Path, data: Path) -> bool:
    """With such a Google Drive location the databases would be "in Google Drive" and not open again."""
    return config.is_within(data, location)


def _check_location(value: str, data: Path) -> str:
    """The Google Drive location the user chose, made ready (FlickrSync's own folder and its four subfolders)."""
    path = Path(value)
    if not path.is_dir():
        raise SettingsError("The Google Drive location isn't a folder that exists.")
    if holds_data(path, data):
        raise SettingsError(HOLDS_DATA)
    try:
        setupcheck.create_folders(path)
    except (config.ConfigError, OSError) as exc:
        raise SettingsError(f"The Google Drive location can't be used: {exc}") from exc
    return str(path)


def save(services: Any, values: Dict[str, Any], now: int, startup_kind: Optional[str] = None) -> Dict[str, Any]:
    """Save every value on the page. All of them are checked first, so a bad one saves nothing. Returns what
    happened (``changed`` keys, ``problems`` that need a look). Raises :class:`SettingsError`."""
    if not isinstance(values, dict) or not values:
        raise SettingsError("Nothing to save.")
    values = dict(values)
    new_names = _seal_names(services, values.pop("remove_names")) if "remove_names" in values else None
    unknown = [k for k in values if k not in EDITABLE]
    if unknown:
        raise SettingsError(f"Not a setting on this tab: {unknown[0]}")
    s = services.settings
    clean: Dict[str, Any] = {}
    for key, value in values.items():
        spec = config.SPEC_BY_KEY[key]
        if key == "drive_location":
            value = value.strip().strip('"') if isinstance(value, str) else value
            value = None if value in ("", None) else value
        if key == "name" and isinstance(value, str):
            value = value.strip()
        if not spec.check(value):
            raise SettingsError(f"{spec.label}: that value isn't allowed.")
        clean[key] = value
    if new_names is not None:
        clean["remove_names"] = new_names
    old_location = s.get("drive_location")
    if clean.get("drive_location") not in (None, old_location):
        clean["drive_location"] = _check_location(clean["drive_location"], Path(services.data))
    problems: List[str] = []
    startup_wanted = clean.get("start_at_login")
    if startup_wanted is not None:
        problems += _apply_startup(services, startup_wanted, startup_kind)
        if problems and startup_wanted and _autostart(services).status().state != auto.ON:
            clean["start_at_login"] = False  # it didn't turn on: don't claim it did
        elif problems and not startup_wanted and _autostart(services).status().state != auto.OFF:
            clean["start_at_login"] = True  # it didn't turn off (the entry is still there): don't claim it did
    changed = [k for k, v in clean.items() if s.set(k, v, now)]
    if changed:
        s.save()
        if "remove_names" in changed or "strip_people" in changed:
            services._refresh_pauses()
        if any(config.SPEC_BY_KEY[k].scope == config.SHARED for k in changed):
            services.engine.make_due("shared-settings")
        if "drive_location" in changed:
            services.rewire()
        if "name" in changed:
            services.refresh_name()
    return {"changed": changed, "problems": problems}


def _apply_startup(services: Any, want: bool, kind: Optional[str]) -> List[str]:
    a = _autostart(services)
    st = a.status()
    if st.state == auto.UNSUPPORTED:
        return [st.reason] if want else []
    if want:
        if st.state == auto.ON and (kind is None or kind == st.kind):
            return []
        res = a.install(kind if kind in a.kinds() else None)
    else:
        if st.state == auto.OFF:
            return []
        res = a.uninstall()
    return [] if res.ok else [res.message]


def fix_startup(services: Any) -> auto.Result:
    """Rewrite an out-of-date start-at-login entry."""
    a = _autostart(services)
    return a.install(a.status().kind)


# ------------------------------------------------------------------------------------------------------ actions


def disconnect(services: Any) -> bool:
    """Remove this computer's saved Flickr login (the token, its secret and the account ID). The API key stays, so
    Setup can connect again. Flickr itself is not contacted: the permission stays in the user's Flickr account
    until they remove it there."""
    login = services.login
    if login is None:
        return False
    config.save_login(Path(services.data), config.Login(login.api_key, login.api_secret))
    services.rewire()
    return True


def set_forgotten(services: Any, computer: Any, on: bool, now: int) -> None:
    """**Forget computer** (``on``) and **Undo**: one line in this computer's own decisions file. Nothing of the other
    computer's is touched; its uploads still count for duplicate checks and its API calls for the budget."""
    if services.decisions is None or services.shared is None or not services.shared.is_dir():
        raise SettingsError("The shared folder can't be reached. Try again when it is.")
    state = shared.forgotten_state(services.db)
    known = {p.id for p in services.peer_info} if on else set(state)
    if not isinstance(computer, str) or computer == services.me or computer not in known:
        raise SettingsError("That computer isn't in the list any more.")
    try:
        (services.decisions.forget if on else services.decisions.restore)(computer, now)
    except OSError as exc:
        raise SettingsError(f"The shared folder couldn't be written: {exc.strerror or exc}") from exc
    services._setup_gate = None  # warnings, the account pause and Setup follow at once
    services._setup_progress = None
    services.engine.make_due("heartbeat")
    services._refresh_pauses()


def create_package(services: Any) -> Dict[str, Any]:
    text = services.new_computer_package()
    ok = text.startswith("New-computer package made")
    return {"ok": ok, "message": text}


def delete_package(services: Any) -> bool:
    pk = services.packages
    return bool(pk is not None and pk.delete())
