"""A model of the claim rules, old and new, for two computers over several days (design only).

Run: python tools/claims_model.py [random runs, default 3000]

It is not the app's code. It models what decides who uploads a file (claims, upload history, the
library list, the user's "Upload anyway") with a delayed Google Drive, and counts two failures:

* twice     a file sent to Flickr more often than it should be
* nobody    a file never sent, although a computer holding it was able to for the last two days

The new rules are those in PLAN.md -> *Multiple computers*, *Claims*. "new+check" adds a test for a
shared folder that has stopped syncing (decision #161): the library list shows an upload
by the other computer that its history here doesn't mention, well after its last heartbeat here.
"""
import copy
import random
import sys

STEP = 5  # minutes of simulated time per step
HOUR = 60
DAY = 24 * HOUR
END = 9 * DAY
QUIET = END - 3 * DAY  # no new trouble starts after this, so there is time to recover
WAIT = 10  # claim wait
RECOVER = 30
LIBRARY_LAG = 10  # an upload shows in another computer's library list after this
BEHIND = 15  # an upload this long after its computer's last heartbeat means we are missing its files


class Flickr:
    def __init__(self):
        self.items = []  # (key, minute, computer)

    def found(self, key, now, after=-1):
        return any(k == key and after < t <= now - LIBRARY_LAG for k, t, _c in self.items)


class File:
    def __init__(self):
        self.status = "queued"  # queued claimed uploading uploaded skipped deferred problem
        self.since = self.written = 0  # new: first claimed, last renewed
        self.t = 0  # old: one time for both
        self.ready = False
        self.not_before = 0
        self.lost = None  # when recovery first looked
        self.sending = None  # minute the bytes will all be sent


class Computer:
    def __init__(self, name, keys):
        self.name = name
        self.files = {k: File() for k in keys}
        self.view = []  # the other computer's shared lines that have arrived
        self.outbox = []  # own lines not yet in the cloud
        self.own = []  # own history (survives a restore: it is in the shared folder)
        self.read = 0
        self.asleep_until = self.stalled_until = self.paused_until = 0
        self.gone = False
        self.unplugged = {}  # key -> until
        self.backup = None
        self.seen_beat = 0  # the other computer's newest heartbeat that has arrived

    def awake(self, now):
        return not self.gone and now >= self.asleep_until

    def reachable(self, key, now):
        return now >= self.unplugged.get(key, 0)


