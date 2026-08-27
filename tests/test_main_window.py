import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel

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


class TestQueueProcessing(unittest.TestCase):
    """O disparo da fila. Sem isto o runner existe mas nada o aciona."""

    def setUp(self):
        self.window = MainWindow()
        self.started = []
        # nao sobe processo de verdade: o que se testa e o roteamento da fila
        self.window.runner.start = self.started.append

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


if __name__ == "__main__":
    unittest.main()
