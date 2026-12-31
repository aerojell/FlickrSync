"""The dashboard's routes (PLAN.md -> *Build order* 9b onward, decision #100).

``register(dashboard, services)`` adds them. Reads come from :mod:`views`; the few changes go through the
``services`` methods that already exist for them. **No route here can delete or change anything on Flickr, edit a
file** (safety rules 1, 4 and 14); the folder routes only change FlickrSync's own list of folders, and "Remove"
only stops looking at one. The only routes that change a setting are ``/api/backups/settings`` (the backup schedule)
and ``/api/settings/save`` (the Save button on Settings, which checks every value the setting itself allows); no
route can change anything a setting doesn't allow, and none can turn a safety rule off.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from cedarwoodcommon.localapi import ApiError
from flickrsync import backuptab, pickfolder, review, scanner, server, settingstab, config, setupflickr, setuptab, views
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
        try:
            services.set_user_pause(body["on"])
        except OSError as exc:
            why = exc.strerror or str(exc)
            if body["on"]:
                return 500, {"error": "Uploads are paused now, but the pause couldn't be saved, so a restart will "
                                      f"resume them: {why}"}
            return 500, {"error": f"Uploads are still paused: the saved pause couldn't be removed: {why}"}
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
        tags = body.get("tags", [])
        if not isinstance(tags, list):
            return 400, {"error": "Not a list of tags"}
        try:
            fid = services.add_folder(path.strip().strip('"'), MODE.WATCHED if mode == "watched" else MODE.ONCE, tags)
        except scanner.FolderError as exc:
            return 400, {"error": str(exc)}
        return 200, {"ok": True, "id": fid}

    def folder_tags(body: Any) -> Reply:
        fid = _int(body.get("id")) if isinstance(body, dict) else None
        tags = body.get("tags") if isinstance(body, dict) else None
        if fid is None or not isinstance(tags, list):
            return 400, {"error": "Not a folder and its tags"}
        try:
            changed = services.set_folder_tags(fid, tags)
        except scanner.FolderError as exc:
            return 400, {"error": str(exc)}
        return 200, {"ok": True, "changed": changed}

    def drive_action(add: bool) -> Any:
        def run(body: Any) -> Reply:
            vol, path = (body.get("vol"), body.get("path")) if isinstance(body, dict) else (None, None)
            if not isinstance(vol, str) or not isinstance(path, str):
                return 400, {"error": "Not a folder on a known drive"}
            try:
                (services.suggestions.add if add else services.suggestions.dismiss)(vol, path)
            except scanner.FolderError as exc:
                return 400, {"error": str(exc)}
            return 200, {"ok": True}
        return run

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

    def review_page(query: Dict[str, str]) -> Reply:
        kind = query.get("kind")
        return 200, review.page(services, kind=kind if kind in ("photo", "video") else None,
                                page=_query_int(query, "page") or 1)

    def review_preview(query: Dict[str, str]) -> Reply:
        fid = _query_int(query, "id")
        got = review.preview(services, fid) if fid else None
        return (200, server.Binary(*got)) if got else (404, {"error": "No preview"})

    def review_full(query: Dict[str, str]) -> Reply:
        fid = _query_int(query, "id")
        got = review.full(services, fid) if fid else None
        if got is None:
            return 404, {"error": "This picture can't be opened."}
        body, ctype = got
        if isinstance(body, bytes):
            return 200, server.Binary(body, ctype)
        return 200, server.Download(body, "picture", ctype, inline=True)

    def review_one(same: bool) -> Any:
        def run(body: Any) -> Reply:
            fid = _int(body.get("id")) if isinstance(body, dict) else None
            if not fid:
                return 400, {"error": "Not a file"}
            flickr_id = _int(body.get("flickr_id")) if same else None
            if same and not flickr_id:
                return 400, {"error": "Choose one of the photos shown for this file."}
            status, answer = review.decide(services, fid, same=same, flickr_id=flickr_id)
            if status == 200:
                views.lists_cache(services).expire()
            return status, answer
        return run

    def skipped_upload(body: Any) -> Reply:
        fid = _int(body.get("id")) if isinstance(body, dict) else None
        if not fid:
            return 400, {"error": "Not a file"}
        status, answer = review.upload_skipped(services, fid)
        if status == 200:
            views.lists_cache(services).expire()
        return status, answer

    def review_all(same: bool) -> Any:
        def run(body: Any) -> Reply:
            kind = body.get("kind") if isinstance(body, dict) else None
            if kind not in (None, "photo", "video"):
                return 400, {"error": "Not a kind of file"}
            answer = review.bulk(services, same=same, kind=kind)
            views.lists_cache(services).expire()
            return 200, answer
        return run

    def interrupted(body: Any) -> Reply:
        fid = _int(body.get("id")) if isinstance(body, dict) else None
        if not fid or not isinstance(body.get("on_flickr"), bool):
            return 400, {"error": "Say which file, and whether it is on Flickr (on_flickr: true or false)"}
        if not services.resolve_interrupted(fid, body["on_flickr"]):
            return 409, {"error": "That file isn't waiting for an answer any more."}
        views.lists_cache(services).expire()
        return 200, {"ok": True}

    def backups_page(query: Dict[str, str]) -> Reply:
        return 200, backuptab.page(services, int(services.clock()))

    def backups_now(body: Any) -> Reply:
        answer = backuptab.back_up_now(services, int(services.clock()))
        if answer["status"] == "failed":
            return 500, {"error": "The backup didn't work: " + (answer["why"] or "unknown error")}
        return 200, answer

    def backups_settings(body: Any) -> Reply:
        body = body if isinstance(body, dict) else {}
        hours, to_drive = body.get("hours"), body.get("to_drive")
        if hours is not None and (isinstance(hours, bool) or not isinstance(hours, int)):
            return 400, {"error": "Choose one of the listed intervals"}
        if to_drive is not None and not isinstance(to_drive, bool):
            return 400, {"error": "to_drive must be true or false"}
        if hours is None and to_drive is None:
            return 400, {"error": "Nothing to change"}
        try:
            backuptab.set_schedule(services, int(services.clock()), hours=hours, to_drive=to_drive)
        except ValueError:
            return 400, {"error": "Choose one of the listed intervals"}
        return 200, {"ok": True}

    def settings_page(query: Dict[str, str]) -> Reply:
        return 200, settingstab.page(services, int(services.clock()))

    def settings_save(body: Any) -> Reply:
        if not isinstance(body, dict) or not isinstance(body.get("values"), dict):
            return 400, {"error": "Nothing to save."}
        kind = body.get("startup_kind")
        if kind is not None and not isinstance(kind, str):
            return 400, {"error": "Not a start-up choice."}
        try:
            return 200, dict(settingstab.save(services, body["values"], int(services.clock()), kind), ok=True)
        except settingstab.SettingsError as exc:
            return 400, {"error": str(exc)}

    def settings_disconnect(body: Any) -> Reply:
        if not settingstab.disconnect(services):
            return 409, {"error": "There is no saved Flickr login on this computer."}
        return 200, {"ok": True}

    def settings_computer(forget: bool) -> Any:
        def run(body: Any) -> Reply:
            computer = body.get("id") if isinstance(body, dict) else None
            try:
                settingstab.set_forgotten(services, computer, forget, int(services.clock()))
            except settingstab.SettingsError as exc:
                return 409, {"error": str(exc)}
            return 200, {"ok": True}
        return run

    def settings_fix_startup(body: Any) -> Reply:
        res = settingstab.fix_startup(services)
        return (200, {"ok": True, "message": res.message}) if res.ok else (500, {"error": res.message})

    def settings_make_package(body: Any) -> Reply:
        got = settingstab.create_package(services)
        return (200, got) if got["ok"] else (409, {"error": got["message"]})

    def settings_remove_package(body: Any) -> Reply:
        if not settingstab.delete_package(services):
            return 409, {"error": "There is no package to remove."}
        return 200, {"ok": True}

    def backups_space(body: Any) -> Reply:
        card = backuptab.check_space(services, int(services.clock()))
        if card is None:
            return 409, {"error": "Google Drive isn't set up yet."}
        return 200, card

    def backups_open(body: Any) -> Reply:
        if not backuptab.open_folder(services):
            return 500, {"error": "Couldn't open the folder. It is " + str(services.backups.folder)}
        return 200, {"ok": True}

    def backups_restore(body: Any) -> Reply:
        name = body.get("backup") if isinstance(body, dict) else None
        if not isinstance(name, str) or not name:
            return 400, {"error": "Choose a backup"}
        error = backuptab.request_restore(services, name, int(services.clock()))
        return (409, {"error": error}) if error else (200, {"ok": True, "restarting": True})

    def end_app(kind: str) -> Any:
        """Restart and Quit in Settings (decision #125). Both only ask for the orderly close ``__main__`` already does; the
        reply goes out first, and the page then waits for the app to answer again (restart) or stop (quit)."""
        def run(body: Any) -> Reply:
            if getattr(services, "ending", None) != "quit":  # once quitting, a later Restart must not undo it
                services.ending = kind
                (services.quit_ready if kind == "quit" else services.restart_ready).set()
            return 200, {"ok": True, "ending": services.ending}
        return run

    def identity_answer(body: Any) -> Reply:
        choice = body.get("choice") if isinstance(body, dict) else None
        if not services.answer_moved(choice, int(services.clock())):
            return 400, {"error": "There is nothing to answer."}
        return 200, {"ok": True}

    def setup_page(query: Dict[str, str]) -> Reply:
        return 200, setuptab.page(services, int(services.clock()))

    def setup_path(body: Any) -> Reply:
        try:
            setuptab.set_path(services, body.get("path") if isinstance(body, dict) else None)
        except setuptab.SetupError as exc:
            return 400, {"error": str(exc)}
        return 200, {"ok": True}

    def setup_call(fn) -> Reply:
        try:
            fn()
        except setuptab.SetupError as exc:
            return 400, {"error": str(exc)}
        except OSError as exc:
            return 400, {"error": f"FlickrSync couldn't write there: {exc.strerror or exc}. Check that Google Drive "
                                  "is running and has room, then try again."}
        return 200, {"ok": True}

    def flickr_call(fn) -> Reply:
        try:
            got = fn()
        except setupflickr.FlickrSetupError as exc:
            return 400, dict(exc.extra, error=str(exc))
        except (OSError, config.ConfigError) as exc:
            return 400, {"error": f"FlickrSync couldn't save that: {exc}"}
        return 200, {"ok": True, "url": got} if isinstance(got, str) else {"ok": True}

    def setup_key(body: Any) -> Reply:
        got = body if isinstance(body, dict) else {}
        return flickr_call(lambda: setupflickr.save_key(services, got.get("key"), got.get("secret")))

    def setup_connect(_body: Any) -> Reply:
        return flickr_call(lambda: setupflickr.connect(services))

    def setup_connect_finish(body: Any) -> Reply:
        got = body if isinstance(body, dict) else {}
        return flickr_call(lambda: setupflickr.finish(services, got.get("code"), int(services.clock())))

    def setup_connect_cancel(_body: Any) -> Reply:
        return flickr_call(lambda: setupflickr.cancel(services))

    def setup_library_forget(_body: Any) -> Reply:
        return flickr_call(lambda: setupflickr.forget_library(services))

    def setup_library_retry(_body: Any) -> Reply:
        return flickr_call(lambda: setupflickr.retry_library(services))

    def setup_drive_location(body: Any) -> Reply:
        got = body if isinstance(body, dict) else {}
        return setup_call(lambda: setuptab.set_drive_location(
            services, got.get("location"), got.get("create") is True, int(services.clock())))

    def setup_drive_offline(body: Any) -> Reply:
        got = body if isinstance(body, dict) else {}
        return setup_call(lambda: setuptab.set_offline(services, got.get("on"), int(services.clock())))

    def setup_drive_test(_body: Any) -> Reply:
        return setup_call(lambda: setuptab.drive_test(services, int(services.clock())))

    def setup_restore(body: Any) -> Reply:
        got = body if isinstance(body, dict) else {}
        return setup_call(lambda: setuptab.restore_computer(services, got.get("computer"), int(services.clock())))

    def setup_start(_body: Any) -> Reply:
        # nothing is taken from the request
        return setup_call(lambda: setuptab.start_uploading(services, int(services.clock())))

    def setup_heic_install(_body: Any) -> Reply:
        # Nothing is taken from the request: the install is always the same two commands (safety rule 7).
        return 200, {"ok": True, "started": setuptab.heic_install(services)}

    def setup_heic_status(query: Dict[str, str]) -> Reply:
        return 200, setuptab.heic_status(services, _query_int(query, "since") or 0)

    def setup_ffmpeg_download(_body: Any) -> Reply:
        # Nothing is taken from the request: the download is always the one pinned build (safety rule 7).
        return 200, {"ok": True, "started": setuptab.ffmpeg_download(services)}

    def setup_ffmpeg_status(query: Dict[str, str]) -> Reply:
        return 200, setuptab.ffmpeg_status(services, _query_int(query, "since") or 0)

    def setup_final(_body: Any) -> Reply:
        return 200, setuptab.final_check(services, int(services.clock()))

    def backups_dismiss(body: Any) -> Reply:
        if services.recovery is not None:
            services.recovery.dismiss()
        return 200, {"ok": True}

    def folder_action(fn: Any) -> Any:
        def run(body: Any) -> Reply:
            fid = _int(body.get("id")) if isinstance(body, dict) else None
            if fid is None:
                return 400, {"error": "Not a folder"}
            return 200, {"ok": bool(fn(fid) is not False)}
        return run

    dash.get("/api/skipped", skipped)
    dash.get("/api/skipped.csv", skipped_csv)
    dash.get("/api/backups", backups_page)
    dash.post("/api/backups/now", backups_now)
    dash.post("/api/backups/settings", backups_settings)
    dash.post("/api/backups/space-check", backups_space)
    dash.post("/api/backups/open-folder", backups_open)
    dash.post("/api/backups/restore", backups_restore)
    dash.post("/api/backups/dismiss-recovery", backups_dismiss)
    dash.get("/api/settings", settings_page)

    def pairing_page(query: Dict[str, str]) -> Reply:
        return 200, settingstab.pairing(services)

    def pairing_answer(body: Any) -> Reply:
        pid = body.get("id") if isinstance(body, dict) else None
        choice = body.get("answer") if isinstance(body, dict) else None
        if not isinstance(pid, str) or choice not in ("allow", "check", "deny"):
            return 400, {"error": "Say which request, and whether to allow, check or deny"}
        try:
            done = services.local_api.answer(pid, choice)
        except ApiError as exc:  # for example: 20 apps are already paired
            return 409, {"error": exc.message}
        if not done:
            return 409, {"error": "That request has already been answered or has expired. The app can ask again."}
        return 200, {"ok": True}

    def pairing_revoke(body: Any) -> Reply:
        app = body.get("app") if isinstance(body, dict) else None
        if not isinstance(app, str) or not services.local_api.revoke(app):
            return 409, {"error": "That app isn't paired any more."}
        return 200, {"ok": True}

    dash.get("/api/settings/pairing", pairing_page)
    dash.post("/api/settings/pairing/answer", pairing_answer)
    dash.post("/api/settings/pairing/revoke", pairing_revoke)
    dash.get("/api/setup", setup_page)
    dash.post("/api/setup/path", setup_path)
    dash.post("/api/setup/start", setup_start)
    dash.post("/api/setup/restore", setup_restore)
    dash.post("/api/setup/key", setup_key)
    dash.post("/api/setup/connect", setup_connect)
    dash.post("/api/setup/connect/finish", setup_connect_finish)
    dash.post("/api/setup/connect/cancel", setup_connect_cancel)
    dash.post("/api/setup/library/retry", setup_library_retry)
    dash.post("/api/setup/library/forget", setup_library_forget)
    dash.post("/api/setup/drive/location", setup_drive_location)
    dash.post("/api/setup/drive/offline", setup_drive_offline)
    dash.post("/api/setup/drive/test", setup_drive_test)
    dash.post("/api/setup/heic-install", setup_heic_install)
    dash.get("/api/setup/heic", setup_heic_status)
    dash.post("/api/setup/ffmpeg-download", setup_ffmpeg_download)
    dash.get("/api/setup/ffmpeg", setup_ffmpeg_status)
    dash.post("/api/setup/final-check", setup_final)
    dash.post("/api/restart", end_app("restart"))
    dash.post("/api/identity", identity_answer)
    dash.post("/api/quit", end_app("quit"))
    dash.post("/api/settings/save", settings_save)
    dash.post("/api/settings/disconnect", settings_disconnect)
    dash.post("/api/settings/fix-startup", settings_fix_startup)
    dash.post("/api/settings/forget-computer", settings_computer(True))
    dash.post("/api/settings/restore-computer", settings_computer(False))
    dash.post("/api/settings/make-package", settings_make_package)
    dash.post("/api/settings/remove-package", settings_remove_package)
    dash.get("/api/review", review_page)
    dash.get("/api/review/preview", review_preview)
    dash.get("/api/review/full", review_full)
    dash.post("/api/skipped/upload", skipped_upload)
    dash.post("/api/review/same", review_one(True))
    dash.post("/api/review/upload", review_one(False))
    dash.post("/api/review/same-all", review_all(True))
    dash.post("/api/review/upload-all", review_all(False))
    dash.post("/api/problems/interrupted", interrupted)
    dash.post("/api/pause", pause)
    dash.post("/api/scan-now", scan_now)
    dash.post("/api/retry", retry)
    dash.post("/api/folders/add", add_folder)
    dash.post("/api/folders/browse", browse)
    dash.post("/api/drives/add", drive_action(True))
    dash.post("/api/drives/dismiss", drive_action(False))
    dash.post("/api/folders/picker-check", picker_check)
    dash.post("/api/folders/remove", folder_action(services.remove_folder))
    dash.post("/api/folders/rescan", folder_action(services.rescan_folder))
    dash.post("/api/folders/full-rescan", folder_action(services.full_rescan_folder))

    def requests_cancel(body: Any) -> Reply:
        rid = _int(body.get("id")) if isinstance(body, dict) else None
        if rid is None:
            return 400, {"error": "Not a request"}
        return 200, {"ok": True, "cancelled": services.local_api.requests.cancel_request(rid)}

    dash.post("/api/requests/cancel", requests_cancel)
    dash.post("/api/folders/tags", folder_tags)
    dash.post("/api/folders/tags-seen", folder_action(services.dismiss_folder_tags_news))
    dash.post("/api/folders/moved-seen", folder_action(services.dismiss_folder_moved))
