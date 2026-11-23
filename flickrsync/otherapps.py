"""Your other photo apps: what they tell FlickrSync, and what FlickrSync tells them
(PLAN.md -> *Your other photo apps*, docs/FOR-OTHER-APPS.md sections 5, 6 and 11).

**Information from other apps can only make FlickrSync upload less**: a deletion
becomes a tombstone, an edit becomes an alias. Nothing here calls Flickr, uploads,
or writes outside FlickrSync's own places: its own folder in ``CedarwoodApps-local/``
and its copy of the spec in ``shared/`` (safety rule 11).

This part reads the apps in Google Drive's ``CedarwoodApps/`` (``deleted`` and
``edited`` lines) and publishes FlickrSync's own presence. The local exchange
(``moved``, ``deleted-local``, ``fingerprints.db``) is a separate part.
"""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from cedarwoodcommon import apps, files
from flickrcommon import exchange
from flickrsync.catalog import Catalog
from flickrsync.db import Database

OWN_APP = "FlickrSync"
POLL_INTERVAL = 15 * 60  #: other apps' files are read at start-up and this often
POSITIONS_KEY = "otherapps_positions"
INFO_KEY = "otherapps_info"
SPEC_NAME = "FOR-OTHER-APPS.md"


@dataclass
class AppReport:
    """What Settings -> *Your other photo apps* shows about one app."""

    name: str
    version: Optional[str] = None
    problem: Optional[str] = None  #: why its files aren't used (no app.json, another account, ...)
    deleted: int = 0  #: deletions turned into tombstones
    edited: int = 0  #: edits turned into aliases
    bad_lines: int = 0  #: lines skipped: unparseable, newer format, or not valid
    checked_t: Optional[int] = None
    dashboard_url: Optional[str] = None
    dashboard_item_url: Optional[str] = None