class World:
    def __init__(self, rules, keys, rng, holds=None):
        self.new = rules != "old"
        self.check = rules == "new+check"
        self.beats = {}  # computer -> newest heartbeat in the cloud
        self.fired = False
        self.rng = rng
        holds = holds or {"A": keys, "B": keys}
        self.pcs = [Computer(n, holds[n]) for n in ("A", "B")]
        self.keys = keys
        self.cloud = []
        self.flickr = Flickr()
        self.decisions = {}  # key -> minute of "Upload anyway"
        self.slow = {}  # (computer, key) -> upload minutes
        self.fail = 0.0
        self.lose_answer = 0.0

    # ---- the shared folder

    def say(self, pc, now, kind, key, **more):
        line = dict(kind=kind, key=key, by=pc.name, t=now, **more)
        pc.outbox.append(line)
        if kind in ("start", "done", "fail"):
            pc.own.append(line)

    def sync(self, pc, now):
        if not pc.awake(now) or now < pc.stalled_until:
            return
        while pc.outbox and pc.outbox[0]["t"] < now:
            self.cloud.append(pc.outbox.pop(0))
        pc.view.extend(x for x in self.cloud[pc.read:] if x["by"] != pc.name)
        pc.read = len(self.cloud)
        self.beats[pc.name] = now
        pc.seen_beat = max([pc.seen_beat] + [t for n, t in self.beats.items() if n != pc.name])

    def behind(self, pc, now):
        """The library list shows the other computer working, but its files here are older than that."""
        return self.check and any(
            c != pc.name and now - DAY < t <= now - LIBRARY_LAG and t > pc.seen_beat + BEHIND
            and not any(x["key"] == k and x["kind"] in ("start", "done") for x in pc.view)
            for k, t, c in self.flickr.items)

    # ---- what a computer knows

    def history(self, pc, key):
        """(done minute or None, start minute of an unfinished upload by the other computer or None)"""
        done = start = None
        for x in pc.view:
            if x["key"] != key:
                continue
            if x["kind"] == "done":
                done = x["t"]
                start = None
            elif x["kind"] == "start":
                start = x["t"]
            elif x["kind"] == "fail":
                start = None
        return done, start

    def alive_claim(self, pc, key, now):
        """new: the other computer's claim (since, name) if it has not been released or lapsed"""
        last = None
        for x in pc.view:
            if x["key"] == key and x["kind"] in ("claim", "release"):
                last = x
        if last is None or last["kind"] == "release" or now - last["t"] >= 6 * HOUR:
            return None
        return (last["since"], last["by"])

    def on_flickr(self, pc, key, now):
        """skip: already there; wait: the other computer may be sending it; None: ours to send"""
        done, start = self.history(pc, key)
        decided = self.decisions.get(key)
        if self.new:
            after = -1 if decided is None else decided
            if (done is not None and done > after) or self.flickr.found(key, now, after):
                return "skip"
            if start is not None and (now - start < DAY or self.alive_claim(pc, key, now)):
                return "wait"
            return None
        if decided is not None:
            return None  # old: the choice comes before every other check
        if done is not None or self.flickr.found(key, now) or (start is not None and now - start < 2 * DAY):
            return "skip"
        return None

    def other_wins(self, pc, key, f, now):
        if self.new:
            other = self.alive_claim(pc, key, now)
            return other is not None and other < (f.since, pc.name)
        return any(x["kind"] == "claim" and x["key"] == key and x["t"] >= f.t - 6 * HOUR
                   and (x["t"], x["by"]) < (f.t, pc.name) for x in pc.view)

    # ---- claims

    def claim(self, pc, key, f, now):
        f.status, f.since, f.written, f.t, f.ready = "claimed", now, now, now, False
        self.say(pc, now, "claim", key, since=now)

    def release(self, pc, key, now):
        if self.new:
            self.say(pc, now, "release", key)

    def defer(self, pc, key, f, now):
        f.status = "deferred" if self.new else "skipped"
        self.release(pc, key, now)

    def keep_claims(self, pc, now):
        paused = now < pc.paused_until
        for key, f in pc.files.items():
            if f.status not in ("claimed", "uploading"):
                continue
            if not self.new:
                if f.status == "claimed" and now - f.t >= 5 * HOUR:
                    f.t, f.ready = now, False
                    self.say(pc, now, "claim", key, since=now)
            elif f.status == "claimed" and (paused or not pc.reachable(key, now)):
                self.release(pc, key, now)
                f.status = "queued"
            elif f.status == "claimed" and now - f.written >= 4 * HOUR:
                self.claim(pc, key, f, now)  # a renewal was missed: start again, as a newcomer
            elif now - f.written >= 2 * HOUR:
                f.written = now
                self.say(pc, now, "claim", key, since=f.since)

    # ---- one step of one computer

    def step(self, pc, now):
        if not pc.awake(now):
            return
        stale = self.behind(pc, now)
        self.fired |= stale
        if not stale:
            self.keep_claims(pc, now)
        sending = False
        for key, f in pc.files.items():
            if f.status == "uploading":
                sending |= self.finish(pc, key, f, now)
        if now < pc.paused_until or stale:
            return
        for key, f in pc.files.items():
            if not pc.reachable(key, now):
                continue
            if f.status == "deferred":
                what = self.on_flickr(pc, key, now)
                if what == "skip":
                    f.status = "skipped"
                elif what is None and not self.alive_claim(pc, key, now):
                    f.status = "queued"
            if f.status == "queued":
                what = self.on_flickr(pc, key, now)
                if what == "skip":
                    f.status = "skipped"
                elif what == "wait" or (self.new and self.alive_claim(pc, key, now)):
                    f.status = "deferred"
                else:
                    self.claim(pc, key, f, now)
            elif f.status == "claimed" and not f.ready and now - (f.since if self.new else f.t) >= WAIT:
                if self.other_wins(pc, key, f, now):
                    self.defer(pc, key, f, now)
                else:
                    f.ready = True
        if sending:
            return
        for key, f in pc.files.items():
            if f.status == "claimed" and f.ready and now >= f.not_before and pc.reachable(key, now):
                self.send(pc, key, f, now)
                return

    def send(self, pc, key, f, now):
        what = self.on_flickr(pc, key, now)
        if what == "skip":
            f.status = "skipped"
            self.release(pc, key, now)
        elif what == "wait" or (self.new and self.other_wins(pc, key, f, now)):
            self.defer(pc, key, f, now)
        else:
            f.status, f.lost = "uploading", None
            f.sending = now + self.slow.get((pc.name, key), STEP)
            self.say(pc, now, "start", key)

    def finish(self, pc, key, f, now):
        """True while this computer is still sending."""
        if f.sending is not None:
            if not pc.reachable(key, now):
                f.sending = None  # the drive went away mid-send
                self.back(pc, key, f, now)
                return False
            if now < f.sending:
                return True
            f.sending = None
            if self.rng.random() < self.fail:
                self.back(pc, key, f, now)
                return False
            self.flickr.items.append((key, now, pc.name))
            if self.rng.random() >= self.lose_answer:
                f.status = "uploaded"
                self.say(pc, now, "done", key)
            return False
        # interrupted, or the answer was lost: look for it before ever sending again
        f.lost = now if f.lost is None else f.lost
        after = -1 if not self.new or key not in self.decisions else self.decisions[key]
        if self.flickr.found(key, now, after):
            f.status = "uploaded"
            self.say(pc, now, "done", key)
        elif now - f.lost >= RECOVER:
            self.say(pc, now, "fail", key)
            self.release(pc, key, now)
            f.status = "queued"
        return False

    def back(self, pc, key, f, now):
        """A failed try: wait and send again. The claim keeps its place."""
        f.status, f.not_before, f.t = "claimed", now + 15, now
        self.say(pc, now, "fail", key)

    # ---- trouble

    def interrupt(self, pc, now):
        """Sleep, shutdown or crash: a send under way stops, and Flickr may or may not have it."""
        for key, f in pc.files.items():
            if f.status == "uploading" and f.sending is not None:
                if f.sending - now <= STEP and self.rng.random() < 0.5:
                    self.flickr.items.append((key, now, pc.name))
                f.sending, f.ready = None, False

    def sleep(self, pc, now, minutes):
        self.interrupt(pc, now)
        pc.asleep_until = now + minutes

    def restore(self, pc, now):
        """The database goes back to the last backup; the history in the shared folder is replayed."""
        if pc.backup is None:
            return
        self.interrupt(pc, now)
        pc.files = copy.deepcopy(pc.backup)
        for f in pc.files.values():
            f.ready, f.sending = False, None
        for x in pc.own:
            if x["kind"] == "done":
                pc.files[x["key"]].status = "uploaded"

    def upload_anyway(self, now, key):
        self.decisions[key] = now
        for pc in self.pcs:
            f = pc.files.get(key)
            if f and f.status in ("skipped", "uploaded", "deferred"):
                f.status = "queued"

    def run(self, events=()):
        events = sorted(events, key=lambda e: e[0])
        i = 0
        for now in range(0, END, STEP):
            while i < len(events) and events[i][0] <= now:
                events[i][1](self, now)
                i += 1
            for pc in self.pcs:
                self.sync(pc, now)
                self.step(pc, now)
        return self.result()

    def result(self):
        twice = nobody = 0
        for key in self.keys:
            sent = [t for k, t, _c in self.flickr.items if k == key]
            decided = self.decisions.get(key)
            before = [t for t in sent if decided is None or t <= decided]
            after = [t for t in sent if decided is not None and t > decided]
            twice += len(before) > 1 or len(after) > 1
            able = any(key in pc.files and not pc.gone and pc.paused_until <= END - 2 * DAY
                       and pc.unplugged.get(key, 0) <= END - 2 * DAY for pc in self.pcs)
            # after "Upload anyway", a copy sent while the choice was being made also counts
            nobody += able and not sent
        return twice, nobody


