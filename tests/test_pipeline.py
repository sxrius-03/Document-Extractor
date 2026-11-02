import os
import shutil
import tempfile
import unittest
import zipfile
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


class TestDocxFlowRunner(unittest.TestCase):
    """Fluxo docx no runner: recusa formato errado antes do worker e leva o
    fluxo e o destino na tarefa."""

    def setUp(self):
        self.runner = ExtractionRunner()
        self.done = []
        self.runner.finished.connect(self.done.append)
        self.tmp = tempfile.mkdtemp(prefix="de_runner_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_runner_rejects_wrong_flow_file(self):
        docx = os.path.join(self.tmp, "a.docx")
        with zipfile.ZipFile(docx, "w") as archive:
            archive.writestr("word/document.xml", "<x/>")
        self.runner.start(docx, flow="docx")
        self.assertFalse(self.done[0]["success"])
        self.assertIn("neste fluxo", self.done[0]["error"])
        self.assertIsNone(self.runner._proc)

    def test_runner_forwards_flow_in_task_cfg(self):
        pdf = os.path.join(self.tmp, "a.pdf")
        with open(pdf, "wb") as handle:
            handle.write(b"%PDF-1.7\n")
        sent = []

        class FakeTaskQueue:
            def put(self, item):
                sent.append(item)

        self.runner._ensure_worker = lambda: None
        self.runner._task_queue = FakeTaskQueue()
        self.runner.start(pdf, {"docx_target": "x.docx",
                                "formula_enrichment": False}, flow="docx")
        self.assertEqual(sent[0][3]["flow"], "docx")
        self.assertEqual(sent[0][3]["docx_target"], "x.docx")
        self.assertIs(sent[0][3]["ocr"], True)


if __name__ == "__main__":
    unittest.main()
