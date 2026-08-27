import io
import json
import os
import shutil
import tempfile
import unittest
from queue import Queue
from unittest.mock import patch

from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QDropEvent
from PyQt6.QtWidgets import QApplication

import engines.parser as parser
from main import MainWindow

_app = QApplication.instance() or QApplication([])


def _drop(table, paths):
    """Dispara um QDropEvent de verdade, em vez de chamar add_files."""
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
    event = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime,
                       Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    table.dropEvent(event)
    return event.isAccepted()


class TestEndToEndFlow(unittest.TestCase):
    """O que nenhuma task individual cobre: drop -> fila -> processo ->
    eventos -> console -> progresso -> resultado -> arquivo em disco."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_e2e_")
        self.cfg = os.path.join(self.dir, "config.json")
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"device": "cpu", "md_path": self.dir, "img_path": "",
                       "num_threads": 1, "ocr_enabled": False,
                       "tesseract_path": "", "ocr_language": "por"}, f)
        self.patcher = patch.object(parser, "CONFIG_PATH", self.cfg)
        self.patcher.start()
        self.window = MainWindow()
        self.started = []
        self.window.runner.start = (
            lambda path, config_override=None: self.started.append(path))

    def tearDown(self):
        self.patcher.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def _drain(self, events):
        # queue.Queue, e nao multiprocessing.Queue: a segunda entrega por uma
        # thread alimentadora, entao o get_nowait logo apos o put as vezes ve
        # fila vazia e o teste falha sozinho. Aqui nao ha processo filho para
        # atravessar, so o formato dos eventos.
        q = Queue()
        for event in events:
            q.put(event)
        self.window.runner._queue = q
        self.window.runner._drain()

    def test_drop_filters_by_format_before_anything_else(self):
        accepted = _drop(self.window.queue_table,
                         ["C:/docs/a.pdf", "C:/docs/notas.txt"])
        self.assertTrue(accepted)
        self.assertEqual(self.window.queue_table.rowCount(), 1)

    def test_full_event_sequence_updates_the_ui(self):
        _drop(self.window.queue_table, ["C:/docs/a.pdf"])
        self.window.process_queue()
        self._drain([
            {"type": "log", "level": "info", "message": "Iniciando a.pdf"},
            {"type": "progress", "current": 20, "total": 40},
            {"type": "log", "level": "warn", "message": "Caiu para CPU"},
            {"type": "result", "success": True, "text": "# doc"},
        ])
        text = self.window.log_console.toPlainText()
        self.assertIn("Iniciando a.pdf", text)
        self.assertIn("Caiu para CPU", text)
        self.assertEqual(self.window.progress_bar.value(), 50)
        self.assertIn("concluida", text)

    def test_queue_row_reaches_done_and_the_file_lands_on_disk(self):
        _drop(self.window.queue_table, ["C:/docs/relatorio.pdf"])
        self.window.process_queue()
        self._drain([{"type": "result", "success": True, "text": "# titulo"}])

        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Done")
        target = os.path.join(self.dir, "relatorio.md")
        self.assertTrue(os.path.exists(target))
        with io.open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), "# titulo")

    def test_worker_failure_surfaces_the_real_message(self):
        _drop(self.window.queue_table, ["C:/docs/a.pdf"])
        self.window.process_queue()
        self._drain([{"type": "result", "success": False,
                      "error": "Worker crashed: std::bad_alloc"}])
        self.assertIn("std::bad_alloc", self.window.log_console.toPlainText())
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Failed")

    def test_a_failed_file_leaves_no_markdown_behind(self):
        _drop(self.window.queue_table, ["C:/docs/a.pdf"])
        self.window.process_queue()
        self._drain([{"type": "result", "success": False, "error": "boom"}])
        self.assertEqual(os.listdir(self.dir), ["config.json"])

    def test_batch_runs_every_file_even_when_one_fails(self):
        _drop(self.window.queue_table,
              ["C:/docs/a.pdf", "C:/docs/b.docx", "C:/docs/c.pptx"])
        self.window.process_queue()
        self._drain([{"type": "result", "success": True, "text": "# a"}])
        self._drain([{"type": "result", "success": False, "error": "boom"}])
        self._drain([{"type": "result", "success": True, "text": "# c"}])

        self.assertEqual(len(self.started), 3)
        statuses = [self.window.queue_table.item(r, 1).text()
                    for r in range(self.window.queue_table.rowCount())]
        self.assertEqual(statuses, ["Done", "Failed", "Done"])
        self.assertEqual(sorted(os.listdir(self.dir)),
                         ["a.md", "c.md", "config.json"])

    def test_buttons_return_to_rest_after_the_batch(self):
        _drop(self.window.queue_table, ["C:/docs/a.pdf"])
        self.window.process_queue()
        self._drain([{"type": "result", "success": True, "text": "# a"}])
        self.assertTrue(self.window.btn_process.isEnabled())
        self.assertFalse(self.window.btn_cancel.isEnabled())


if __name__ == "__main__":
    unittest.main()
