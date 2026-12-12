"""The Restart and Quit buttons in Settings (decision #125): they only ask for the orderly close; nothing is killed."""
import threading
import unittest

import support  # noqa: F401  (makes the repository importable)

from flickrsync import __main__ as M
from flickrsync import views
from test_backuptab import TabData


class Buttons(TabData):
    def test_restart_asks_for_the_orderly_close_and_the_page_is_told(self):
        self.assertIsNone(views.app_section(self.svc)["ending"])
        status, body = self.call("POST", "/api/restart", {})
        self.assertEqual((status, body["ending"]), (200, "restart"))
        self.assertTrue(self.svc.restart_ready.is_set())
        self.assertFalse(self.svc.quit_ready.is_set())
        app = views.app_section(self.svc)
        self.assertEqual((app["ending"], app["restart_pending"]), ("restart", True))

    def test_quit_asks_for_a_final_close(self):
        status, body = self.call("POST", "/api/quit", {})
        self.assertEqual((status, body["ending"]), (200, "quit"))
        self.assertTrue(self.svc.quit_ready.is_set())
        self.assertFalse(self.svc.restart_ready.is_set())  # so no new copy is started

    def test_a_restart_after_quit_does_not_undo_it(self):
        self.call("POST", "/api/quit", {})
        self.call("POST", "/api/restart", {})
        self.assertEqual(views.app_section(self.svc)["ending"], "quit")
        self.assertFalse(self.svc.restart_ready.is_set())


class Identity(TabData):
    """The banner's two buttons (decision #213)."""

    def test_the_choice_reaches_the_service_and_nothing_to_answer_is_refused(self):
        asked = []
        self.svc.answer_moved = lambda choice, now: asked.append(choice) or choice == "same"
        self.assertEqual(self.call("POST", "/api/identity", {"choice": "same"})[0], 200)
        self.assertEqual(self.call("POST", "/api/identity", {"choice": "nonsense"})[0], 400)
        self.assertEqual(self.call("POST", "/api/identity", [1])[0], 400)
        self.assertEqual(asked, ["same", "nonsense", None])


class RunLoop(unittest.TestCase):
    def test_the_waiting_loop_ends_when_quit_is_asked(self):
        services = type("S", (), {})()
        services.restart_ready = threading.Event()
        services.quit_ready = threading.Event()
        services.quit_ready.set()
        stop = threading.Event()
        timer = threading.Timer(5, stop.set)  # a safety net: the loop must not need it
        timer.start()
        self.addCleanup(timer.cancel)
        M._wait_for_end(services, stop)
        self.assertFalse(stop.is_set())


if __name__ == "__main__":
    unittest.main()