# --------------------------------------------------------------------------- scripted cases

def gone(i):
    def event(w, now):
        w.interrupt(w.pcs[i], now)
        w.pcs[i].gone = True
    return event


def sleep(i, minutes):
    return lambda w, now: w.sleep(w.pcs[i], now, minutes)


def pause(i, minutes):
    return lambda w, now: setattr(w.pcs[i], "paused_until", now + minutes)


def unplug(i, minutes):
    return lambda w, now: w.pcs[i].unplugged.update({k: now + minutes for k in w.pcs[i].files})


def stall(i, minutes):
    return lambda w, now: setattr(w.pcs[i], "stalled_until", now + minutes)


def backup(i):
    return lambda w, now: setattr(w.pcs[i], "backup", copy.deepcopy(w.pcs[i].files))


def restore(i):
    return lambda w, now: w.restore(w.pcs[i], now)


def anyway(w, now):
    w.upload_anyway(now, 0)


def cases():
    """name -> (events, settings) for one file held by both computers"""
    return {
        "both start together": ([], {}),
        "winner never comes back after claiming": ([(10, gone(0))], {}),
        "two paused computers renew past each other": (
            [(0, sleep(1, 60)), (10, pause(0, 6 * HOUR - 10)), (70, pause(1, 6 * HOUR - 70))], {}),
        "winner stops for good mid-upload": ([(20, gone(0))], {"slow": 3 * HOUR}),
        "one sleeps 7 h with a claim, other wakes later": (
            [(5, sleep(0, 7 * HOUR)), (10, sleep(1, 6 * HOUR))], {}),
        "sleeps 2 days, then wakes": ([(5, sleep(0, 2 * DAY))], {}),
        "retries for hours": ([], {"fail": 0.97}),
        "winner's login rejected for good": ([(5, pause(0, END))], {}),
        "winner's drive unplugged for good": ([(5, unplug(0, END))], {}),
        "upload takes 30 h": ([], {"slow": 30 * HOUR}),
        "answer lost": ([], {"lose": 1.0}),
        "restore from a backup": ([(5, backup(0)), (3 * HOUR, restore(0))], {}),
        "Upload anyway, second computer back a day later": (
            [(0, sleep(1, DAY)), (2 * HOUR, anyway)], {}),
        "Upload anyway on a file already sent": ([(8 * HOUR, anyway)], {}),
    }


