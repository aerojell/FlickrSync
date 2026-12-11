"""flickrsync.shared: heartbeats, claims and shared settings between simulated computers."""
import json
import hashlib
import tempfile
import unittest
from pathlib import Path

from cedarwoodcommon import files as F
from flickrcommon import exchange
from flickrsync import budget as B
from flickrsync import shared as S
from flickrsync.db import DECISION, PEER, REASON, STATUS, Database
from flickrsync.config import Settings

NOW = 1_800_000_000
DAY = 86400


class TmpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.shared = self.dir / "FlickrSync" / "shared"

    def tearDown(self):
        self._tmp.cleanup()

    def hb(self, cid, machine=None, version="0.1.0"):
        return S.Heartbeats(self.shared, cid, machine or f"m-{cid}", version)


class HeartbeatWriteTest(TmpTest):
    def write(self, h, now, **kw):
        args = dict(name="PC", status="running", key_fp="abcd1234", calls_hour=0, busy=True, allowance=1000)
        args.update(kw)
        return h.write(now, **args)

    def test_written_file_is_a_valid_contract_heartbeat_with_extras(self):
        h = self.hb("aaaaaa")
        self.assertTrue(self.write(h, NOW, calls_hour=123, allowance=1234, finish_t=NOW + 5000))
        rec, status = F.read_json(exchange.heartbeat_file(self.shared, "aaaaaa"))
        self.assertEqual(status, F.JSON_OK)
        hb = exchange.parse_heartbeat(rec)
        self.assertEqual((hb.id, hb.name, hb.status, hb.last_seen_t), ("aaaaaa", "PC", "running", NOW))
        self.assertEqual((rec["calls_hour"], rec["allowance"], rec["busy"], rec["key_fp"], rec["machine"]),
                         (130, 1230, True, "abcd1234", "m-aaaaaa"))  # rounded: up for calls, down for the allowance
        self.assertEqual(rec["finish_t"] % 600, 0)

    def test_unchanged_heartbeat_is_rewritten_only_every_four_minutes(self):
        h = self.hb("aaaaaa")
        self.assertTrue(self.write(h, NOW))
        self.assertFalse(self.write(h, NOW + 100))
        self.assertFalse(self.write(h, NOW + 239))
        self.assertTrue(self.write(h, NOW + 240))

    def test_a_change_is_written_at_once_but_not_more_than_once_a_minute(self):
        h = self.hb("aaaaaa")
        self.assertTrue(self.write(h, NOW))
        self.assertFalse(self.write(h, NOW + 20, status="idle"))  # changed, but too soon
        self.assertTrue(self.write(h, NOW + 61, status="idle"))
        self.assertFalse(self.write(h, NOW + 62, status="idle"))

    def test_small_changes_in_calls_do_not_rewrite_the_file(self):
        h = self.hb("aaaaaa")
        self.assertTrue(self.write(h, NOW, calls_hour=101))
        self.assertFalse(self.write(h, NOW + 100, calls_hour=105))  # both round to 110

    def test_force(self):
        h = self.hb("aaaaaa")
        self.write(h, NOW)
        self.assertTrue(self.write(h, NOW + 1, force=True))

    def test_unwritable_folder_raises_oserror(self):
        blocker = self.dir / "FlickrSync"
        blocker.write_text("a file where the folder should be")
        with self.assertRaises(OSError):
            self.write(self.hb("aaaaaa"), NOW)

    def test_bad_id_refused(self):
        with self.assertRaises(ValueError):
            S.Heartbeats(self.shared, "../x", "m", "1")


