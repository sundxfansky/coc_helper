"""Docker guest identities, per-guest storage and live worker admission."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from serve import CompositionLibrary, LiveOrders
from guest_sessions import GuestSessions
from live_battle import ACTIVE_IDLE_SECONDS, PAUSED_IDLE_SECONDS, QUEUE_IDLE_SECONDS, LiveBattles
from localization import MessageError
from serve_intl import live_capacity
from test_live_clock import Clock, Pool


class Guests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = CompositionLibrary.__new__(CompositionLibrary)
        self.library.path = Path(folder.name)
        self.library.local = {"builder": {}, "capital": {}}
        self.library.describe = lambda record, village: record
        self.sessions = GuestSessions(self.library)

    def test_authenticated_cookie_is_stable_across_pages_and_restarts(self):
        first, cookie = self.sessions.page({"X-Forwarded-Proto": "https"})
        second, plain = self.sessions.page({})
        self.assertNotEqual(first, second)
        self.assertIn("; Secure", cookie)
        self.assertNotIn("; Secure", plain)
        self.assertIn("HttpOnly; SameSite=Lax", cookie)
        headers = {"Cookie": "playground_language=fr; " + cookie.split(";")[0]}
        restored = GuestSessions(self.library)
        self.assertEqual(first, restored.require(headers))
        self.assertEqual(first, restored.page(headers)[0])
        self.assertEqual((restored.root / ".signing-key").stat().st_mode & 0o777, 0o600)
        for other in [{}, {"Cookie": cookie.replace(first, second)}, {"Cookie": cookie.split(".")[0]},
                      {**headers, "X-COCHelper-Guest": second}]:
            with self.assertRaises(MessageError) as caught:
                restored.require(other)
            self.assertEqual(caught.exception.key, "guest_expired")
        self.assertNotEqual(restored.page({"Cookie": cookie.replace(first, second)})[0], second)

    def test_libraries_never_expose_legacy_or_another_guest_even_given_an_id(self):
        owner, _ = self.sessions.page({})
        other, _ = self.sessions.page({})
        for village in ("home", "builder", "capital"):
            payload = {"village": village, "name": "Training", "document": {}}
            old = self.library.save(payload)
            first = self.sessions.save(owner, payload)
            self.assertEqual(self.sessions.armies(owner).list(village), [first])
            self.assertEqual(self.sessions.armies(other).list(village), [])
            for identity in [old["id"], first["id"]]:
                with self.assertRaises(MessageError):
                    self.sessions.save(other, dict(payload, id=identity, owner=owner))
            self.assertEqual(self.library.list(village), [old])
            self.assertEqual(self.sessions.armies(owner).list(village), [first])
        with self.assertRaises(MessageError):
            self.sessions.armies("../other")

    def test_quota_allows_overwrite_and_is_independent_between_guests(self):
        a, _ = self.sessions.page({})
        b, _ = self.sessions.page({})
        payload = {"name": "Test", "document": {}}
        with patch("guest_sessions.MAX_ARMIES", 1):
            item = self.sessions.save(a, payload)
            with self.assertRaises(MessageError):
                self.sessions.save(a, payload)
            self.sessions.save(b, payload)
            self.sessions.save(a, dict(payload, id=item["id"], name="Updated"))
        self.assertEqual(self.sessions.armies(a).list()[0]["name"], "Updated")
        self.assertEqual(self.sessions.armies(b).list()[0]["name"], "Test")

    def test_docker_capacity_limits(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(live_capacity(), 2)
            for value in ("0", "-1", "1.5", "9", "256"):
                os.environ["COCHELPER_LIVE_SLOTS"] = value
                with self.assertRaises(ValueError):
                    live_capacity()
            os.environ["COCHELPER_LIVE_SLOTS"] = "1"
            self.assertEqual(live_capacity(), 1)


class Admission(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.manager = LiveBattles(self.clock, slots=2)
        self.addCleanup(self.manager.close)
        # Advance deterministically except in the independent clocks test.
        self.manager.drive = self.manager.stopped.wait
        self.pools = {}

    def start(self, owner, pool=None):
        pool = pool or Pool()
        pool.live_available = True
        self.pools[owner] = pool
        with patch("armies.troop_info", return_value=("Yeti", 9, True)):
            orders = LiveOrders({"format_version": 1, "units": [{"source_id": 4000053, "level": 9, "count": 1}]}, None)
        return self.manager.start(pool, {"end_tick": 11250, "cmd": []}, {}, orders, owner=owner)

    def step(self, owner, state, **request):
        return self.manager.step(state["id"], request, owner)

    def denied(self, key, fn, *args, **kwargs):
        with self.assertRaises(MessageError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.key, key)

    def test_fifo_no_leapfrogging_and_one_place_per_guest(self):
        a, b = self.start("a"), self.start("b")
        c, d = self.start("c"), self.start("d")
        self.assertEqual([a["status"], b["status"]], ["preparing"] * 2)
        self.assertEqual([c["position"], d["position"]], [1, 2])
        self.assertFalse(self.pools["c"].active)
        self.denied("live_guest_busy", self.start, "a")
        self.denied("live_guest_busy", self.start, "d")
        self.denied("live_missing", self.step, "b", a, control="close")
        self.denied("live_missing", self.step, "a", c, control="close")
        self.denied("live_missing", self.manager.get, a["id"], "b")
        self.denied("order_values", self.step, "c", c, control="finish")
        self.assertEqual(self.manager.counts(), {"liveBusy": True, "liveActive": 2, "liveWaiting": 2, "liveSlots": 2})
        self.step("b", b, control="close")
        self.assertEqual(self.start("e")["position"], 3)
        self.assertEqual(self.step("d", d), d)
        admitted = self.step("c", c)
        self.assertEqual(admitted["id"], c["id"])
        self.assertEqual(admitted["status"], "preparing")
        self.assertTrue(self.pools["c"].active)
        self.assertEqual(self.step("d", d)["position"], 1)
        self.assertEqual(self.step("d", d, control="close")["status"], "closed")
        self.denied("live_missing", self.step, "d", d)

    def test_finish_releases_worker_but_only_owner_can_read_the_recording(self):
        a, b, c = [self.start(kind) for kind in "abc"]
        self.step("a", a, control="finish")
        self.assertFalse(self.pools["a"].active)
        self.assertEqual(self.step("c", c)["status"], "preparing")
        self.denied("live_missing", self.manager.get, a["id"], "b")
        self.manager.get(a["id"], "a").recording()
        self.step("b", b, control="close")
        self.step("c", c, control="close")
        self.assertFalse(self.manager.busy())

    def test_abandoned_queue_paused_and_running_leases_expire(self):
        a, b, c = [self.start(kind) for kind in "abc"]
        self.step("b", b, action={"kind": "troop", "source_id": 4000053, "x": 1, "y": 1})
        self.assertEqual(self.step("b", b, control="pause")["status"], "paused")
        self.clock.advance(QUEUE_IDLE_SECONDS + 1)
        self.denied("live_missing", self.step, "c", c)
        self.clock.advance(ACTIVE_IDLE_SECONDS)
        for battle in self.manager.sweep():
            self.manager.advance(battle)
        self.denied("live_missing", self.step, "a", a)
        self.assertFalse(self.pools["a"].active)
        self.assertTrue(self.pools["b"].active)
        self.clock.advance(PAUSED_IDLE_SECONDS + 1)
        for battle in self.manager.sweep():
            self.manager.advance(battle)
        self.assertFalse(self.pools["b"].active)
        self.assertFalse(self.manager.busy())

    def test_queue_limit_and_legacy_single_user(self):
        self.start(None)
        self.denied("live_busy", self.start, None)
        self.start("a")
        with patch("live_battle.MAX_WAITING", 1):
            self.start("b")
            self.denied("live_queue_full", self.start, "c")

    def test_stalled_lease_does_not_hold_dispatch_lock_cancel_during_admission(self):
        entered, resume = Event(), Event()

        class SlowPool(Pool):
            @contextmanager
            def session(self, document):
                entered.set()
                self.assert_resumed = resume.wait(5)
                with super().session(document) as session:
                    yield session

        a, b = self.start("a"), self.start("b")
        c = self.start("c", SlowPool())
        self.step("a", a, control="close")
        with ThreadPoolExecutor(1) as executor:
            pending = executor.submit(self.step, "c", c)
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.step("b", b)["status"], "preparing")
                self.assertEqual(self.manager.counts()["liveActive"], 2)
                self.step("c", c, control="close")
            finally:
                resume.set()
            self.denied("live_missing", pending.result)
        self.assertTrue(self.pools["c"].assert_resumed)
        self.assertFalse(self.pools["c"].active)
        self.assertEqual(self.manager.counts()["liveActive"], 1)

    def test_failed_native_open_releases_reservation(self):
        failing = Pool()
        failing.active = True
        with self.assertRaises(AssertionError):
            self.start("a", failing)
        self.assertFalse(self.manager.busy())
        self.assertEqual(self.start("a")["status"], "preparing")

    def test_slow_battle_does_not_block_other_clock(self):
        self.manager.drive = LiveBattles.drive.__get__(self.manager)
        a, b = self.start("a"), self.start("b")
        delay, progressed, release = Event(), Event(), Event()
        original = self.manager.get(b["id"], "b").advance

        def slow(now):
            delay.set()
            release.wait(4)

        def fast(now):
            if delay.is_set():
                progressed.set()
            original(now)

        self.manager.get(a["id"], "a").advance = slow
        self.manager.get(b["id"], "b").advance = fast
        try:
            self.assertTrue(progressed.wait(2))
        finally:
            release.set()