class RemoteApps:
    """Reads ``CedarwoodApps/<app>/`` incrementally and applies it to the catalog."""

    def __init__(self, database: Database, catalog: Catalog, root: Path, account_nsid: Optional[str]):
        self.db, self.catalog, self.root, self.nsid = database, catalog, Path(root), account_nsid

    # ---- stored state (small JSON in the state table)

    def _load(self, key: str) -> dict:
        raw = self.db.get_state(key)
        try:
            obj = json.loads(raw) if raw else {}
        except ValueError:
            return {}
        return obj if isinstance(obj, dict) else {}

    def _save(self, key: str, obj: dict) -> None:
        self.db.set_state(key, json.dumps(obj, sort_keys=True, separators=(",", ":")))

    def due(self, now: int) -> bool:
        return now - int(self._load(INFO_KEY).get("_checked_t", 0)) >= POLL_INTERVAL

    def reports(self) -> List[AppReport]:
        """The apps found at the last check, for the Settings tab."""
        info = self._load(INFO_KEY)
        out = []
        for name, rec in sorted(info.items()):
            if name.startswith("_") or not isinstance(rec, dict):
                continue
            out.append(AppReport(name, rec.get("version"), rec.get("problem"), int(rec.get("deleted", 0)),
                                 int(rec.get("edited", 0)), int(rec.get("bad", 0)), rec.get("checked_t"),
                                 rec.get("dashboard_url"), rec.get("dashboard_item_url")))
        return out

    # ---- reading

    def poll(self, now: int, *, force: bool = False) -> List[AppReport]:
        """Read every app's new lines and apply them. Waits until the library has been read once,
        so a deletion is never applied to a catalog that doesn't know the item yet.

        Positions are saved only after a file's lines were applied, so a crash repeats lines
        (harmless: a tombstone or alias is added once) and never loses them.
        """
        if not self.catalog.ready or not (force or self.due(now)):
            return self.reports()
        positions = {k: v for k, v in self._load(POSITIONS_KEY).items() if isinstance(v, int)}
        old_info = self._load(INFO_KEY)
        info: Dict[str, object] = {"_checked_t": now}
        for app in apps.discover_apps(self.root, exclude=(OWN_APP,)):
            rec = self._poll_app(app, positions, now, old_info.get(app.name) or {})
            info[app.name] = rec
        with self.db.transaction():
            self._save(POSITIONS_KEY, positions)
            self._save(INFO_KEY, info)
        return self.reports()

    def _poll_app(self, app: apps.AppInfo, positions: Dict[str, int], now: int, before: dict) -> dict:
        rec = {"deleted": int(before.get("deleted", 0)), "edited": int(before.get("edited", 0)),
               "bad": int(before.get("bad", 0)), "checked_t": now}
        obj = app.app_json
        if obj is None:
            rec["problem"] = {"mismatch": "app.json names a different app"}.get(app.status, "no usable app.json")
            return rec
        rec["version"] = obj.get("version") if isinstance(obj.get("version"), str) else None
        for k in ("dashboard_url", "dashboard_item_url"):
            if isinstance(obj.get(k), str):
                rec[k] = obj[k]
        nsid = obj.get("account_nsid")
        if not isinstance(nsid, str) or (self.nsid is not None and nsid != self.nsid):
            rec["problem"] = "belongs to another Flickr account" if isinstance(nsid, str) else "app.json has no account"
            return rec
        if self.nsid is None:
            rec["problem"] = "this computer isn't connected to Flickr yet"
            return rec
        for base, parse, apply in (("deleted", exchange.parse_deleted, self._apply_deleted),
                                   ("edited", exchange.parse_edited, self._apply_edited)):
            for path in apps.stream_files(app.folder, base, instances=True):
                key = f"{app.name}/{files.logical_name(path.name)}"
                stats = files.ReadStats()
                done = 0
                for line, end in files.iter_jsonl(path, positions.get(key, 0), stats=stats):
                    positions[key] = end
                    item = parse(line)
                    if item is None:
                        rec["bad"] += 1
                    elif apply(item, app.name, now):
                        done += 1
                rec["bad"] += stats.invalid + stats.newer
                rec["deleted" if base == "deleted" else "edited"] += done
        return rec

    # ---- applying (each can only make FlickrSync upload less)

    def _apply_deleted(self, item: exchange.DeletedItem, app: str, now: int) -> bool:
        if self.catalog.tombstone(item.id, now, app, size=item.size, deleted_t=item.t):
            return True
        return self.catalog.tombstone_record(
            item.id, item.t, app, media=item.media, taken=item.taken, width=item.w, height=item.h,
            fmt=item.format, title=item.title, size=item.size, sha1=item.sha1)

    def _apply_edited(self, item: exchange.EditedItem, app: str, now: int) -> bool:
        if item.field == "taken":
            return self.catalog.add_alias(item.id, now, taken=item.old)  # type: ignore[arg-type]
        return self.catalog.add_alias(item.id, now, title=item.old)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- what FlickrSync publishes


def publish_spec(shared: Path, spec_source: Path) -> bool:
    """Copy the exchange spec to ``shared/FOR-OTHER-APPS.md`` for other apps to read. True if it wrote."""
    data = Path(spec_source).read_bytes()
    dest = Path(shared) / SPEC_NAME
    try:
        if dest.read_bytes() == data:
            return False
    except FileNotFoundError:
        pass
    files.atomic_write_bytes(dest, data)
    return True


class LocalPresence:
    """FlickrSync's own folder in ``CedarwoodApps-local/``: ``app.json`` and ``status.json``.
    This is the only place FlickrSync writes in the local exchange."""

    def __init__(self, local_root: Path, version: str, api_port: Optional[int] = None):
        self.folder = Path(local_root) / OWN_APP
        self.version = version
        self.status = apps.StatusPublisher(self.folder, OWN_APP, api_port)

    def announce(self, now: int) -> None:
        """Write ``app.json`` (at start-up and when the version changes)."""
        apps.write_app_json(self.folder, OWN_APP, self.version, now, writes=[], local=True)

    def publish_status(self, now: int, busy_vols=(), heavy: bool = False, on_battery_pause: Optional[bool] = None) -> bool:
        return self.status.publish(now, busy_vols, heavy, on_battery_pause)