class HeartbeatReadTest(TmpTest):
    def two(self, **kw):
        a, b = self.hb("aaaaaa"), self.hb("bbbbbb")
        a.write(NOW, "A", "running", "key1", 400, True, 1250)
        b.write(NOW - 100, "B", "idle", kw.get("b_key", "key1"), 20, False, 200)
        return a, b

    def test_reads_everyone_and_feeds_the_budget(self):
        a, _b = self.two()
        peers, found = a.read(NOW, "key1", "A")
        self.assertEqual(sorted(p.id for p in peers), ["aaaaaa", "bbbbbb"])
        others = [p.budget_peer() for p in peers]
        self.assertEqual(B.my_allowance("aaaaaa", 400, others, True, NOW), 2300)
        self.assertFalse(found.clone)
        self.assertEqual(found.key_mismatch, [])
        self.assertEqual(found.duplicate_names, [])

    def test_different_api_key_is_flagged(self):
        a, _ = self.two(b_key="other")
        _peers, found = a.read(NOW, "key1", "A")
        self.assertEqual(found.key_mismatch, ["bbbbbb"])

    def test_an_offline_computer_is_not_checked_for_its_key(self):
        a, _ = self.two(b_key="other")
        _peers, found = a.read(NOW + 3000, "key1", "A")
        self.assertEqual(found.key_mismatch, [])

    def test_clone_is_detected_when_our_file_has_another_machines_fingerprint(self):
        a = self.hb("aaaaaa", machine="machine-1")
        a.write(NOW, "A", "running", None, 0, False, 0)
        clone = self.hb("aaaaaa", machine="machine-2")  # a copied data folder: same ID, other machine
        clone.write(NOW + 5, "A", "running", None, 0, False, 0)
        _p, found = a.read(NOW + 10)
        self.assertTrue(found.clone)
        _p, found = clone.read(NOW + 10)
        self.assertFalse(found.clone)  # the file carries its own fingerprint now; the other will see it next

    def test_duplicate_display_names(self):
        a, b = self.hb("aaaaaa"), self.hb("bbbbbb")
        a.write(NOW, "Laptop", "idle", None, 0, False, 0)
        b.write(NOW, "laptop", "idle", None, 0, False, 0)
        _p, found = a.read(NOW)
        self.assertEqual(found.duplicate_names, ["aaaaaa", "bbbbbb"])

    def test_unusable_files_are_reported_not_fatal(self):
        a, _ = self.two()
        d = self.shared / "computers"
        (d / "cccccc.json").write_text("{not json")
        (d / "dddddd.json").write_text(json.dumps({"v": 1, "id": "eeeeee", "name": "x", "last_seen_t": 1,
                                                  "status": "idle", "app_version": "1"}))
        (d / "ffffff [Conflict].json").write_text("{}")
        (d / "gggggg.json").write_text(json.dumps({"v": 9, "id": "gggggg"}))
        peers, found = a.read(NOW)
        self.assertEqual(len(peers), 2)
        self.assertEqual(dict(found.unreadable), {"cccccc.json": "invalid", "dddddd.json": "mismatch",
                                                  "gggggg.json": "newer"})

    def test_missing_folder_is_just_empty(self):
        peers, found = self.hb("aaaaaa").read(NOW)
        self.assertEqual((peers, found.clone), ([], False))

    def test_crowded(self):
        for i in range(12):
            self.hb(f"c{i:05d}").write(NOW, f"PC{i}", "running", None, 0, True, 0)
        _p, found = self.hb("c00000").read(NOW)
        self.assertTrue(found.crowded)


