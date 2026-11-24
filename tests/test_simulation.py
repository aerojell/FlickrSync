"""n simulated computers sharing one Google Drive folder, with random sync delays and half-arrived files.

What must hold once everything has arrived: every computer reaches the same answer from the
same files, however the changes were spread over time and over computers.
"""
import os
import random
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import support  # noqa: F401
import simnet
from simnet import NOW, NSID
from flickrcommon import exchange
from flickrsync import budget
from flickrsync import db as D
from flickrsync import shared as SH

DAY = 86400
WEEK = 7 * DAY
SHAS = [bytes([i, i ^ 0x5A]) * 10 for i in range(1, 41)]
CODE = {"start": D.PEER.STARTED, "done": D.PEER.DONE}


class Sim(unittest.TestCase):
    N = 5
    #: Two seeds in the everyday run; twelve with FLICKRSYNC_SLOW_TESTS=1. The seeds of one test run side by
    #: side in threads (file opens on Windows mostly wait, so they overlap well): 12 seeds in under 60 s.
    SEEDS = tuple(range(1, 13)) if os.environ.get("FLICKRSYNC_SLOW_TESTS") else (1, 2)
    THREADS = 6

    # What one seed works with is per thread, so a test body reads like a single-seed test.
    _tl = threading.local()
    cs = property(lambda self: self._tl.cs, lambda self, v: setattr(self._tl, "cs", v))
    rng = property(lambda self: self._tl.rng, lambda self, v: setattr(self._tl, "rng", v))
    cloud = property(lambda self: self._tl.cloud, lambda self, v: setattr(self._tl, "cloud", v))

    def build(self, n=None, seed=0):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base = Path(t.name).resolve()
        self.cloud = simnet.Cloud(base / "cloud")
        self.rng = random.Random(seed)
        ids = sorted(self.rng.sample(range(0x100000, 0xFFFFFF), n or self.N))
        self.cs = []
        for i in ids:
            c = simnet.Computer(base, self.cloud, f"{i:06x}")
            self.addCleanup(c.close)
            self.cs.append(c)
        return base

    def settle(self):
        simnet.sync_all(self.cs)

    def lag(self):
        simnet.sync_some(self.cs, self.rng)

    def for_seeds(self, fn):
        def one(seed):
            self.cs = []
            try:
                fn(seed)
            except BaseException as exc:  # reported below, as a failure of that seed
                return exc
            return None

        with ThreadPoolExecutor(max_workers=self.THREADS) as pool:
            results = list(pool.map(one, self.SEEDS))
        for seed, exc in zip(self.SEEDS, results):
            with self.subTest(seed=seed):
                if exc is not None:
                    raise exc


class UploadHistoryTest(Sim):
    def test_every_computer_ends_up_with_everyone_elses_history(self):
        def run(seed):
            self.build(seed=seed)
            truth = {}  # sha1 -> {computer: best event}
            t = NOW
            for step in range(60):
                c = self.rng.choice(self.cs)
                sha = self.rng.choice(SHAS)
                t += self.rng.randint(1, 30)
                e = self.rng.choice(("start", "done"))
                c.ledger_line(e, sha, t, flickr_id=1000 + SHAS.index(sha))
                truth.setdefault(sha, {})
                truth[sha][c.cid] = max(truth[sha].get(c.cid, 0), CODE[e])
                if step % 3 == 0:
                    self.lag()
                    for x in self.cs:
                        x.peers.poll(t)  # polling mid-way, with files half-arrived, is fine
            self.settle()
            for c in self.cs:
                c.peers.poll(t)
                rows = {r[0]: r[1] for r in c.table("peer_ledger")}
                want = {sha: max(v for k, v in per.items() if k != c.cid) for sha, per in truth.items()
                        if any(k != c.cid for k in per)}
                self.assertEqual(rows, want, c.cid)
        self.for_seeds(run)

    def test_what_arrives_in_pieces_is_not_read_twice_or_lost(self):
        def run(seed):
            self.build(n=3, seed=seed)
            a, b, c = self.cs
            total = 0
            t = NOW
            for i in range(40):
                t += 5
                a.ledger_line("done", SHAS[i % 40], t, flickr_id=i + 1)
                self.lag()
                total += c.peers.poll(t)
            self.settle()
            total += c.peers.poll(t)
            self.assertEqual(total, 40)  # each line read exactly once
            self.assertEqual(len(c.table("peer_ledger")), 40)
        self.for_seeds(run)


