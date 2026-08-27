import io
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

import engines.parser as parser
from main import MainWindow

_app = QApplication.instance() or QApplication([])


class TestMarkdownIsWrittenToDisk(unittest.TestCase):
    """O .md tinha de ser salvo pela thread do Flask, que morreu na Fase 3.
    Sem estes testes, extrair um PDF nao produz arquivo nenhum."""

    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="de_md_")
        self.cfg = os.path.join(self.out, "config.json")
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"device": "cpu", "md_path": self.out, "img_path": "",
                       "num_threads": 1, "ocr_enabled": False,
                       "tesseract_path": "", "ocr_language": "por"}, f)
        self.patcher = patch.object(parser, "CONFIG_PATH", self.cfg)
        self.patcher.start()
        self.window = MainWindow()
        self.window.runner.start = lambda _path, config_override=None: None

    def tearDown(self):
        self.patcher.stop()
        shutil.rmtree(self.out, ignore_errors=True)

    def _finish(self, result):
        self.window.queue_table.add_files(["C:/docs/relatorio.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit(result)

    def test_success_writes_a_markdown_file(self):
        self._finish({"type": "result", "success": True, "text": "# titulo\n\ncorpo"})
        self.assertTrue(os.path.exists(os.path.join(self.out, "relatorio.md")))

    def test_written_file_holds_the_extracted_text(self):
        self._finish({"type": "result", "success": True, "text": "# titulo\n\ncorpo"})
        with io.open(os.path.join(self.out, "relatorio.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "# titulo\n\ncorpo")

    def test_non_ascii_content_survives_the_round_trip(self):
        self._finish({"type": "result", "success": True,
                      "text": "# Incidencia de espectros\n\nAraujo — feijao ç ã"})
        with io.open(os.path.join(self.out, "relatorio.md"), encoding="utf-8") as f:
            self.assertIn("Araujo — feijao ç ã", f.read())

    def test_failure_writes_nothing(self):
        self._finish({"type": "result", "success": False, "error": "boom"})
        self.assertEqual(os.listdir(self.out), ["config.json"])

    def test_saved_path_is_logged(self):
        self._finish({"type": "result", "success": True, "text": "# t"})
        self.assertIn("relatorio.md", self.window.log_console.toPlainText())

    def test_unwritable_md_path_surfaces_an_error_instead_of_crashing(self):
        # md_path apontando para um ARQUIVO: pasta que so nao existe agora e
        # criada (a arvore espelhada depende disso), entao nao serve de caso
        blocker = os.path.join(self.out, "bloqueio")
        io.open(blocker, "w", encoding="utf-8").close()
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"device": "cpu", "md_path": blocker,
                       "img_path": "", "num_threads": 1, "ocr_enabled": False,
                       "tesseract_path": "", "ocr_language": "por"}, f)
        self._finish({"type": "result", "success": True, "text": "# t"})
        self.assertIn("erro", self.window.log_console.toPlainText().lower())


class TestProgressOnShortDocuments(unittest.TestCase):
    """PDF com <=20 paginas pula o loop de chunks, entao nao emitia progresso
    nenhum e a barra ficava parada em 0% ate o fim."""

    def test_short_document_still_reports_progress(self):
        events = []
        with patch.object(parser, "check_docling", return_value=False):
            parser.parse_document("C:/docs/a.pdf", on_event=events.append)
        progress = [e for e in events if e["type"] == "progress"]
        self.assertTrue(progress, "nenhum evento de progresso emitido")
        self.assertEqual(progress[-1]["current"], progress[-1]["total"])


if __name__ == "__main__":
    unittest.main()


class TestMirroredSaveFromTheWindow(unittest.TestCase):
    """A fila da GUI respeita a arvore da pasta de origem, igual ao lote."""

    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="de_mdout_")
        self.src = tempfile.mkdtemp(prefix="de_mdsrc_")
        self.addCleanup(shutil.rmtree, self.out, True)
        self.addCleanup(shutil.rmtree, self.src, True)
        os.makedirs(os.path.join(self.src, "Unidade I"))
        self.nested = os.path.join(self.src, "Unidade I", "aula.pdf")
        open(self.nested, "w").close()

        self.cfg = os.path.join(self.out, "config.json")
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"device": "cpu", "md_path": self.out, "num_threads": 1,
                       "ocr_enabled": False, "tesseract_path": "",
                       "ocr_language": "por"}, f)
        self.patchers = [patch.object(parser, "CONFIG_PATH", self.cfg),
                         patch("config_schema.CONFIG_PATH", self.cfg)]
        for patcher in self.patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

        self.window = MainWindow()
        self.started = []
        self.window.runner.start = lambda path, config_override=None: \
            self.started.append((path, config_override))

    def _run_nested(self):
        self.window.queue_table.add_files([(self.nested, self.src)])
        self.window.process_queue()
        self.window.runner.finished.emit(
            {"type": "result", "success": True, "text": "# aula"})

    def test_markdown_lands_in_the_mirrored_subfolder(self):
        self._run_nested()
        self.assertTrue(os.path.exists(
            os.path.join(self.out, "Unidade I", "aula.md")))

    def test_worker_receives_the_mirrored_md_path_so_images_follow(self):
        self.window.queue_table.add_files([(self.nested, self.src)])
        self.window.process_queue()
        self.assertEqual(self.started[0][1]["md_path"],
                         os.path.join(self.out, "Unidade I"))

    def test_file_without_root_still_lands_flat(self):
        self.window.queue_table.add_files(["C:/docs/solto.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit(
            {"type": "result", "success": True, "text": "# solto"})
        self.assertTrue(os.path.exists(os.path.join(self.out, "solto.md")))