class ClaimsTest(TmpTest):
    def claims(self, cid):
        return S.Claims(self.shared, cid)

    def key(self, n):
        return F.sha1_to_hex(bytes([n]) * 20)

    def test_claim_lines_are_in_one_file_per_day_and_valid_jsonl(self):
        c = self.claims("aaaaaa")
        c.claim([self.key(1), self.key(2)], NOW)
        files_ = list((self.shared / "claims" / "aaaaaa").iterdir())
        self.assertEqual(len(files_), 1)
        self.assertRegex(files_[0].name, r"^\d{4}-\d{2}-\d{2}\.jsonl$")
        recs = F.JsonlCursor().read_all(files_[0])
        self.assertEqual([r["key"] for r in recs], [self.key(1), self.key(2)])
        self.assertTrue(all(r["v"] == 1 and r["computer"] == "aaaaaa" and r["t"] == NOW for r in recs))

    def test_bad_keys_are_refused(self):
        with self.assertRaises(ValueError):
            self.claims("aaaaaa").claim(["../../x"], NOW)

    def test_uncontested_claim_is_won(self):
        a = self.claims("aaaaaa")
        a.claim([self.key(1)], NOW)
        self.assertEqual(a.resolve({self.key(1): NOW}), {self.key(1): None})

    def test_earliest_claim_wins_and_every_computer_agrees(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        a.claim([self.key(1)], NOW + 30)
        b.claim([self.key(1)], NOW)
        self.assertEqual(a.resolve({self.key(1): NOW + 30}), {self.key(1): "bbbbbb"})
        self.assertEqual(b.resolve({self.key(1): NOW}), {self.key(1): None})

    def test_a_tie_goes_to_the_smaller_computer_id(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        a.claim([self.key(1)], NOW)
        b.claim([self.key(1)], NOW)
        self.assertEqual(a.resolve({self.key(1): NOW}), {self.key(1): None})
        self.assertEqual(b.resolve({self.key(1): NOW}), {self.key(1): "aaaaaa"})

    def test_many_computers_resolve_to_one_winner(self):
        ids = [f"c{i:05d}" for i in range(7)]
        times = {cid: NOW + (i * 37) % 11 for i, cid in enumerate(ids)}
        for cid in ids:
            self.claims(cid).claim([self.key(9)], times[cid])
        winners = {cid: self.claims(cid).resolve({self.key(9): times[cid]})[self.key(9)] for cid in ids}
        self.assertEqual(sum(1 for w in winners.values() if w is None), 1)
        champion = min(ids, key=lambda c: (times[c], c))
        self.assertEqual(winners[champion], None)
        self.assertTrue(all(w == champion for c, w in winners.items() if c != champion))

    def test_other_keys_do_not_matter(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        b.claim([self.key(5)], NOW - 100)
        a.claim([self.key(1)], NOW)
        self.assertEqual(a.resolve({self.key(1): NOW}), {self.key(1): None})

    def test_a_claim_across_midnight_is_found_in_the_next_days_file(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        t = (NOW // DAY + 1) * DAY - 5  # five seconds before midnight UTC
        b.claim([self.key(1)], t)
        a.claim([self.key(1)], t + 20)  # after midnight: a different file
        self.assertEqual(a.resolve({self.key(1): t + 20}), {self.key(1): "bbbbbb"})

    def test_damaged_and_forged_lines_are_ignored(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        a.claim([self.key(1)], NOW)
        b.claim([self.key(2)], NOW)
        day = S._day(NOW)
        p = self.shared / "claims" / "bbbbbb" / f"{day}.jsonl"
        with open(p, "ab") as f:
            f.write(b"garbage\n")
            f.write(json.dumps({"v": 1, "t": NOW - 50, "computer": "cccccc", "key": self.key(1)}).encode() + b"\n")  # wrong writer
            f.write(json.dumps({"v": 1, "t": "x", "computer": "bbbbbb", "key": self.key(1)}).encode() + b"\n")
            f.write(json.dumps({"v": 1, "t": NOW - 50, "computer": "bbbbbb", "key": self.key(1)}).encode())  # unfinished line
        self.assertEqual(a.resolve({self.key(1): NOW}), {self.key(1): None})

    def test_missing_claims_folder(self):
        self.assertEqual(self.claims("aaaaaa").resolve({self.key(1): NOW}), {self.key(1): None})
        self.assertEqual(self.claims("aaaaaa").resolve({}), {})

    def test_a_claim_more_than_six_hours_older_is_ignored(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        b.claim([self.key(1)], NOW)  # then b went away
        a.claim([self.key(1)], NOW + 6 * 3600 + 1)
        self.assertEqual(a.resolve({self.key(1): NOW + 6 * 3600 + 1}), {self.key(1): None})
        a.claim([self.key(2)], NOW + 6 * 3600)
        b.claim([self.key(2)], NOW)
        self.assertEqual(a.resolve({self.key(2): NOW + 6 * 3600}), {self.key(2): "bbbbbb"})  # exactly 6 h still blocks

    def test_the_weekly_reread_token(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        b.claim([S.CATALOG_REREAD], NOW)
        a.claim([S.CATALOG_REREAD], NOW + 1)
        self.assertEqual(a.resolve({S.CATALOG_REREAD: NOW + 1}), {S.CATALOG_REREAD: "bbbbbb"})

    def test_clean_removes_only_own_old_files(self):
        a, b = self.claims("aaaaaa"), self.claims("bbbbbb")
        for days_ago in (0, 1, 2, 3, 10):
            a.claim([self.key(1)], NOW - days_ago * DAY)
            b.claim([self.key(1)], NOW - days_ago * DAY)
        (self.shared / "claims" / "aaaaaa" / "notes.txt").write_text("keep")
        self.assertEqual(a.clean(NOW), 2)  # 3 and 10 days old
        self.assertEqual(len(list((self.shared / "claims" / "aaaaaa").iterdir())), 4)  # three days + notes.txt
        self.assertEqual(len(list((self.shared / "claims" / "bbbbbb").iterdir())), 5)

    def test_resolution_keeps_memory_to_the_asked_keys(self):
        # 3,000 claims by another computer; we ask about 2. Only those two are tracked.
        b = self.claims("bbbbbb")
        b.claim([f"{i:040x}" for i in range(3000)], NOW)
        a = self.claims("aaaaaa")
        got = a.resolve({f"{1:040x}": NOW + 5, f"{99999:040x}": NOW + 5})
        self.assertEqual(got, {f"{1:040x}": "bbbbbb", f"{99999:040x}": None})


class SettingsSyncTest(TmpTest):
    def settings(self, cid):
        d = self.dir / f"data-{cid}"
        d.mkdir(exist_ok=True)
        return Settings(d, cid)

    def test_newest_change_wins_on_every_computer(self):
        sa, sb = self.settings("aaaaaa"), self.settings("bbbbbb")
        ya, yb = S.SettingsSync(self.shared, "aaaaaa"), S.SettingsSync(self.shared, "bbbbbb")
        sa.set("privacy", "public", NOW)
        sb.set("privacy", "friends", NOW + 10)
        sb.set("claim_wait_min", 20, NOW - 10)
        ya.publish(sa)
        yb.publish(sb)
        self.assertEqual(ya.adopt(sa), [("claim_wait_min", "bbbbbb"), ("privacy", "bbbbbb")])
        self.assertEqual(yb.adopt(sb), [])  # ours is already the newest
        for s in (sa, sb):
            self.assertEqual((s.get("privacy"), s.get("claim_wait_min")), ("friends", 20))

    def test_a_change_passes_on_through_a_third_computer(self):
        sa, sb, sc = (self.settings(c) for c in ("aaaaaa", "bbbbbb", "cccccc"))
        ya, yb, yc = (S.SettingsSync(self.shared, c) for c in ("aaaaaa", "bbbbbb", "cccccc"))
        sa.set("upload_order", "newest", NOW)
        ya.publish(sa)
        yb.adopt(sb)
        yb.publish(sb)
        (self.shared / "settings" / "aaaaaa.json").unlink()  # the original is gone; the copy carries it
        self.assertEqual(yc.adopt(sc), [("upload_order", "aaaaaa")])
        self.assertEqual(sc.get("upload_order"), "newest")

    def test_publish_writes_only_when_changed(self):
        sa = self.settings("aaaaaa")
        ya = S.SettingsSync(self.shared, "aaaaaa")
        self.assertTrue(ya.publish(sa))  # the first copy
        self.assertFalse(ya.publish(sa))
        sa.set("privacy", "public", NOW)
        self.assertTrue(ya.publish(sa))

    def test_this_computer_settings_are_never_shared(self):
        sa = self.settings("aaaaaa")
        sa.set("speed_cap_kbs", 500, NOW)
        sa.set("drive_location", "G:/My Drive", NOW)
        S.SettingsSync(self.shared, "aaaaaa").publish(sa)
        text = (self.shared / "settings" / "aaaaaa.json").read_text()
        self.assertNotIn("speed_cap", text)
        self.assertNotIn("G:", text)

    def test_bad_files_and_values_are_ignored(self):
        sa = self.settings("aaaaaa")
        d = self.shared / "settings"
        d.mkdir(parents=True)
        (d / "bbbbbb.json").write_text("{broken")
        (d / "cccccc.json").write_text(json.dumps({"v": 1, "computer": "dddddd", "shared": {
            "privacy": {"value": "public", "t": NOW, "by": "dddddd"}}}))  # file name and writer disagree
        (d / "eeeeee.json").write_text(json.dumps({"v": 1, "computer": "eeeeee", "shared": {
            "privacy": {"value": "nobody", "t": NOW, "by": "eeeeee"},  # not a valid value
            "future_setting": {"value": 1, "t": NOW, "by": "eeeeee"},  # unknown here
            "upload_order": "newest"}}))  # not the record shape
        self.assertEqual(S.SettingsSync(self.shared, "aaaaaa").adopt(sa), [])
        self.assertEqual(sa.get("privacy"), "private")


class PeerLedgerTest(TmpTest):
    def setUp(self):
        super().setUp()
        self.db = Database(self.dir / "data")
        self.pl = S.PeerLedger(self.db, self.shared, "aaaaaa")

    def tearDown(self):
        self.db.close()  # before the folder goes: Windows won't delete an open database
        super().tearDown()

    def line(self, computer, e, n, t=NOW, fid=None, **kw):
        extra = {"id": fid} if e in ("done", "match") else {}
        if e == "match":
            extra["how"] = "exact"
        if e == "fail":
            extra["err"] = "boom"
        extra.update(kw)
        return exchange.LedgerLine(t, e, bytes([n]) * 20, computer, "photo", 100, "r", "v", f"p{n}.jpg", **extra)

    def write(self, computer, *lines):
        exchange.LedgerWriter(self.shared, computer).append(lines)

    def test_finished_upload_is_found_by_fingerprint(self):
        self.write("bbbbbb", self.line("bbbbbb", "start", 1), self.line("bbbbbb", "done", 1, fid=777))
        self.assertEqual(self.pl.poll(NOW), 2)
        self.assertEqual(self.pl.lookup(bytes([1]) * 20), (PEER.DONE, 777, "bbbbbb"))
        self.assertIsNone(self.pl.lookup(bytes([2]) * 20))

    def test_a_started_upload_only_holds_the_file(self):
        self.write("bbbbbb", self.line("bbbbbb", "start", 1))
        self.pl.poll(NOW)
        local = type("L", (), {"sha1": bytes([1]) * 20})()
        started = self.pl.lookup(local.sha1)
        self.assertEqual(self.pl.check(local, NOW), (REASON.CLAIMED_BY_OTHER, "bbbbbb", None))
        self.assertIsNotNone(started)
        self.assertIsNone(self.pl.check(local, NOW + 2 * DAY))  # over 24 hours, and no claim: free again
        self.assertIsNone(self.pl.check(type("L", (), {"sha1": None})(), NOW))

    def test_a_failed_upload_is_forgotten(self):
        self.write("bbbbbb", self.line("bbbbbb", "start", 1), self.line("bbbbbb", "fail", 1))
        self.pl.poll(NOW)
        self.assertIsNone(self.pl.lookup(bytes([1]) * 20))

    def test_confirmed_matches_are_kept_and_win_over_uploads(self):
        self.write("bbbbbb", self.line("bbbbbb", "done", 1, fid=5), self.line("bbbbbb", "match", 1, fid=6))
        self.write("cccccc", self.line("cccccc", "start", 1), self.line("cccccc", "match", 2, fid=9))
        self.pl.poll(NOW)
        self.assertEqual(self.pl.lookup(bytes([1]) * 20), (PEER.MATCH, 6, "bbbbbb"))  # a start never downgrades
        self.assertEqual(self.pl.lookup(bytes([2]) * 20)[:2], (PEER.MATCH, 9))
        self.assertEqual(self.pl.prune(NOW + 400 * DAY), 0)  # matches are never pruned by age

    def test_own_lines_are_never_copied_in(self):
        self.write("aaaaaa", self.line("aaaaaa", "done", 1, fid=5))
        self.assertEqual(self.pl.poll(NOW), 0)
        self.assertIsNone(self.pl.lookup(bytes([1]) * 20))

    def test_only_new_lines_are_read_and_positions_survive_a_restart(self):
        self.write("bbbbbb", self.line("bbbbbb", "done", 1, fid=5))
        self.assertEqual(self.pl.poll(NOW), 1)
        self.assertEqual(self.pl.poll(NOW), 0)
        self.write("bbbbbb", self.line("bbbbbb", "done", 2, fid=6))
        again = S.PeerLedger(self.db, self.shared, "aaaaaa")  # a fresh object, the same database
        self.assertEqual(again.poll(NOW), 1)
        self.assertEqual(again.lookup(bytes([2]) * 20)[1], 6)

    def test_catching_up_in_chunks(self):
        self.write("bbbbbb", *[self.line("bbbbbb", "done", i, fid=100 + i) for i in range(1, 8)])
        self.assertEqual([self.pl.poll(NOW, limit=3) for _ in range(4)], [3, 3, 1, 0])
        self.assertEqual(self.pl.lookup(bytes([7]) * 20)[1], 107)

    def test_old_lines_are_not_copied_in_and_old_rows_are_pruned(self):
        old = NOW - 31 * DAY
        self.write("bbbbbb", self.line("bbbbbb", "done", 1, t=old, fid=1), self.line("bbbbbb", "start", 2, t=NOW - 3 * DAY),
                   self.line("bbbbbb", "done", 3, t=NOW - 10 * DAY, fid=3), self.line("bbbbbb", "start", 4, t=NOW - DAY))
        self.pl.poll(NOW)
        self.assertIsNone(self.pl.lookup(bytes([1]) * 20))
        self.assertIsNone(self.pl.lookup(bytes([2]) * 20))
        self.assertIsNotNone(self.pl.lookup(bytes([3]) * 20))
        self.assertIsNotNone(self.pl.lookup(bytes([4]) * 20))
        self.assertEqual(self.pl.prune(NOW + 2 * DAY), 1)  # the day-old start is now over 2 days old
        self.assertEqual(self.pl.prune(NOW + 25 * DAY), 1)  # the 10-day-old finish is now over 30 days old
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM peer_ledger").fetchone()[0], 0)

    def test_a_line_under_the_wrong_computer_is_refused(self):
        exchange.LedgerWriter(self.shared, "bbbbbb").append([self.line("bbbbbb", "done", 1, fid=1)])
        folder = exchange.ledger_folder(self.shared, "bbbbbb")
        F.append_jsonl(next(folder.iterdir()), [self.line("cccccc", "done", 2, fid=2).to_json()])
        self.pl.poll(NOW)
        self.assertIsNotNone(self.pl.lookup(bytes([1]) * 20))
        self.assertIsNone(self.pl.lookup(bytes([2]) * 20))

    def test_the_lookup_uses_the_primary_key(self):
        plan = [r[3] for r in self.db.con.execute(
            "EXPLAIN QUERY PLAN SELECT e, flickr_id, computer FROM peer_ledger WHERE sha1 = x'00'")]
        self.assertTrue(any("SEARCH" in s and "PRIMARY KEY" in s for s in plan), plan)


class DecisionsTest(TmpTest):
    def setUp(self):
        super().setUp()
        self.db = Database(self.dir / "data")
        self.a = S.Decisions(self.db, self.shared, "aaaaaa")
        self.db2 = Database(self.dir / "data2")
        self.b = S.Decisions(self.db2, self.shared, "bbbbbb")

    def tearDown(self):
        self.db.close()
        self.db2.close()
        super().tearDown()

    def sha(self, n):
        return bytes([n]) * 20

    def test_a_decision_reaches_the_other_computer(self):
        self.a.record(self.sha(1), DECISION.SAME, 777, NOW)
        self.a.record(self.sha(2), DECISION.UPLOAD, None, NOW)
        self.a.record(self.sha(3), DECISION.UPLOAD_AGAIN, 555, NOW)
        self.assertEqual(self.b.poll(NOW), 3)
        self.assertEqual(self.b.lookup(self.sha(1)), (DECISION.SAME, 777))
        self.assertEqual(self.b.lookup(self.sha(2)), (DECISION.UPLOAD, None))
        self.assertEqual(self.b.lookup(self.sha(3)), (DECISION.UPLOAD_AGAIN, 555))
        self.assertIsNone(self.b.lookup(self.sha(4)))
        self.assertEqual(self.a.lookup(self.sha(1)), (DECISION.SAME, 777))  # remembered here too
        self.assertEqual(self.b.poll(NOW), 0)

    def test_the_lines_written_are_valid_contract_decisions(self):
        self.a.record(self.sha(1), DECISION.SAME, 777, NOW)
        recs = F.JsonlCursor().read_all(exchange.decisions_file(self.shared, "aaaaaa"))
        self.assertEqual([exchange.parse_decision(r).e for r in recs], ["same"])

    def test_the_newest_decision_wins_on_every_computer(self):
        self.a.record(self.sha(1), DECISION.SAME, 777, NOW)
        self.b.record(self.sha(1), DECISION.UPLOAD, None, NOW + 60)
        self.a.poll(NOW)
        self.b.poll(NOW)
        self.assertEqual(self.a.lookup(self.sha(1)), (DECISION.UPLOAD, None))
        self.assertEqual(self.b.lookup(self.sha(1)), (DECISION.UPLOAD, None))

    def test_a_tie_goes_to_the_larger_computer_id(self):
        self.a.record(self.sha(1), DECISION.SAME, 777, NOW)
        self.b.record(self.sha(1), DECISION.UPLOAD, None, NOW)
        self.a.poll(NOW)
        self.b.poll(NOW)
        self.assertEqual(self.a.lookup(self.sha(1))[0], DECISION.UPLOAD)
        self.assertEqual(self.b.lookup(self.sha(1))[0], DECISION.UPLOAD)

    def test_a_decision_needs_its_flickr_id(self):
        with self.assertRaises(ValueError):
            self.a.record(self.sha(1), DECISION.SAME, None, NOW)

    def test_forgetting_a_computer(self):
        self.a.forget("cccccc", NOW)
        self.assertEqual(self.a.forgotten(), {"cccccc"})
        self.b.poll(NOW)
        self.assertEqual(self.b.forgotten(), {"cccccc"})
        with self.assertRaises(ValueError):
            self.a.forget("aaaaaa", NOW)  # not itself

    def test_forged_lines_are_ignored(self):
        self.a.record(self.sha(1), DECISION.SAME, 777, NOW)
        path = exchange.decisions_file(self.shared, "aaaaaa")
        F.append_jsonl(path, [{"v": 1, "t": NOW + 5, "e": "upload", "computer": "cccccc", "sha1": "02" * 20}])
        self.b.poll(NOW)
        self.assertIsNone(self.b.lookup(self.sha(2)))

    def test_decisions_apply_to_files_already_waiting(self):
        from flickrsync import catalog as K
        from flickrsync import matcher as M
        con = self.db2.con
        con.execute("INSERT INTO folders (id, path, mode, added_t) VALUES (1, 'x', 0, 1)")
        con.execute("INSERT INTO dirs (id, folder_id, path) VALUES (1, 1, '')")
        names = [("review.jpg", STATUS.REVIEW, None, 1), ("deleted.jpg", STATUS.SKIPPED, REASON.DELETED, 2),
                 ("queued.jpg", STATUS.QUEUED, None, 1), ("other.jpg", STATUS.REVIEW, None, 9)]
        for i, (name, status, reason, n) in enumerate(names, 1):
            con.execute("INSERT INTO files (id, dir_id, name, size, mtime, status, status_t, reason, sha1) "
                        "VALUES (?,1,?,1,1,?,1,?,?)", (i, name, status, reason, self.sha(n)))
        matcher = M.Matcher(self.db2, K.Catalog(self.db2))
        self.a.record(self.sha(1), DECISION.SAME, 777, NOW)
        self.a.record(self.sha(2), DECISION.UPLOAD_AGAIN, 555, NOW)
        self.b.poll(NOW)
        self.assertEqual(self.b.apply_to_files(matcher, NOW), 2)
        got = {r[0]: tuple(r[1:]) for r in con.execute("SELECT name, status, reason, flickr_id FROM files")}
        self.assertEqual(got["review.jpg"], (STATUS.SKIPPED, REASON.MARKED_SAME, 777))
        self.assertEqual(got["deleted.jpg"], (STATUS.QUEUED, None, None))
        self.assertEqual(got["queued.jpg"], (STATUS.QUEUED, None, None))  # not waiting for a decision: untouched
        self.assertEqual(got["other.jpg"], (STATUS.REVIEW, None, None))
        self.assertEqual(self.b.apply_to_files(matcher, NOW), 0)  # nothing left to do


class SetupEchoTest(TmpTest):
    def peer(self, cid, **kw):
        rec = {"v": 1, "id": cid, "name": cid, "last_seen_t": NOW, "status": "running", "app_version": "0.1.0"}
        rec.update(kw)
        return S.parse_peer(rec)

    def test_a_token_lives_for_an_hour_and_is_withdrawn_on_stop(self):
        e = S.SetupEcho("aaaaaa")
        self.assertEqual(e.heartbeat_fields(NOW), {})
        tok = e.start(NOW)
        self.assertEqual(e.heartbeat_fields(NOW + 10), {"setup_token": tok, "setup_token_t": NOW})
        self.assertEqual(e.heartbeat_fields(NOW + S.ECHO_TTL_S), {})
        self.assertEqual(e.observe([], NOW + S.ECHO_TTL_S), "expired")
        e.start(NOW)
        e.stop()
        self.assertEqual(e.heartbeat_fields(NOW), {})
        self.assertEqual(e.observe([], NOW), "idle")

    def test_it_echoes_only_live_tokens_of_other_computers_and_at_most_five(self):
        e = S.SetupEcho("aaaaaa")
        peers = [self.peer(f"b{i:05}", setup_token=f"{i:016x}", setup_token_t=NOW - 10) for i in range(7)]
        peers += [self.peer("cccccc", setup_token="f" * 16, setup_token_t=NOW - S.ECHO_TTL_S),  # expired
                  self.peer("aaaaaa", setup_token="e" * 16, setup_token_t=NOW)]  # our own
        e.observe(peers, NOW)
        got = e.heartbeat_fields(NOW)["seen_tokens"]
        self.assertEqual(len(got), 5)
        self.assertNotIn("f" * 16, got)
        self.assertNotIn("e" * 16, got)
        e.observe([], NOW + 60)  # the tokens are gone: so is the echo
        self.assertNotIn("seen_tokens", e.heartbeat_fields(NOW + 60))

    def test_seen_once_stays_seen(self):
        e = S.SetupEcho("aaaaaa")
        tok = e.start(NOW)
        self.assertEqual(e.observe([self.peer("bbbbbb")], NOW + 5), "waiting")
        self.assertEqual(e.observe([self.peer("bbbbbb", seen_tokens=[tok])], NOW + 10), "seen")
        self.assertEqual(e.observe([self.peer("bbbbbb")], NOW + 70), "seen")

    def test_bad_token_fields_are_ignored_when_reading(self):
        p = self.peer("bbbbbb", setup_token="not-hex", setup_token_t=NOW, seen_tokens=["zz", 5, "a" * 16])
        self.assertEqual((p.setup_token, p.seen_tokens), (None, ("a" * 16,)))
        self.assertEqual(self.peer("bbbbbb", seen_tokens="nope").seen_tokens, ())

    def test_only_echo_fields_may_be_added_to_a_heartbeat(self):
        h = self.hb("aaaaaa")
        with self.assertRaises(ValueError):
            h.write(NOW, "PC", "running", None, 0, False, 0, extra={"machine": "x"})


if __name__ == "__main__":
    unittest.main()


class MatchLedgerSizeTest(unittest.TestCase):
    """Decision #211: a first run writes one ``match`` line per matched file (up to ~150,000 at today's scale).
    The plan says about 250 bytes a line and ~40 MB; this measures real lines."""

    def test_a_first_run_of_match_lines_stays_inside_the_planned_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            lines = [exchange.LedgerLine(
                NOW + i, "match", hashlib.sha1(str(i).encode()).digest(), "aaaaaa", "photo", 6_100_422 + i,
                "E:\\Photos Archive", "5A1B-3C2D", f"2023/Hawaii/Day {i % 30}/DSC_{7000 + i}.JPG",
                40_112_233_445 + i, "strong") for i in range(3000)]
            exchange.LedgerWriter(folder, "aaaaaa").append(lines)
            size = sum(p.stat().st_size for p in folder.rglob("*.jsonl"))
            per_line = size / len(lines)
            print(f"\nmatch ledger: {per_line:.0f} bytes a line, {per_line * 150_000 / (1 << 20):.0f} MB for 150,000 lines")
            self.assertLess(per_line, 330)
            self.assertLess(per_line * 150_000, 50 * (1 << 20))
