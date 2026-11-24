"""cedarwoodcommon.localapi: request checks, pairing, hashed tokens, permissions, rate limits."""
import sqlite3
import unittest

import support  # noqa: F401
from cedarwoodcommon import localapi as L

HEADER = "X-Test-Client"
PERMS = L.Permissions(["check", "upload"])


def headers(**kw):
    h = {"Host": "127.0.0.1:8765", HEADER: "LocalPhotoApp", "Content-Type": "application/json"}
    for k, v in kw.items():
        k = k.replace("_", "-")
        if v is None:
            h.pop(k, None)
        else:
            h[k] = v
    return h


class RequestCheckTest(unittest.TestCase):
    def check(self, method="POST", **kw):
        return L.check_request(method, headers(**kw), port=8765, client_header=HEADER)

    def test_accepts_a_proper_request(self):
        self.assertEqual(self.check(), "LocalPhotoApp")
        self.assertEqual(self.check(Host="localhost:8765"), "LocalPhotoApp")
        self.assertEqual(self.check("GET", Content_Type=None), "LocalPhotoApp")
        self.assertEqual(self.check(Content_Type="application/json; charset=utf-8"), "LocalPhotoApp")

    def test_refusals(self):
        bad = [
            dict(Host="evil.example:8765"),  # DNS rebinding
            dict(Host="127.0.0.1:9999"),
            dict(Host=None),
            dict(Origin="https://evil.example"),  # a web page
            dict(Origin="null"),
            dict(**{HEADER.replace("-", "_"): None}),
            dict(**{HEADER.replace("-", "_"): "Not An App"}),
            dict(Content_Type="text/plain"),  # a form post from a page
            dict(Content_Type=None),
        ]
        for kw in bad:
            with self.subTest(kw):
                with self.assertRaises(L.ApiError) as cm:
                    self.check(**kw)
                self.assertEqual(cm.exception.status, 400)

    def test_bearer(self):
        self.assertEqual(L.bearer_token({"Authorization": "Bearer abc"}), "abc")
        self.assertEqual(L.bearer_token({"Authorization": "bearer  abc "}), "abc")
        for v in [None, "", "Basic abc", "Bearer ", "Bearerabc"]:
            self.assertIsNone(L.bearer_token({"Authorization": v} if v is not None else {}))


class PairingTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.paired = L.PairedApps(self.con)
        self.book = L.PairingBook(self.paired, PERMS)

    def tearDown(self):
        self.con.close()

    def ask(self, app="LocalPhotoApp", now=1000, wants=("check", "upload")):
        body = {"app": app, "name": "Local photo app", "version": "0.1.0", "wants": list(wants)}
        return self.book.request(body, app, now)["pairing_id"]

    def test_full_pairing_and_token_handed_out_once(self):
        pid = self.ask()
        self.assertEqual(self.book.poll(pid, "LocalPhotoApp", 1001), {"state": "pending"})
        self.assertEqual([p.app for p in self.book.pending(1001)], ["LocalPhotoApp"])
        self.assertTrue(self.book.approve(pid, ["check", "upload"], 1002))
        answer = self.book.poll(pid, "LocalPhotoApp", 1003)
        self.assertEqual((answer["state"], answer["allowed"]), ("approved", ["check", "upload"]))
        self.assertGreaterEqual(len(answer["token"]), 43)  # 32 random bytes, URL-safe base64
        self.assertEqual(self.book.poll(pid, "LocalPhotoApp", 1004), {"state": "expired"})
        grant = self.paired.authenticate(answer["token"], "LocalPhotoApp", 1005)
        self.assertEqual(PERMS.to_names(grant.perms), ["check", "upload"])

    def test_only_hashes_are_stored(self):
        pid = self.ask()
        self.book.approve(pid, ["check"], 1001)
        token = self.book.poll(pid, "LocalPhotoApp", 1002)["token"]
        dump = "\n".join(self.con.iterdump())
        self.assertNotIn(token, dump)
        row = self.con.execute("SELECT token_hash FROM api_apps").fetchone()
        self.assertEqual(row[0], L.hash_token(token))

    def test_check_only_and_deny(self):
        pid = self.ask()
        self.book.approve(pid, ["check"], 1001)
        token = self.book.poll(pid, "LocalPhotoApp", 1002)["token"]
        grant = self.paired.authenticate(token, "LocalPhotoApp", 1003)
        L.require(grant, PERMS, "check")
        with self.assertRaises(L.ApiError) as cm:
            L.require(grant, PERMS, "upload")
        self.assertEqual(cm.exception.status, 403)

        pid2 = self.ask("OtherApp")
        self.book.deny(pid2, 1004)
        self.assertEqual(self.book.poll(pid2, "OtherApp", 1005), {"state": "denied"})
        self.assertEqual(self.book.poll(pid2, "OtherApp", 1006), {"state": "expired"})

    def test_cannot_grant_more_than_asked(self):
        pid = self.ask(wants=["check"])
        self.book.approve(pid, ["check", "upload"], 1001)
        self.assertEqual(self.book.poll(pid, "LocalPhotoApp", 1002)["allowed"], ["check"])
        pid = self.ask("Second", wants=["check"])
        self.book.approve(pid, ["upload"], 1003)  # nothing left: treated as a denial
        self.assertEqual(self.book.poll(pid, "Second", 1004), {"state": "denied"})

    def test_expiry_and_restart(self):
        pid = self.ask(now=1000)
        self.assertEqual(self.book.poll(pid, "LocalPhotoApp", 1000 + L.PAIRING_TTL), {"state": "expired"})
        self.assertFalse(self.book.approve(pid, ["check"], 1000 + L.PAIRING_TTL))
        pid = self.ask(now=5000)
        restarted = L.PairingBook(self.paired, PERMS)
        self.assertEqual(restarted.poll(pid, "LocalPhotoApp", 5001), {"state": "expired"})

    def test_other_app_cannot_poll_or_collect(self):
        pid = self.ask()
        self.book.approve(pid, ["check"], 1001)
        self.assertEqual(self.book.poll(pid, "Intruder", 1002), {"state": "expired"})
        self.assertEqual(self.book.poll(pid, "LocalPhotoApp", 1003)["state"], "approved")

    def test_at_most_five_waiting(self):
        for i in range(5):
            self.ask(f"App{i}")
        with self.assertRaises(L.ApiError) as cm:
            self.ask("App5")
        self.assertEqual((cm.exception.status, cm.exception.code), (429, "slow_down"))
        self.ask("App0", now=1001)  # asking again replaces the app's own request
        self.assertEqual(len(self.book.pending(1001)), 5)
        self.ask("App5", now=1000 + L.PAIRING_TTL)  # the old ones expired

    def test_bad_requests(self):
        good = {"app": "LocalPhotoApp", "name": "Local", "version": "1", "wants": ["check"]}
        for change in [{"app": "Other"}, {"app": "bad name"}, {"name": ""}, {"name": "x" * 101}, {"version": 1},
                       {"wants": []}, {"wants": ["delete"]}, {"wants": "check"}]:
            with self.subTest(change):
                with self.assertRaises(L.ApiError) as cm:
                    self.book.request(dict(good, **change), "LocalPhotoApp", 1)
                self.assertEqual(cm.exception.status, 400)
        with self.assertRaises(L.ApiError):
            self.book.request(["not", "an", "object"], "LocalPhotoApp", 1)

    def test_revoke_and_repair(self):
        pid = self.ask()
        self.book.approve(pid, ["check"], 1001)
        old = self.book.poll(pid, "LocalPhotoApp", 1002)["token"]
        pid = self.ask(now=2000)
        self.book.approve(pid, ["check", "upload"], 2001)
        new = self.book.poll(pid, "LocalPhotoApp", 2002)["token"]
        with self.assertRaises(L.ApiError):
            self.paired.authenticate(old, "LocalPhotoApp", 2003)  # pairing again replaces the token
        self.paired.authenticate(new, "LocalPhotoApp", 2003)
        self.assertTrue(self.paired.revoke("LocalPhotoApp"))
        with self.assertRaises(L.ApiError) as cm:
            self.paired.authenticate(new, "LocalPhotoApp", 2004)
        self.assertEqual(cm.exception.status, 401)

    def test_token_bound_to_its_app_and_missing_token(self):
        pid = self.ask()
        self.book.approve(pid, ["check"], 1001)
        token = self.book.poll(pid, "LocalPhotoApp", 1002)["token"]
        for tok, app in [(token, "OtherApp"), (None, "LocalPhotoApp"), ("guess", "LocalPhotoApp")]:
            with self.assertRaises(L.ApiError) as cm:
                self.paired.authenticate(tok, app, 1003)
            self.assertEqual(cm.exception.status, 401)

    def test_last_used_written_at_most_hourly(self):
        pid = self.ask()
        self.book.approve(pid, ["check"], 1001)
        token = self.book.poll(pid, "LocalPhotoApp", 1002)["token"]
        before = self.con.total_changes
        for t in range(1003, 1003 + 3000, 10):
            self.paired.authenticate(token, "LocalPhotoApp", t)
        self.assertEqual(self.con.total_changes - before, 1)

    def test_paired_app_limit(self):
        for i in range(L.MAX_PAIRED_APPS):
            self.paired.save(f"App{i}", "n", "1", f"token{i}", 1, 1)
        with self.assertRaises(L.ApiError):
            self.paired.save("OneMore", "n", "1", "tokenX", 1, 1)
        self.paired.save("App0", "n", "2", "token0b", 1, 2)  # re-pairing an existing app is fine
        self.assertEqual(len(self.paired.list()), L.MAX_PAIRED_APPS)


