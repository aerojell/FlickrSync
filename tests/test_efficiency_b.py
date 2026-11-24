"""Efficiency batch B (decision #77): the peer_claims table and batched ledger writes."""
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from cedarwoodcommon import files
from flickrsync import db as D
from flickrsync import shared as S
from drivetraffic import DriveTraffic
from test_uploader import NOW, ME, WAIT, ST, UploaderBase

IDS = ["aaaaaa", "bbbbbb", "cccccc", "dddddd"]


class PeerClaimsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.shared = self.dir / "shared"
        self.db = D.Database(self.dir / "data")
        self.addCleanup(self.db.close)

    def pair(self, me="aaaaaa"):
        return S.Claims(self.shared, me), S.Claims(self.shared, me, self.db)

    @staticmethod
    def key(n):
        return files.sha1_to_hex(n.to_bytes(20, "big"))

    def test_the_table_gives_the_same_answers_as_reading_the_files(self):
        rnd = random.Random(7)
        writers = {c: S.Claims(self.shared, c) for c in IDS}
        mine_t = {}
        for n in range(60):
            for c in IDS:
                for _ in range(rnd.choice((0, 1, 1, 2))):  # claimed, and sometimes renewed
                    t = NOW + rnd.randint(-8 * 3600, 3600)
                    writers[c].claim([self.key(n)], t)
        for n in range(60):
            mine_t[self.key(n)] = NOW + rnd.randint(-3600, 3600)
        for me in IDS:  # each computer has its own database
            db = D.Database(self.dir / f"data-{me}")
            self.addCleanup(db.close)
            plain, table = S.Claims(self.shared, me), S.Claims(self.shared, me, db)
            for ignore in ((), ("cccccc",)):
                self.assertEqual(table.resolve(mine_t, ignore), plain.resolve(mine_t, ignore), (me, ignore))
            self.assertEqual(table.resolve(mine_t, ttl=3600), plain.resolve(mine_t, ttl=3600))

    def test_a_renewed_claim_still_counts_after_the_first_line_is_too_old(self):
        S.Claims(self.shared, "bbbbbb").claim([self.key(1)], NOW - 7 * 3600)
        S.Claims(self.shared, "bbbbbb").claim([self.key(1)], NOW - 2 * 3600)  # renewed
        _, table = self.pair("aaaaaa")
        self.assertEqual(table.resolve({self.key(1): NOW}), {self.key(1): "bbbbbb"})

    def test_a_token_claim_and_a_claim_under_the_wrong_computer(self):
        S.Claims(self.shared, "bbbbbb").claim([S.CATALOG_REREAD], NOW - 5)
        folder = self.shared / "claims" / "cccccc"
        files.append_jsonl(folder / "2027-01-15.jsonl", {"v": 1, "t": NOW - 99, "computer": "dddddd", "key": self.key(2)})
        _, table = self.pair("aaaaaa")
        self.assertEqual(table.resolve({S.CATALOG_REREAD: NOW, self.key(2): NOW}),
                         {S.CATALOG_REREAD: "bbbbbb", self.key(2): None})

    def test_unchanged_files_are_not_opened_and_new_lines_are_picked_up(self):
        other = S.Claims(self.shared, "bbbbbb")
        other.claim([self.key(1)], NOW - 10)
        _, table = self.pair()
        self.assertEqual(table.resolve({self.key(1): NOW}), {self.key(1): "bbbbbb"})
        opened = []
        real = files.iter_jsonl
        with mock.patch("cedarwoodcommon.files.iter_jsonl", lambda p, *a, **k: (opened.append(p), real(p, *a, **k))[1]):
            self.assertEqual(table.resolve({self.key(1): NOW}), {self.key(1): "bbbbbb"})
            self.assertEqual(opened, [])
            other.claim([self.key(2)], NOW - 10)
            self.assertEqual(table.resolve({self.key(2): NOW}), {self.key(2): "bbbbbb"})
            self.assertEqual(len(opened), 1)
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM peer_claims").fetchone()[0], 2)

    def test_positions_of_deleted_claim_files_are_dropped(self):
        other = S.Claims(self.shared, "bbbbbb")
        other.claim([self.key(1)], NOW - 10)
        _, table = self.pair()
        table.resolve({self.key(1): NOW})
        self.assertEqual(len(self.db.get_state(S.PEER_CLAIM_POSITIONS_KEY)) > 2, True)
        for p in files.list_files(other.folder("bbbbbb"), (".jsonl",)):
            p.unlink()
        table.resolve({self.key(1): NOW})
        self.assertEqual(self.db.get_state(S.PEER_CLAIM_POSITIONS_KEY), "{}")

    def test_rows_are_dropped_after_24_hours_but_every_line_is_stored_first(self):
        other = S.Claims(self.shared, "bbbbbb")
        other.claim([self.key(1)], NOW - 25 * 3600)
        other.claim([self.key(2)], NOW - 3600)
        _, table = self.pair()
        table.resolve({self.key(3): NOW})
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM peer_claims").fetchone()[0], 2)
        self.assertEqual(table.prune(NOW), 1)
        self.assertEqual([bytes(r[0]) for r in self.db.con.execute("SELECT key FROM peer_claims")], [(2).to_bytes(20, "big")])

    def test_a_key_that_only_becomes_ready_later_still_sees_an_old_peer_line(self):
        """The first settle asks about a young claim; the peer line an older claim needs is stored all the same."""
        S.Claims(self.shared, "bbbbbb").claim([self.key(1)], NOW - 30 * 3600)
        _, table = self.pair("aaaaaa")
        table.resolve({self.key(9): NOW})  # reads the file; the line is 30 hours old
        self.assertEqual(table.prune(NOW, oldest_own=NOW - 24 * 3600), 0)  # an old claim of ours is waiting
        self.assertEqual(table.resolve({self.key(1): NOW - 24 * 3600}), {self.key(1): "bbbbbb"})

    def test_a_claim_held_for_a_long_pause_still_sees_the_older_peer_lines(self):
        """We claimed 20 hours ago and slept; a peer claimed 25 hours ago and renewed 3 hours ago."""
        peer = S.Claims(self.shared, "bbbbbb")
        peer.claim([self.key(1)], NOW - 25 * 3600)
        _, table = self.pair("aaaaaa")
        mine = {self.key(1): NOW - 20 * 3600}
        table.resolve(mine)
        self.assertEqual(table.prune(NOW, oldest_own=NOW - 20 * 3600), 0)  # kept: it can still decide ours
        self.assertEqual(table.resolve(mine), {self.key(1): "bbbbbb"})
        self.assertEqual(table.prune(NOW), 1)  # nothing of ours is waiting any more: dropped

    def test_the_table_stays_equal_to_the_files_through_appends_prunes_and_time(self):
        rnd = random.Random(11)
        writers = {c: S.Claims(self.shared, c) for c in IDS}
        db = D.Database(self.dir / "data-me")
        self.addCleanup(db.close)
        plain, table = S.Claims(self.shared, "aaaaaa"), S.Claims(self.shared, "aaaaaa", db)
        keys = [self.key(n) for n in range(40)]
        mine = {}
        now = NOW
        for step in range(120):
            now += rnd.randint(0, 3 * 3600)
            for _ in range(rnd.randint(0, 4)):  # peers claim and renew
                c = rnd.choice(IDS[1:])
                writers[c].claim([rnd.choice(keys)], now - rnd.randint(0, 600))
            for _ in range(rnd.randint(0, 2)):  # we claim some keys
                mine.setdefault(rnd.choice(keys), now - rnd.randint(0, 600))
            for k in [k for k, t in mine.items() if now - t > rnd.choice((6, 12, 20)) * 3600]:
                del mine[k]  # settled (a long pause is among the possibilities)
            if rnd.random() < 0.4:
                table.prune(now, oldest_own=min(mine.values()) if mine else None)
            ignore = rnd.choice(((), ("cccccc",)))
            self.assertEqual(table.resolve(mine, ignore), plain.resolve(mine, ignore), f"step {step}")

    def test_a_missing_claims_folder_means_we_win(self):
        _, table = self.pair()
        self.assertEqual(table.resolve({self.key(1): NOW}), {self.key(1): None})