def run_case(rules, events, settings, seed):
    w = World(rules, [0], random.Random(seed))
    w.fail = settings.get("fail", 0.0)
    w.lose_answer = settings.get("lose", 0.0)
    if "slow" in settings:
        w.slow = {("A", 0): settings["slow"], ("B", 0): settings["slow"]}
    if w.fail:  # the failures stop in time for the file to get through
        events = events + [(QUIET, lambda w, now: setattr(w, "fail", 0.0))]
    return w.run(events)


# --------------------------------------------------------------------------- random runs

def random_run(rules, seed, stalls=False):
    rng = random.Random(seed)
    keys = list(range(6))
    holds = {"A": [k for k in keys if k != 5], "B": [k for k in keys if k != 4]}
    w = World(rules, keys, random.Random(seed + 1), holds)
    w.fail, w.lose_answer = rng.choice((0.0, 0.1, 0.6)), rng.choice((0.0, 0.1))
    for pc in w.pcs:
        for k in pc.files:
            if rng.random() < 0.15:
                w.slow[(pc.name, k)] = rng.randrange(1, 20) * HOUR
    events = [(rng.randrange(0, QUIET), backup(0))]
    for _ in range(rng.randrange(0, 9)):
        at, i, length = rng.randrange(0, QUIET - 2 * DAY), rng.randrange(2), rng.choice((30, 5 * HOUR, 7 * HOUR, DAY, 2 * DAY))
        kinds = [sleep(i, length), pause(i, length), unplug(i, length), restore(i)]
        if stalls:
            kinds = [stall(i, length), sleep(i, length)]
        events.append((at, rng.choice(kinds)))
    if rng.random() < 0.2:
        events.append((rng.randrange(0, QUIET - 2 * DAY), gone(rng.randrange(2))))
    if rng.random() < 0.3:
        events.append((rng.randrange(0, QUIET - 2 * DAY), anyway))
    events.append((QUIET, lambda w, now: (setattr(w, "fail", 0.0), setattr(w, "lose_answer", 0.0))))
    result = w.run(events)
    return result + (w.fired,)


def main(runs=3000):
    every = ("old", "new", "new+check")
    print("%-50s %-16s %-16s %-16s" % (("scripted case (one file on both computers)",) + every))
    for name, (events, settings) in cases().items():
        out = []
        for rules in every:
            twice = nobody = 0
            for seed in range(20):
                a, b = run_case(rules, events, settings, seed)
                twice, nobody = twice or a, nobody or b
            out.append(" + ".join(w for w, bad in (("TWICE", twice), ("NOBODY", nobody)) if bad) or "ok")
        print("%-50s %-16s %-16s %-16s" % ((name,) + tuple(out)))
    for title, stalls in (("sleep, pause, unplug, restore, one gone", False), ("Google Drive stops syncing", True)):
        print("\n%d random runs of 6 files: %s" % (runs, title))
        for rules in every:
            res = [random_run(rules, s, stalls) for s in range(runs)]
            print("  %-9s runs with a file sent twice %d, with a file nobody sent %d, check fired %d" % (
                rules, sum(1 for r in res if r[0]), sum(1 for r in res if r[1]), sum(1 for r in res if r[2])))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3000)
