import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtWidgets import QApplication

from queue_table import QueueTable, supported_paths
from theme import TOKENS

_app = QApplication.instance() or QApplication([])


class TestSupportedPaths(unittest.TestCase):
    def test_keeps_supported_extensions(self):
        urls = [QUrl.fromLocalFile("C:/docs/a.pdf"),
                QUrl.fromLocalFile("C:/docs/b.docx"),
                QUrl.fromLocalFile("C:/docs/c.pptx")]
        self.assertEqual(len(supported_paths(urls)), 3)

    def test_drops_unsupported_extensions(self):
        urls = [QUrl.fromLocalFile("C:/docs/a.pdf"),
                QUrl.fromLocalFile("C:/docs/notes.txt"),
                QUrl.fromLocalFile("C:/docs/img.png")]
        result = supported_paths(urls)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].endswith("a.pdf"))

    def test_extension_match_is_case_insensitive(self):
        urls = [QUrl.fromLocalFile("C:/docs/REPORT.PDF")]
        self.assertEqual(len(supported_paths(urls)), 1)

    def test_ignores_non_local_urls(self):
        urls = [QUrl("https://example.com/a.pdf")]
        self.assertEqual(supported_paths(urls), [])


class TestQueueTable(unittest.TestCase):
    def setUp(self):
        self.table = QueueTable()

    def test_add_files_creates_one_row_each(self):
        self.table.add_files(["C:/docs/a.pdf", "C:/docs/b.docx"])
        self.assertEqual(self.table.rowCount(), 2)

    def test_new_rows_start_queued(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.item(0, 1).text(), "Queued")

    def test_first_column_shows_basename_not_full_path(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.item(0, 0).text(), "a.pdf")

    def test_file_paths_returns_full_paths(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.file_paths(), ["C:/docs/a.pdf"])

    def test_duplicates_are_ignored(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.rowCount(), 1)

    def test_add_files_returns_only_what_entered(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.add_files(["C:/docs/a.pdf", "C:/docs/b.pdf"]),
                         ["C:/docs/b.pdf"])

    def test_set_status_updates_the_row(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.table.set_status(0, "Done")
        self.assertEqual(self.table.item(0, 1).text(), "Done")

    def test_accepts_drops(self):
        self.assertTrue(self.table.acceptDrops())

    def test_header_text_is_left_aligned_like_the_data(self):
        item = self.table.horizontalHeaderItem(0)
        self.assertTrue(item.textAlignment() & Qt.AlignmentFlag.AlignLeft)


class TestEmptyState(unittest.TestCase):
    """Fila vazia era area morta. O vazio tem de ensinar a interface."""

    def setUp(self):
        self.table = QueueTable()

    def test_empty_message_names_the_accepted_formats(self):
        message = self.table.EMPTY_MESSAGE.lower()
        for ext in ("pdf", "docx", "pptx"):
            self.assertIn(ext, message)

    def test_empty_message_says_what_to_do(self):
        self.assertIn("arraste", self.table.EMPTY_MESSAGE.lower())

    def test_shows_empty_state_only_while_there_are_no_rows(self):
        self.assertTrue(self.table.shows_empty_state())
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertFalse(self.table.shows_empty_state())

    def test_painting_an_empty_table_does_not_crash(self):
        self.table.resize(400, 200)
        self.table.grab()          # forca o paintEvent


class TestStatusColors(unittest.TestCase):
    """Saber num olhar o que terminou e o que quebrou e a razao da tabela."""

    def setUp(self):
        self.table = QueueTable()
        self.table.add_files(["C:/docs/a.pdf"])

    def _color(self):
        return self.table.item(0, 1).foreground().color().name()

    def test_failed_uses_the_error_color(self):
        self.table.set_status(0, "Failed")
        self.assertEqual(self._color(), TOKENS["color_log_error"])

    def test_running_uses_the_accent(self):
        self.table.set_status(0, "Running")
        self.assertEqual(self._color(), TOKENS["color_accent"])

    def test_done_is_calm_not_celebrated(self):
        self.table.set_status(0, "Done")
        self.assertEqual(self._color(), TOKENS["color_ink"])

    def test_queued_is_muted(self):
        self.assertEqual(self._color(), TOKENS["color_ink_muted"])

    def test_unknown_status_does_not_crash(self):
        self.table.set_status(0, "Bizarro")
        self.assertEqual(self.table.item(0, 1).text(), "Bizarro")


if __name__ == "__main__":
    unittest.main()