class RateLimitTest(unittest.TestCase):
    def test_burst_then_wait(self):
        rl = L.RateLimiter(rate_per_s=2, burst=4)
        self.assertEqual([rl.allow("a", 0) for _ in range(5)], [0, 0, 0, 0, 1])
        self.assertEqual(rl.allow("a", 0.5), 0)
        self.assertEqual(rl.allow("b", 0), 0)  # keys are separate

    def test_cost_and_retry_after(self):
        rl = L.RateLimiter(rate_per_s=50, burst=1000)
        self.assertEqual(rl.allow("lookup", 0, cost=1000), 0)
        self.assertEqual(rl.allow("lookup", 0, cost=500), 10)
        with self.assertRaises(L.ApiError) as cm:
            rl.check("lookup", 0, cost=500)
        self.assertEqual((cm.exception.status, cm.exception.retry_after), (429, 10))

    def test_bounded_keys(self):
        rl = L.RateLimiter(1, 1, max_keys=10)
        for i in range(1000):
            rl.allow(f"k{i}", 0)
        self.assertLessEqual(len(rl._buckets), 10)


class LookupLimitsTest(unittest.TestCase):
    def test_split_unknown(self):
        self.assertEqual(L.split_unknown(range(5), 3), ([0, 1, 2], [3, 4]))
        check, rest = L.split_unknown(range(1000))
        self.assertEqual((len(check), len(rest)), (200, 800))

    def test_cache_expiry_and_size(self):
        c = L.LookupCache(max_entries=3, ttl=30)
        c.put(("v", "a", 1, 2), "x", 0)
        self.assertEqual(c.get(("v", "a", 1, 2), 29.9), "x")
        self.assertIsNone(c.get(("v", "a", 1, 3), 1))  # changed mtime: a different key
        self.assertIsNone(c.get(("v", "a", 1, 2), 30))
        self.assertEqual(len(c), 0)
        for i in range(10):
            c.put(i, i, i)
        self.assertEqual(len(c), 3)
        self.assertIsNone(c.get(0, 10))
        self.assertEqual(c.get(9, 10), 9)

    def test_cache_ignores_a_clock_set_back(self):
        c = L.LookupCache()
        c.put("k", 1, 100)
        self.assertIsNone(c.get("k", 50))

    def test_gate_allows_two_then_429(self):
        g = L.ConcurrencyGate()
        with g:
            with g:
                with self.assertRaises(L.ApiError) as cm:
                    with g:
                        pass
                self.assertEqual(cm.exception.status, 429)
        with g:  # slots are released, also after an error
            pass
        with self.assertRaises(ValueError):
            with g:
                raise ValueError
        with g, g:
            pass

    def test_one_waiting_call_per_app(self):
        w = L.OneWaiter()
        first = w.begin("A")
        other = w.begin("B")
        second = w.begin("A")
        self.assertTrue(first.superseded.is_set())
        self.assertFalse(second.superseded.is_set())
        self.assertFalse(other.superseded.is_set())
        w.end("A", first)  # an ended old call doesn't remove the newer one
        third = w.begin("A")
        self.assertTrue(second.superseded.is_set())
        w.end("A", third)
        self.assertEqual(w._current.keys(), {"B"})

    def test_lookup_rate_is_cost_based(self):
        rl = L.RateLimiter(L.UNKNOWN_CHECKS_PER_S, burst=200)
        self.assertEqual(rl.allow("A", 0, cost=200), 0)
        self.assertEqual(rl.allow("A", 0, cost=100), 2)


if __name__ == "__main__":
    unittest.main()
