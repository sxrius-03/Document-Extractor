import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from log_console import LogConsole

_app = QApplication.instance() or QApplication([])


class TestLogConsole(unittest.TestCase):
    def setUp(self):
        self.console = LogConsole()

    def test_is_read_only(self):
        self.assertTrue(self.console.isReadOnly())

    def test_append_event_writes_the_message(self):
        self.console.append_event({"type": "log", "level": "info", "message": "ola"})
        self.assertIn("ola", self.console.toPlainText())

    def test_error_level_uses_the_error_color(self):
        self.console.append_event({"type": "log", "level": "error", "message": "falhou"})
        self.assertIn(LogConsole.COLORS["error"], self.console.document().toHtml())

    def test_non_log_events_are_ignored(self):
        self.console.append_event({"type": "progress", "current": 1, "total": 10})
        self.assertEqual(self.console.toPlainText(), "")

    def test_unknown_level_falls_back_to_info(self):
        self.console.append_event({"type": "log", "level": "bizarro", "message": "x"})
        self.assertIn(LogConsole.COLORS["info"], self.console.document().toHtml())

    def test_html_in_the_message_is_escaped_not_rendered(self):
        self.console.append_event(
            {"type": "log", "level": "info", "message": "erro em <tag> perdida"})
        self.assertIn("<tag>", self.console.toPlainText())

    def test_scroll_locked_while_at_the_bottom(self):
        self.assertTrue(self.console.is_scroll_locked())


if __name__ == "__main__":
    unittest.main()
