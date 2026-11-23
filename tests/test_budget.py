"""flickrsync.budget: the rolling-hour counter and the shared allowance."""
import random
import unittest

from flickrsync import budget as B

NOW = 1_800_000_000


def peer(i, used=0, busy=False, age=0):
    return B.Peer(f"c{i}", NOW - age, used, busy)


class CounterTest(unittest.TestCase):
    def test_counts_the_last_hour_only(self):
        c = B.CallCounter()
        c.add(NOW, 5)
        c.add(NOW + 600, 3)
        self.assertEqual(c.last_hour(NOW + 600), 8)
        self.assertEqual(c.last_hour(NOW + 3599), 8)  # the first five are still inside the hour
        self.assertEqual(c.last_hour(NOW + 3600 + 60), 3)  # now they've aged out
        self.assertEqual(c.last_hour(NOW + 7200), 0)

    def test_a_reused_bucket_is_cleared(self):
        c = B.CallCounter()
        c.add(NOW, 7)
        c.add(NOW + 3600, 2)  # same bucket, an hour later
        self.assertEqual(c.last_hour(NOW + 3600), 2)

    def test_memory_is_fixed(self):
        c = B.CallCounter()
        for i in range(10_000):
            c.add(NOW + i)
        self.assertEqual(len(c._counts), 60)


class AllowanceTest(unittest.TestCase):
    def test_alone_gets_everything(self):
        self.assertEqual(B.my_allowance("me", 0, [], True, NOW), 2500)

    def test_two_busy_computers_split_evenly(self):
        a = B.allowances("me", 100, [peer(1, 100, True)], True, NOW)
        self.assertEqual(a, {"me": 1250, "c1": 1250})

    def test_idle_computer_keeps_a_reserve_and_the_rest_is_shared(self):
        a = B.allowances("me", 0, [peer(1, 0, False)], True, NOW)
        self.assertEqual(a["c1"], 200)  # R = min(200, 1250 / 2)
        self.assertEqual(a["me"], 2300)
        self.assertEqual(sum(a.values()), 2500)

    def test_idle_computer_keeps_what_it_already_used(self):
        a = B.allowances("me", 0, [peer(1, 600, False)], True, NOW)
        self.assertEqual(a["c1"], 600)
        self.assertEqual(a["me"], 1900)

    def test_reserve_is_half_the_fair_share_when_that_is_smaller(self):
        peers = [peer(i, 0, False) for i in range(1, 20)]  # 20 computers: F = 125
        a = B.allowances("me", 0, peers, True, NOW)
        self.assertAlmostEqual(a["c1"], 62.5)

    def test_an_offline_computers_calls_still_count(self):
        gone = peer(1, 900, True, age=1200)  # 20 minutes: not online, but its calls are in the hour
        a = B.allowances("me", 0, [gone], True, NOW)
        self.assertEqual(a["me"], 2500 - 900)
        later = peer(1, 900, True, age=3700)  # aged out of the hour
        self.assertEqual(B.allowances("me", 0, [later], True, NOW)["me"], 2500)

    def test_own_entry_in_the_peer_list_is_ignored(self):
        self.assertEqual(B.my_allowance("me", 0, [B.Peer("me", NOW, 999, False)], True, NOW), 2500)

    def test_just_started_uses_an_equal_share_of_whoever_is_known(self):
        self.assertEqual(B.my_allowance("me", 0, [peer(1), peer(2)], True, NOW, peers_fresh=False), 833)

    def test_unreachable_folder_allows_catalog_refreshes_only(self):
        self.assertEqual(B.unreachable_allowance("me", [], NOW), 300)
        self.assertEqual(B.unreachable_allowance("me", [peer(i) for i in range(1, 10)], NOW), 250)  # F = 250 of 10

    def test_crowded_warning(self):
        self.assertFalse(B.crowded([peer(i) for i in range(1, 10)], "me", NOW))  # 10 with me
        self.assertTrue(B.crowded([peer(i) for i in range(1, 11)], "me", NOW))

    def test_allowances_never_exceed_the_budget(self):
        rng = random.Random(7)
        for _ in range(500):
            n = rng.randint(1, 14)
            peers = [peer(i, rng.randint(0, 900), rng.random() < 0.5, rng.choice([0, 0, 0, 700, 2000, 5000]))
                     for i in range(1, n)]
            used, busy = rng.randint(0, 900), rng.random() < 0.5
            a = B.allowances("me", used, peers, busy, NOW)
            gone = sum(p.calls_hour for p in peers if not p.online(NOW) and NOW - p.last_seen_t < 3600)
            self.assertTrue(all(v >= 0 for v in a.values()))
            anyone_busy = busy or any(p.busy and p.online(NOW) for p in peers)
            # When someone is busy to take the spare, and no busy computer's share was clamped at zero,
            # the allowances plus what departed computers already used add up to exactly the budget.
            if anyone_busy and min(a.values()) > 0:
                self.assertAlmostEqual(sum(a.values()) + gone, B.BUDGET, places=6)


if __name__ == "__main__":
    unittest.main()
