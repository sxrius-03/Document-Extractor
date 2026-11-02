import os
import unittest
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QMimeData, QUrl
from PyQt6.QtWidgets import QApplication

from queue_table import QueueTable, supported_paths
from config_schema import FLOW_DOCX, FLOW_MD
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
        self.assertTrue(result[0][0].endswith("a.pdf"))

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


class TestFlowFiltering(unittest.TestCase):
    def test_supported_paths_respects_flow(self):
        png = [QUrl.fromLocalFile("C:/docs/scan.png")]
        self.assertEqual(supported_paths(png, flow=FLOW_MD), [])
        self.assertEqual(len(supported_paths(png, flow=FLOW_DOCX)), 1)
        pptx = [QUrl.fromLocalFile("C:/docs/slides.pptx")]
        self.assertEqual(supported_paths(pptx, flow=FLOW_DOCX), [])


class TestDropFollowsFlow(unittest.TestCase):
    """Soltar arquivo na fila respeita o fluxo ativo, como o botao faz."""

    def setUp(self):
        import shutil, tempfile
        self.tmp = tempfile.mkdtemp(prefix="de_dropflow_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.png = os.path.join(self.tmp, "scan.png")
        with open(self.png, "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\n" + b"0" * 8)
        self.pptx = os.path.join(self.tmp, "slides.pptx")
        with zipfile.ZipFile(self.pptx, "w") as archive:
            archive.writestr("ppt/presentation.xml", "<x/>")
        self.table = QueueTable()

    def _drop(self, *paths):
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path) for path in paths])

        class FakeDropEvent:
            def mimeData(self):
                return mime

            def acceptProposedAction(self):
                pass

            def ignore(self):
                pass

        self.table.dropEvent(FakeDropEvent())

    def test_png_drop_is_accepted_in_docx_flow(self):
        self.table.set_flow(FLOW_DOCX)
        self._drop(self.png)
        self.assertEqual(self.table.rowCount(), 1)

    def test_pptx_drop_is_ignored_in_docx_flow(self):
        self.table.set_flow(FLOW_DOCX)
        self._drop(self.pptx)
        self.assertEqual(self.table.rowCount(), 0)

    def test_png_drop_is_ignored_in_md_flow(self):
        self._drop(self.png)
        self.assertEqual(self.table.rowCount(), 0)


class TestFlowSwitch(unittest.TestCase):
    def setUp(self):
        self.table = QueueTable()

    def test_motor_column_exists_and_starts_hidden(self):
        self.assertEqual(self.table.columnCount(), 3)
        self.assertEqual(self.table.horizontalHeaderItem(2).text(), "Motor")
        self.assertTrue(self.table.isColumnHidden(2))

    def test_queue_flow_switch_keeps_rows_and_swaps_empty_message(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.table.set_flow(FLOW_DOCX)
        self.assertEqual(self.table.rowCount(), 1)
        self.assertFalse(self.table.isColumnHidden(2))
        empty = QueueTable()
        empty.set_flow(FLOW_DOCX)
        self.assertEqual(empty.EMPTY_MESSAGE,
                         "Arraste PDF ou imagens — ou uma pasta inteira — aqui")
        self.table.set_flow(FLOW_MD)
        self.assertTrue(self.table.isColumnHidden(2))

    def test_set_engine_writes_cell(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.table.set_engine(0, "OCR")
        self.assertEqual(self.table.item(0, 2).text(), "OCR")


if __name__ == "__main__":
    unittest.main()


class TestFolderDrop(unittest.TestCase):
    """Soltar uma pasta na fila enfileira os arquivos suportados de dentro
    dela, incluindo os das subpastas, e guarda de qual raiz cada um veio."""

    def setUp(self):
        import shutil, tempfile
        self.root = tempfile.mkdtemp(prefix="de_drop_")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "Unidade I"))
        # conteudo de verdade: o tipo do documento e detectado pelos
        # primeiros bytes, nao pelo nome
        for relative in ["capa.pdf", os.path.join("Unidade I", "aula.pdf")]:
            with open(os.path.join(self.root, relative), "wb") as handle:
                handle.write(b"%PDF-1.7" + bytes([10]))
        with open(os.path.join(self.root, "Unidade I", "leiame.txt"), "wb") as handle:
            handle.write(b"texto solto")
        self.table = QueueTable()

    def test_folder_url_expands_into_its_supported_files(self):
        pairs = supported_paths([QUrl.fromLocalFile(self.root)])
        names = sorted(os.path.basename(p) for p, _ in pairs)
        self.assertEqual(names, ["aula.pdf", "capa.pdf"])

    def test_files_dropped_alone_have_no_root(self):
        pairs = supported_paths([QUrl.fromLocalFile("C:/docs/a.pdf")])
        self.assertEqual(pairs, [("C:/docs/a.pdf", None)])

    def test_table_remembers_the_root_of_each_file(self):
        self.table.add_files(supported_paths([QUrl.fromLocalFile(self.root)]))
        nested = os.path.join(self.root, "Unidade I", "aula.pdf")
        self.assertEqual(self.table.root_for(nested), self.root)

    def test_rootless_file_reports_no_root(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertIsNone(self.table.root_for("C:/docs/a.pdf"))

    def test_row_shows_the_path_relative_to_the_root(self):
        """Com dez "aula.pdf" de unidades diferentes na fila, so o basename
        deixa a lista ilegivel."""
        self.table.add_files(supported_paths([QUrl.fromLocalFile(self.root)]))
        labels = {self.table.item(row, 0).text()
                  for row in range(self.table.rowCount())}
        self.assertIn(os.path.join("Unidade I", "aula.pdf"), labels)