class CountingLedger:
    """Wraps the test ledger: counts appends and remembers what each carried."""

    def __init__(self, real):
        self.real, self.calls = real, []
        self.shared, self.computer = real.shared, real.computer

    def append(self, lines):
        lines = list(lines)
        self.real.append(lines)
        self.calls.append([x.e for x in lines])


class LedgerBatching(UploaderBase):
    def setUp(self):
        super().setUp()
        self.now = [100.0]
        self.counting = CountingLedger(self.ledger)
        self.up.ledger = self.counting
        self.up._clock = lambda: self.now[0]
        self.up._ledger_t = self.now[0]

    def ready_two(self):
        self.add("a.jpg")
        self.add("b.jpg")
        self.up.claim_next(NOW)
        self.up.settle(NOW + WAIT)

    def test_a_done_line_waits_and_goes_out_with_the_next_start(self):
        self.ready_two()
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertEqual(self.counting.calls, [["start"]])  # the done line is queued, not written
        self.assertEqual(len(self.up._backlog), 1)
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertEqual(self.counting.calls, [["start"], ["done", "start"]])  # one write for both
        self.assertEqual([x["e"] for x in self.ledger_lines(flush=False)], ["start", "done", "start"])
        self.up.flush_ledger()
        self.assertEqual([x["e"] for x in self.ledger_lines(flush=False)], ["start", "done", "start", "done"])
        self.assertEqual(self.up.flush_ledger(), 0)

    def test_queued_lines_are_written_after_10_seconds_without_a_forced_flush(self):
        self.add("a.jpg")
        self.up.claim_next(NOW)
        self.up.settle(NOW + WAIT)
        self.up.upload_next(NOW + WAIT)
        self.now[0] += 9
        self.assertEqual(self.up.flush_ledger(force=False), 1)  # too soon
        self.now[0] += 1
        self.assertEqual(self.up.flush_ledger(force=False), 0)
        self.assertEqual(self.counting.calls, [["start"], ["done"]])

    def test_a_folder_that_cant_be_written_keeps_the_lines_and_blocks_the_next_upload(self):
        self.ready_two()
        self.up.upload_next(NOW + WAIT)
        self.ledger.fail = True
        r = self.up.upload_next(NOW + WAIT)
        self.assertEqual(r.kind, "paused")  # no history entry, no upload
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(len(self.up._backlog), 1)  # the done line is still waiting
        self.ledger.fail = False
        self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
        self.assertEqual([x["e"] for x in self.ledger_lines()], ["start", "done", "start", "done"])

    def test_a_ledger_outage_is_logged_once_and_so_is_the_recovery(self):
        self.ready_two()
        self.up.upload_next(NOW + WAIT)
        self.ledger.fail = True
        with self.assertLogs("flickrsync.uploader", "INFO") as cm:
            self.up.upload_next(NOW + WAIT)  # the start line can't be written
            self.up.flush_ledger()
            self.up.flush_ledger()
            self.ledger.fail = False
            self.up.flush_ledger()
        self.assertEqual(len(cm.records), 2)
        self.assertIn("can't be written", cm.records[0].getMessage())
        self.assertIn("again", cm.records[1].getMessage())

    def test_the_claim_table_is_pruned_hourly_from_settle(self):
        other = S.Claims(self.shared, "bbbbbb")
        other.claim([self.key(1)], NOW - 30 * 3600)
        self.claims.resolve({self.key(2): NOW})  # reads the old line into the table
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM peer_claims").fetchone()[0], 1)
        self.up.settle(NOW)
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM peer_claims").fetchone()[0], 0)
        other.claim([self.key(3)], NOW - 30 * 3600)
        self.claims.resolve({self.key(2): NOW})
        self.up.settle(NOW + 60)  # too soon: not pruned again
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM peer_claims").fetchone()[0], 1)
        self.up.settle(NOW + 3600)
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM peer_claims").fetchone()[0], 0)

    @staticmethod
    def key(n):
        return files.sha1_to_hex(n.to_bytes(20, "big"))

    def test_an_upload_that_failed_queues_its_fail_line(self):
        self.add("a.jpg")
        self.up.claim_next(NOW)
        self.up.settle(NOW + WAIT)
        self.client.script.append(OSError("boom"))
        self.up.upload_next(NOW + WAIT)
        self.assertEqual(self.status("a.jpg") in (ST.CLAIMED, ST.UPLOADING), True)
        self.up.flush_ledger()
        self.assertIn("start", [x["e"] for x in self.ledger_lines(flush=False)])

    def test_every_upload_used_to_write_twice_and_now_writes_once(self):
        for i in range(6):
            self.add(f"f{i}.jpg")
        with DriveTraffic(self.shared) as traffic:
            self.up.claim_next(NOW)
            self.up.settle(NOW + WAIT)
            for _ in range(6):
                self.assertEqual(self.up.upload_next(NOW + WAIT).kind, "uploaded")
            self.up.flush_ledger()
        self.assertEqual(traffic.writes_to("ledger/"), 7)  # was 12: a start and a done for each file
        self.assertEqual(traffic.writes_to("claims/"), 1)  # all six claims in one batch
        self.assertEqual(len(self.counting.calls), 7)  # 6 starts (each with the previous done) and the last done
        self.assertEqual(len([x for x in self.ledger_lines(flush=False)]), 12)


if __name__ == "__main__":
    unittest.main()
