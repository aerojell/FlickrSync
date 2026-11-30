"""The dashboard's routes (PLAN.md -> *Build order* 9b onward, decision #100).

``register(dashboard, services)`` adds them. Reads come from :mod:`views`; the few changes go through the
``services`` methods that already exist for them. **No route here can delete or change anything on Flickr, edit a
file, or change a setting** (safety rules 1, 4 and 14); the folder routes only change FlickrSync's own list of
folders, and "Remove" only stops looking at one.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from flickrsync import pickfolder, scanner, server, views
from flickrsync.db import MODE

Reply = Tuple[int, Any]
MAX_PATH = 1024


def _int(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _query_int(query: Dict[str, str], key: str) -> Optional[int]:
    try:
        v = int(query.get(key, ""))
    except ValueError:
        return None
    return v if v > 0 else None


def register(dash: server.Dashboard, services: Any) -> None:
    def skipped(query: Dict[str, str]) -> Reply:
        return 200, views.skipped_page(services, reason=_query_int(query, "reason"), folder=_query_int(query, "folder"),
                                       search=query.get("q", ""), page=_query_int(query, "page") or 1)

    def skipped_csv(query: Dict[str, str]) -> Reply:
        chunks = views.skipped_csv(services, reason=_query_int(query, "reason"), folder=_query_int(query, "folder"),
                                   search=query.get("q", ""))
        return 200, server.Download(chunks, "flickrsync-skipped.csv", failure_tail=views.CSV_FAILURE_TAIL)

    def pause(body: Any) -> Reply:
        if not isinstance(body, dict) or not isinstance(body.get("on"), bool):
            return 400, {"error": "Say whether to pause (on: true or false)"}
        services.set_user_pause(body["on"])
        return 200, {"ok": True}

    def scan_now(_body: Any) -> Reply:
        services.scan_now()
        return 200, {"ok": True}

    def retry(body: Any) -> Reply:
        fid = _int(body.get("id")) if isinstance(body, dict) and "id" in body else None
        if isinstance(body, dict) and "id" in body and fid is None:
            return 400, {"error": "Not a file"}
        n = services.retry_problems(fid)
        views.lists_cache(services).expire()
        return 200, {"ok": True, "retried": n}

    def add_folder(body: Any) -> Reply:
        if not isinstance(body, dict):
            return 400, {"error": "Not a request"}
        path, mode = body.get("path"), body.get("mode")
        if not isinstance(path, str) or not path.strip() or len(path) > MAX_PATH:
            return 400, {"error": "Choose a folder with Browse"}
        if mode not in ("watched", "once"):
            return 400, {"error": "Choose Watch or Upload once"}
        try:
            fid = services.add_folder(path.strip().strip('"'), MODE.WATCHED if mode == "watched" else MODE.ONCE)
        except scanner.FolderError as exc:
            return 400, {"error": str(exc)}
        return 200, {"ok": True, "id": fid}

    def browse(_body: Any) -> Reply:  # no body is read: the window only picks a folder (decisions #104, #105)
        kind, value = services.picker.choose()
        if kind == pickfolder.PATH:
            return 200, {"path": value}
        if kind == pickfolder.CANCELLED:
            return 200, {"cancelled": True}
        if kind == pickfolder.TIMED_OUT:
            return 408, {"error": "The folder window timed out because nobody answered. Press Browse to try again."}
        if kind == pickfolder.BUSY:
            return 409, {"error": "A folder window is already open. Look behind the browser."}
        if kind == pickfolder.UNAVAILABLE:
            return 503, {"error": "This computer can't show a folder window (see the note on this page)."}
        return 500, {"error": value or "The folder window couldn't be opened."}

    def picker_check(_body: Any) -> Reply:
        return 200, {"available": services.picker.recheck()}

    def folder_action(fn: Any) -> Any:
        def run(body: Any) -> Reply:
            fid = _int(body.get("id")) if isinstance(body, dict) else None
            if fid is None:
                return 400, {"error": "Not a folder"}
            return 200, {"ok": bool(fn(fid) is not False)}
        return run

    dash.get("/api/skipped", skipped)
    dash.get("/api/skipped.csv", skipped_csv)
    dash.post("/api/pause", pause)
    dash.post("/api/scan-now", scan_now)
    dash.post("/api/retry", retry)
    dash.post("/api/folders/add", add_folder)
    dash.post("/api/folders/browse", browse)
    dash.post("/api/folders/picker-check", picker_check)
    dash.post("/api/folders/remove", folder_action(services.remove_folder))
    dash.post("/api/folders/rescan", folder_action(services.rescan_folder))