class DecisionsTest(Sim):
    def test_decisions_converge_with_newest_wins_and_a_tie_break(self):
        def run(seed):
            self.build(seed=seed)
            codes = [(D.DECISION.SAME, 77), (D.DECISION.UPLOAD, None), (D.DECISION.UPLOAD_AGAIN, 88)]
            best = {}
            t = NOW
            for step in range(60):
                c = self.rng.choice(self.cs)
                sha = self.rng.choice(SHAS[:8])
                t += self.rng.choice((0, 0, 1, 5))  # equal times happen: the larger computer ID wins
                code, fid = self.rng.choice(codes)
                c.decisions.record(sha, code, fid, t)
                if (t, c.cid) > best.get(sha, (0, ""))[:2]:
                    best[sha] = (t, c.cid, code, fid)
                if step % 4 == 0:
                    self.lag()
                    for x in self.cs:
                        x.decisions.poll(t)
            self.settle()
            for c in self.cs:
                c.decisions.poll(t)
                got = {r[0]: (r[3], r[4], r[1], r[2]) for r in c.table("decisions")}
                self.assertEqual(got, best, c.cid)
        self.for_seeds(run)


class SettingsTest(Sim):
    def test_shared_settings_converge_everywhere(self):
        def run(seed):
            self.build(seed=seed)
            t = NOW
            for step in range(30):
                c = self.rng.choice(self.cs)
                t += self.rng.choice((0, 1, 60))
                key, value = self.rng.choice((("privacy", self.rng.choice(("public", "friends", "family"))),
                                              ("upload_order", self.rng.choice(("oldest", "newest"))),
                                              ("claim_wait_min", self.rng.randint(2, 120))))
                c.settings.set(key, value, t)
                c.settings_sync.publish(c.settings)
                if step % 3 == 0:
                    self.lag()
                    for x in self.cs:
                        x.settings_sync.adopt(x.settings)
            self.settle()
            for c in self.cs:
                c.settings_sync.adopt(c.settings)
            for key in ("privacy", "upload_order", "claim_wait_min"):
                values = {(c.settings.shared_value(key).value, c.settings.shared_value(key).t,
                           c.settings.shared_value(key).by) for c in self.cs}
                self.assertEqual(len(values), 1, key)
        self.for_seeds(run)

    def test_this_computer_settings_are_never_shared(self):
        self.build(n=2)
        a, b = self.cs
        local = [s.key for s in __import__("flickrsync.config", fromlist=["SPECS"]).SPECS if s.scope == "local"]
        self.assertTrue(local)
        a.settings.set(local[0], a.settings.get(local[0]), NOW)
        a.settings_sync.publish(a.settings)
        self.settle()
        text = (b.shared / "settings" / f"{a.cid}.json").read_text()
        self.assertNotIn(local[0], text)


class ClaimsTest(Sim):
    def test_exactly_one_computer_wins_each_file(self):
        def run(seed):
            self.build(seed=seed)
            keys = [s.hex() for s in SHAS[:12]]
            mine = {c.cid: {} for c in self.cs}
            t = NOW
            for key in keys:
                for c in self.rng.sample(self.cs, self.rng.randint(1, self.N)):  # several claim the same file
                    t += self.rng.choice((0, 1, 2, 40))
                    c.claims.claim([key], t)
                    mine[c.cid][key] = t
            self.settle()
            winners = {}
            for c in self.cs:
                for key, w in c.claims.resolve(mine[c.cid]).items():
                    winners.setdefault(key, set()).add(c.cid if w is None else w)
            for key in keys:
                self.assertEqual(len(winners[key]), 1, key)  # everyone agrees on one winner
                # ... and the winner is the earliest claim, equal times to the smaller ID
                first = min((mine[c.cid][key], c.cid) for c in self.cs if key in mine[c.cid])
                self.assertEqual(winners[key], {first[1]}, key)
        self.for_seeds(run)


class BudgetTest(Sim):
    def test_the_computers_never_plan_more_than_the_budget_together(self):
        def run(seed):
            self.build(n=self.rng.randint(1, 12) if False else 8, seed=seed)
            t = NOW
            for c in self.cs:
                busy, used = self.rng.random() < 0.6, self.rng.randint(0, 90) * 10  # heartbeats round to 10
                c.used, c.busy = used, busy
            for c in self.cs:
                c.beats.write(t, c.name, "running", "keyfp", c.used, c.busy, 0, NSID, force=True)
            self.settle()
            plans = {}
            for c in self.cs:
                peers, _found = c.beats.read(t)
                plans[c.cid] = budget.allowances(c.cid, c.used, [p.budget_peer() for p in peers], c.busy, t)
            for c in self.cs:
                self.assertEqual(plans[c.cid], plans[self.cs[0].cid], "every computer works out the same shares")
            plan = plans[self.cs[0].cid]
            self.assertLessEqual(sum(plan.values()), budget.BUDGET + 1e-6)
        self.for_seeds(run)


