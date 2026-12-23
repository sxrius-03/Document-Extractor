import glob
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel

from config_schema import DEFAULT_CONFIG, FLOW_DOCX, FLOW_MD
from main import MainWindow

_app = QApplication.instance() or QApplication([])


class TestMainWindow(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()

    def test_right_panel_holds_queue_console_and_progress(self):
        self.assertIsNotNone(self.window.queue_table)
        self.assertIsNotNone(self.window.log_console)
        self.assertIsNotNone(self.window.progress_bar)

    def test_placeholder_label_is_gone(self):
        texts = [lbl.text() for lbl in self.window.right_panel.findChildren(QLabel)]
        self.assertNotIn("Drop files to start extraction", texts)

    def test_log_events_reach_the_console(self):
        self.window.runner.event_received.emit(
            {"type": "log", "level": "info", "message": "chegou"})
        self.assertIn("chegou", self.window.log_console.toPlainText())

    def test_progress_events_move_the_bar(self):
        self.window.runner.event_received.emit(
            {"type": "progress", "current": 20, "total": 40})
        self.assertEqual(self.window.progress_bar.value(), 50)

    def test_progress_events_do_not_pollute_the_console(self):
        self.window.runner.event_received.emit(
            {"type": "progress", "current": 20, "total": 40})
        self.assertEqual(self.window.log_console.toPlainText(), "")

    def test_zero_total_progress_does_not_crash(self):
        self.window.runner.event_received.emit(
            {"type": "progress", "current": 0, "total": 0})
        self.assertEqual(self.window.progress_bar.value(), 0)

    def test_dropping_files_marks_them_queued(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Queued")

    def test_settings_panel_survived_the_left_panel(self):
        self.assertIsNotNone(self.window.settings_panel)

    def test_progress_bar_starts_at_zero_not_minus_one(self):
        # QProgressBar nasce com -1; o valor inicial e 0 explicito (main.py).
        self.assertEqual(self.window.progress_bar.value(), 0)

    def test_flow_hint_label_wraps_instead_of_forcing_min_width(self):
        # DECORATIVE-SUSPECT (licoes-projetos/document-extractor.md:199):
        # QLabel esticada sem wordWrap impoe a largura do texto inteiro.
        self.assertTrue(self.window.lbl_flow_hint.wordWrap())

    def test_splitter_seeds_40_60_at_startup(self):
        """DECORATIVE-SUSPECT (licoes-projetos/document-extractor.md:158):
        setStretchFactor sozinho entrega ~54/46; quem semeia o 40/60 inicial
        e setSizes depois dos stretch factors. Em processo separado com
        QT_QPA_FONTDIR: offscreen sem fontes mede sizeHint errado (tofu) e a
        razao medida nao vale nada."""
        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        fontdir = "C:/Windows/Fonts"
        if os.path.isdir(fontdir):
            env["QT_QPA_FONTDIR"] = fontdir
        code = (
            "import os\n"
            "os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')\n"
            "from PyQt6.QtWidgets import QApplication\n"
            "app = QApplication([])\n"
            "from main import MainWindow\n"
            "w = MainWindow()\n"
            "w.show()\n"
            "for _ in range(3):\n"
            "    app.processEvents()\n"
            "s = w.splitter.sizes()\n"
            "print(s[0], s[1])\n"
        )
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True,
            env=env, cwd=repo_root, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        left, right = (int(part) for part in result.stdout.strip().split())
        self.assertGreater(left + right, 0)
        self.assertAlmostEqual(left / (left + right), 0.4, delta=0.03)


class TestQueueProcessing(unittest.TestCase):
    """O disparo da fila. Sem isto o runner existe mas nada o aciona."""

    def setUp(self):
        self.window = MainWindow()
        self.started = []
        # nao sobe processo de verdade: o que se testa e o roteamento da fila
        self.window.runner.start = (
            lambda path, config_override=None: self.started.append(path))

    def test_start_button_exists(self):
        self.assertIsNotNone(self.window.btn_process)

    def test_processing_an_empty_queue_does_nothing(self):
        self.window.process_queue()
        self.assertEqual(self.started, [])

    def test_processing_starts_the_first_queued_file(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf", "C:/docs/b.pdf"])
        self.window.process_queue()
        self.assertEqual(self.started, ["C:/docs/a.pdf"])

    def test_running_row_is_marked(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Running")

    def test_success_marks_the_row_done(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit({"type": "result", "success": True})
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Done")

    def test_failure_marks_the_row_failed(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit(
            {"type": "result", "success": False, "error": "std::bad_alloc"})
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Failed")

    def test_queue_advances_to_the_next_file(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf", "C:/docs/b.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit({"type": "result", "success": True})
        self.assertEqual(self.started, ["C:/docs/a.pdf", "C:/docs/b.pdf"])

    def test_a_failure_does_not_stop_the_rest_of_the_queue(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf", "C:/docs/b.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit(
            {"type": "result", "success": False, "error": "boom"})
        self.assertEqual(self.started, ["C:/docs/a.pdf", "C:/docs/b.pdf"])

    def test_queue_stops_after_the_last_file(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit({"type": "result", "success": True})
        self.assertEqual(len(self.started), 1)


class TestCancel(unittest.TestCase):
    """cancel() existia e tinha teste, mas nada na UI o alcancava."""

    def setUp(self):
        self.window = MainWindow()
        self.started = []
        self.canceled = []
        self.window.runner.start = (
            lambda path, config_override=None: self.started.append(path))
        self.window.runner.cancel = lambda: self.canceled.append(True)

    def test_cancel_button_exists(self):
        self.assertIsNotNone(self.window.btn_cancel)

    def test_cancel_is_disabled_while_nothing_runs(self):
        self.assertFalse(self.window.btn_cancel.isEnabled())

    def test_cancel_enables_once_processing_starts(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.assertTrue(self.window.btn_cancel.isEnabled())

    def test_process_is_disabled_while_running(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.assertFalse(self.window.btn_process.isEnabled())

    def test_cancel_terminates_the_process(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.btn_cancel.click()
        self.assertEqual(self.canceled, [True])

    def test_cancel_marks_the_running_row(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.btn_cancel.click()
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Canceled")

    def test_cancel_does_not_start_the_next_file(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf", "C:/docs/b.pdf"])
        self.window.process_queue()
        self.window.btn_cancel.click()
        self.assertEqual(self.started, ["C:/docs/a.pdf"])

    def test_cancel_restores_the_buttons(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.btn_cancel.click()
        self.assertTrue(self.window.btn_process.isEnabled())
        self.assertFalse(self.window.btn_cancel.isEnabled())

    def test_cancel_is_logged(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.btn_cancel.click()
        self.assertIn("cancel", self.window.log_console.toPlainText().lower())

    def test_buttons_reset_when_the_queue_finishes(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.runner.finished.emit({"type": "result", "success": True})
        self.assertTrue(self.window.btn_process.isEnabled())
        self.assertFalse(self.window.btn_cancel.isEnabled())

    def test_canceled_row_can_be_processed_again(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.process_queue()
        self.window.btn_cancel.click()
        self.window.process_queue()
        self.assertEqual(self.started, ["C:/docs/a.pdf", "C:/docs/a.pdf"])


if __name__ == "__main__":
    unittest.main()


class TestAddButton(unittest.TestCase):
    """Arrastar pasta ja funciona, mas nem todo mundo arrasta: o botao e o
    caminho descoberto por quem abre a janela sem saber que pode."""

    def setUp(self):
        self.window = MainWindow()
        self.tmp = tempfile.mkdtemp(prefix="de_add_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _file(self, name, content=b"%PDF-1.7\n"):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as handle:
            handle.write(content)
        return path

    def _menu_actions(self):
        return {action.text(): action
                for action in self.window.btn_add.menu().actions()}

    def test_add_menu_has_two_actions(self):
        self.assertEqual(set(self._menu_actions()), {"Arquivos…", "Pasta…"})
        self.assertFalse(hasattr(self.window, "btn_add_folder"))

    def test_add_menu_folder_action_calls_add_folder(self):
        with patch.object(self.window, "add_folder") as add_folder:
            self._menu_actions()["Pasta…"].trigger()
        add_folder.assert_called_once_with()

    def test_add_files_enqueues_chosen_files(self):
        pdfs = [self._file("a.pdf"), self._file("b.pdf")]
        with patch("main.QFileDialog.getOpenFileNames",
                   return_value=(pdfs, "")):
            self.window.add_files()
        self.assertEqual(self.window.queue_table.file_paths(), pdfs)
        self.assertIsNone(self.window.queue_table.root_for(pdfs[0]))

    def test_add_files_filter_lists_samsung_notes(self):
        with patch("main.QFileDialog.getOpenFileNames",
                   return_value=([], "")) as dialog:
            self.window.add_files()
        filter_text = dialog.call_args.args[3]
        self.assertIn("*.sdocx", filter_text)
        self.assertIn("*.spd", filter_text)

    def test_add_files_skips_unsupported_with_warning(self):
        pdf = self._file("a.pdf")
        txt = self._file("notas.txt", b"texto puro")
        with patch("main.QFileDialog.getOpenFileNames",
                   return_value=([pdf, txt], "")), \
             patch.object(self.window.log_console, "append_event") as log:
            self.window.add_files()
        self.assertEqual(self.window.queue_table.file_paths(), [pdf])
        warnings = [call.args[0] for call in log.call_args_list
                    if call.args[0]["level"] == "warn"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("1 arquivo(s) ignorado", warnings[0]["message"])

    def test_choosing_a_folder_queues_its_files_with_the_root(self):
        import shutil, tempfile
        root = tempfile.mkdtemp(prefix="de_pick_")
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "sub"))
        with open(os.path.join(root, "sub", "a.pdf"), "wb") as handle:
            handle.write(b"%PDF-1.7\n")

        with patch("main.QFileDialog.getExistingDirectory", return_value=root):
            self.window.add_folder()

        nested = os.path.join(root, "sub", "a.pdf")
        self.assertEqual(self.window.queue_table.file_paths(), [nested])
        self.assertEqual(self.window.queue_table.root_for(nested), root)

    def test_canceling_the_dialog_queues_nothing(self):
        with patch("main.QFileDialog.getExistingDirectory", return_value=""):
            self.window.add_folder()
        self.assertEqual(self.window.queue_table.rowCount(), 0)


class TestFlowSwitch(unittest.TestCase):
    """Seletor Markdown / PDF -> DOCX e a execucao do fluxo docx na GUI."""

    def setUp(self):
        self.window = MainWindow()
        self.tmp = tempfile.mkdtemp(prefix="de_flow_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = dict(DEFAULT_CONFIG,
                        md_path=os.path.join(self.tmp, "md"),
                        docx_path=os.path.join(self.tmp, "docx"))
        os.makedirs(self.cfg["md_path"])
        os.makedirs(self.cfg["docx_path"])
        patcher = patch("main.load_merged_config", return_value=self.cfg)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.started = []
        self.window.runner.start = (
            lambda path, config_override=None, flow=FLOW_MD:
            self.started.append((path, config_override, flow)))

    def _pdf(self, name, sub=""):
        folder = os.path.join(self.tmp, "src", sub)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "wb") as handle:
            handle.write(b"%PDF-1.7\n")
        return path

    def _pptx(self, name):
        folder = os.path.join(self.tmp, "src")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("ppt/presentation.xml", "<x/>")
        return path

    def test_segmented_control_switches_flow(self):
        self.window.seg_docx.click()
        self.assertEqual(self.window.flow, FLOW_DOCX)
        self.assertTrue(self.window.seg_docx.isChecked())
        self.assertFalse(self.window.queue_table.isColumnHidden(2))
        self.window.seg_md.click()
        self.assertEqual(self.window.flow, FLOW_MD)
        self.assertTrue(self.window.queue_table.isColumnHidden(2))

    def test_switch_disabled_while_running(self):
        self.window.queue_table.add_files([self._pdf("a.pdf")])
        self.window.process_queue()
        self.assertFalse(self.window.seg_md.isEnabled())
        self.assertFalse(self.window.seg_docx.isEnabled())

    def test_docx_add_filter_lists_pdf_and_images(self):
        self.window.seg_docx.click()
        with patch("main.QFileDialog.getOpenFileNames",
                   return_value=([], "")) as dialog:
            self.window.add_files()
        filter_text = dialog.call_args.args[3]
        self.assertIn("*.pdf", filter_text)
        self.assertIn("*.png", filter_text)
        self.assertNotIn("*.sdocx", filter_text)

    def test_docx_flow_skips_incompatible_rows(self):
        pdf = self._pdf("a.pdf")
        pptx = self._pptx("b.pptx")
        self.window.queue_table.add_files([pptx, pdf])
        self.window.seg_docx.click()
        self.window.process_queue()
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Failed")
        self.assertEqual([path for path, _, _ in self.started], [pdf])
        self.assertIn("ignorado neste fluxo",
                      self.window.log_console.toPlainText())

    def test_docx_flow_passes_flow_and_target_to_runner(self):
        pdf = self._pdf("a.pdf")
        self.window.queue_table.add_files([pdf])
        self.window.seg_docx.click()
        self.window.process_queue()
        _, cfg, flow = self.started[0]
        self.assertEqual(flow, FLOW_DOCX)
        self.assertEqual(cfg["docx_target"],
                         os.path.join(self.cfg["docx_path"], "a.docx"))

    def test_docx_flow_without_output_folder_fails_closed(self):
        self.cfg["docx_path"] = ""
        self.window.queue_table.add_files([self._pdf("a.pdf")])
        self.window.seg_docx.click()
        self.window.process_queue()
        self.assertEqual(self.started, [])
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Failed")

    def test_docx_targets_do_not_collide(self):
        self.window.queue_table.add_files(
            [self._pdf("a.pdf", "x"), self._pdf("a.pdf", "y")])
        self.window.seg_docx.click()
        self.window.process_queue()
        self.window.runner.finished.emit(
            {"type": "result", "success": True, "output": "x"})
        targets = [cfg["docx_target"] for _, cfg, _ in self.started]
        self.assertEqual(len(targets), 2)
        self.assertEqual(len(set(targets)), 2)

    def test_engine_event_fills_motor_cell(self):
        self.window.queue_table.add_files([self._pdf("a.pdf")])
        self.window.seg_docx.click()
        self.window.process_queue()
        self.window.runner.event_received.emit(
            {"type": "engine", "engine": "ocr"})
        self.assertEqual(self.window.queue_table.item(0, 2).text(), "OCR")

    def test_docx_finish_does_not_write_markdown(self):
        self.window.queue_table.add_files([self._pdf("a.pdf")])
        self.window.seg_docx.click()
        self.window.process_queue()
        out = os.path.join(self.cfg["docx_path"], "a.docx")
        self.window.runner.finished.emit(
            {"type": "result", "success": True, "output": out})
        self.assertEqual(
            glob.glob(os.path.join(self.tmp, "**", "*.md"), recursive=True), [])
        self.assertIn("Salvo em", self.window.log_console.toPlainText())


class TestFlowBarStretch(unittest.TestCase):
    def test_flow_bar_keeps_its_natural_height_when_window_grows(self):
        from config_schema import FLOW_DOCX

        window = MainWindow()
        window.resize(1024, 768)
        window.show()
        for _ in range(3):
            _app.processEvents()
        window.set_flow(FLOW_DOCX)
        for _ in range(3):
            _app.processEvents()
        bar = window.seg_md.parentWidget()
        self.assertLessEqual(bar.height(), bar.sizeHint().height() + 4)
        window.close()
