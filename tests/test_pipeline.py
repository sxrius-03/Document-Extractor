import os
import unittest
from multiprocessing import Queue

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pipeline import ExtractionRunner

_app = QApplication.instance() or QApplication([])


class TestExtractionRunner(unittest.TestCase):
    def setUp(self):
        self.runner = ExtractionRunner()
        self.events = []
        self.done = []
        self.runner.event_received.connect(self.events.append)
        self.runner.finished.connect(self.done.append)

    def test_drain_routes_log_events(self):
        q = Queue()
        q.put({"type": "log", "level": "info", "message": "oi"})
        self.runner._queue = q
        self.runner._drain()
        self.assertEqual(len(self.events), 1)

    def test_drain_on_empty_queue_is_a_no_op(self):
        self.runner._queue = Queue()
        self.runner._drain()          # nao pode levantar queue.Empty
        self.assertEqual(self.events, [])

    def test_drain_without_a_queue_is_a_no_op(self):
        self.runner._drain()
        self.assertEqual(self.events, [])

    def test_result_event_emits_finished(self):
        q = Queue()
        q.put({"type": "result", "success": True, "text": "# doc"})
        self.runner._queue = q
        self.runner._drain()
        self.assertEqual(len(self.done), 1)
        self.assertTrue(self.done[0]["success"])

    def test_result_is_not_routed_as_a_plain_event(self):
        q = Queue()
        q.put({"type": "result", "success": True})
        self.runner._queue = q
        self.runner._drain()
        self.assertEqual(self.events, [])

    def test_runner_stops_after_result(self):
        q = Queue()
        q.put({"type": "result", "success": True})
        self.runner._queue = q
        self.runner._drain()
        self.assertFalse(self.runner.is_running())

    def test_cancel_without_a_process_is_safe(self):
        self.runner.cancel()
        self.assertFalse(self.runner.is_running())


if __name__ == "__main__":
    unittest.main()