class SnapshotTest(Sim):
    def test_one_computer_reads_the_library_and_the_rest_share_it(self):
        def run(seed):
            self.build(seed=seed)
            first = self.cs[0]
            for i in range(1, 121):
                first.put_photo(i)
            first.cat.set_meta("full_read_t", NOW - 50)
            first.cat.set_meta("watermark_t", 5000)
            for c in self.cs:  # nobody has a snapshot yet: only computers with a read library write one
                self.assertEqual(c.snaps.write_due(NSID, NOW), c is first)
            first.snaps.write(NSID, NOW)
            self.settle()
            for c in self.cs[1:]:
                self.assertFalse(c.snaps.write_due(NSID, NOW + 3600))  # one fresh snapshot is enough
                c.snaps.import_newest(NSID, NOW + 10)
                self.assertEqual(c.ids(), first.ids())
                self.assertEqual(c.cat.watermark, 5000)
            # a week later one computer's library changed: only that one writes, and the old one goes away
            late = self.rng.choice(self.cs[1:])
            late.put_photo(500, now=NOW + 60)
            late.put_photo(501, now=NOW + 61)
            due = [c.cid for c in self.cs if c.snaps.write_due(NSID, NOW + WEEK + 100)]
            self.assertEqual(due, [late.cid])
            late.snaps.write(NSID, NOW + WEEK + 100)
            self.settle()
            first.snaps.drop_superseded(NSID)
            self.settle()
            self.assertEqual(sorted(p.name for p in (self.cloud.root / "shared" / "snapshots").iterdir()),
                             [f"{late.cid}-latest.fsdb.gz"])
            for c in self.cs:
                if c is not late:
                    c.snaps.import_newest(NSID, NOW + WEEK + 200)
                    self.assertEqual(c.ids(), late.ids())
        self.for_seeds(run)


class JoiningTest(Sim):
    def test_a_new_computer_joins_through_a_package_or_the_shared_folder_and_keeps_up(self):
        def run(seed):
            self.build(n=4, seed=seed)
            maker = self.cs[0]
            for i in range(1, 61):
                maker.put_photo(i)
            maker.cat.set_meta("full_read_t", NOW - 5)
            maker.cat.set_meta("watermark_t", 9000)
            t = NOW
            for step in range(40):
                c = self.rng.choice(self.cs)
                t += 3
                sha = self.rng.choice(SHAS)
                if self.rng.random() < 0.7:
                    c.ledger_line(self.rng.choice(("start", "done")), sha, t, flickr_id=5)
                else:
                    c.decisions.record(sha, self.rng.choice((D.DECISION.UPLOAD, D.DECISION.SAME)), 5, t) \
                        if False else c.decisions.record(sha, D.DECISION.UPLOAD, None, t)
                if step % 5 == 0:
                    self.lag()
            self.settle()
            maker.packages.create(maker.cat, NSID, t + 1)
            maker.snaps.write(NSID, t + 1)
            via_package = simnet.Computer(self.cloud.root.parent, self.cloud, "fffff1")
            via_folder = simnet.Computer(self.cloud.root.parent, self.cloud, "fffff2")
            self.addCleanup(via_package.close)
            self.addCleanup(via_folder.close)
            self.cs += [via_package, via_folder]
            self.settle()
            via_package.packages.import_package(via_package.importer, via_package.packages.path(maker.cid), NSID, t + 50)
            via_folder.importer.run(via_folder.shared, NSID, t + 50)
            same = lambda c: (c.ids(), c.ids("tombstones"), c.table("peer_ledger"), c.table("decisions"))
            self.assertEqual(same(via_package), same(via_folder))
            self.assertFalse((via_package.packages.dir / f"{maker.cid}.fsdb.gz").exists())
            # then both carry on with the normal polling and stay equal as the others keep working
            for step in range(15):
                c = self.rng.choice(self.cs[:4])
                t += 3
                c.ledger_line("done", self.rng.choice(SHAS), t, flickr_id=6)
                if step % 4 == 0:
                    self.lag()
            self.settle()
            for c in (via_package, via_folder):
                c.peers.poll(t + 100)
                c.decisions.poll(t + 100)
            self.assertEqual(same(via_package), same(via_folder))
            self.settle()
            self.assertEqual(maker.packages.status(t + 200).state, "imported")
        self.for_seeds(run)


if __name__ == "__main__":
    unittest.main()
