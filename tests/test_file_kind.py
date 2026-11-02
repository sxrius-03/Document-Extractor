"""Que tipo de documento e este arquivo — pela extensao ou pelo conteudo.

Motivo real: dois PDFs do corpus chegaram com o nome cortado em 90 caracteres
pela ferramenta que baixou o material, e sem a extensao ".pdf" o conversor os
ignorava em silencio. O arquivo era um PDF perfeito; so o nome estava torto.
"""

import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config_schema import FLOW_DOCX, FLOW_MD, detect_kind, flow_accepts


class TestDetectKind(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_kind_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _write(self, name, data):
        path = os.path.join(self.dir, name)
        with io.open(path, "wb") as handle:
            handle.write(data)
        return path

    def _zip(self, name, entries):
        path = os.path.join(self.dir, name)
        with zipfile.ZipFile(path, "w") as archive:
            for entry in entries:
                archive.writestr(entry, "x")
        return path

    # ------------------------------------------------------- pela extensao
    def test_extension_decides_when_it_is_known(self):
        self.assertEqual(detect_kind(self._write("a.pdf", b"%PDF-1.7\n")), "pdf")
        self.assertEqual(detect_kind(self._zip("a.docx", ["word/document.xml"])), "docx")
        self.assertEqual(detect_kind(self._zip("a.pptx", ["ppt/presentation.xml"])), "pptx")
        self.assertEqual(detect_kind(self._zip("a.sdocx", ["pageIdInfo.dat"])), "samsung")

    def test_uppercase_extension_still_counts(self):
        self.assertEqual(detect_kind(self._write("A.PDF", b"%PDF-1.7\n")), "pdf")

    # -------------------------------------------------------- pelo conteudo
    def test_pdf_without_extension_is_recognized(self):
        """O caso do corpus: nome cortado em 90 caracteres, ".pdf" perdido."""
        path = self._write("Handout___010_sem_extensao", b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
        self.assertEqual(detect_kind(path), "pdf")

    def test_docx_without_extension_is_recognized(self):
        self.assertEqual(detect_kind(self._zip("sem_ext_docx", ["word/document.xml"])), "docx")

    def test_pptx_without_extension_is_recognized(self):
        self.assertEqual(detect_kind(self._zip("sem_ext_pptx", ["ppt/presentation.xml"])), "pptx")

    def test_samsung_note_without_extension_is_recognized(self):
        self.assertEqual(
            detect_kind(self._zip("sem_ext_nota", ["pageIdInfo.dat", "a.page"])), "samsung")

    # ------------------------------------------------------- falha fechada
    def test_plain_text_is_not_a_document(self):
        self.assertIsNone(detect_kind(self._write("notas.txt", b"nao sou pdf")))

    def test_zip_of_something_else_is_not_a_document(self):
        """Nem todo ZIP e Office: sem as pastas caracteristicas, nao passa."""
        self.assertIsNone(detect_kind(self._zip("fotos", ["ferias/praia.jpg"])))

    def test_empty_file_is_not_a_document(self):
        self.assertIsNone(detect_kind(self._write("vazio", b"")))

    def test_missing_file_is_not_a_document(self):
        self.assertIsNone(detect_kind(os.path.join(self.dir, "nao_existe")))

    def test_directory_is_not_a_document(self):
        self.assertIsNone(detect_kind(self.dir))

    def test_extension_lies_but_content_decides(self):
        """".pdf" num arquivo que nao e PDF nao vira conversao condenada."""
        self.assertIsNone(detect_kind(self._write("mentira.pdf", b"isto nao e pdf")))


class TestImageKindAndFlows(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_flow_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _write(self, name, data):
        path = os.path.join(self.dir, name)
        with io.open(path, "wb") as handle:
            handle.write(data)
        return path

    def _zip(self, name, entry):
        path = os.path.join(self.dir, name)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(entry, "x")
        return path

    def test_detect_kind_image_by_signature(self):
        signatures = {
            "png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 4,
            "jpeg": b"\xff\xd8\xff\xe0" + b"\x00" * 8,
            "tiff_le": b"II*\x00" + b"\x00" * 8,
            "tiff_be": b"MM\x00*" + b"\x00" * 8,
            "bmp": b"BM" + b"\x00" * 10,
            "webp": b"RIFF\x00\x00\x00\x00WEBP",
        }
        for name, data in signatures.items():
            with self.subTest(name=name):
                self.assertEqual(detect_kind(self._write("img_" + name, data)), "image")

    def test_garbage_named_png_is_none(self):
        """Nome .png nao basta: sem assinatura, recusa."""
        garbage = self._write("x.png", bytes(range(1, 65)))
        empty = self._write("y.jpg", b"")
        self.assertIsNone(detect_kind(garbage))
        self.assertIsNone(detect_kind(empty))

    def test_flow_accepts_matrix(self):
        pdf = self._write("a.pdf", b"%PDF-1.7\n")
        png = self._write("b.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 4)
        docx = self._zip("c.docx", "word/document.xml")
        pptx = self._zip("d.pptx", "ppt/presentation.xml")
        self.assertTrue(flow_accepts(FLOW_DOCX, pdf))
        self.assertTrue(flow_accepts(FLOW_DOCX, png))
        self.assertFalse(flow_accepts(FLOW_DOCX, docx))
        self.assertFalse(flow_accepts(FLOW_DOCX, pptx))
        self.assertFalse(flow_accepts(FLOW_MD, png))
        self.assertTrue(flow_accepts(FLOW_MD, pdf))
        self.assertTrue(flow_accepts(FLOW_MD, docx))
        self.assertFalse(flow_accepts(FLOW_MD, self._write("e.txt", b"texto")))


class TestBatchPicksUpExtensionlessFiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_kind_batch_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        with io.open(os.path.join(self.dir, "sem_extensao"), "wb") as handle:
            handle.write(b"%PDF-1.5\n")
        with io.open(os.path.join(self.dir, "leiame.txt"), "wb") as handle:
            handle.write(b"texto")

    def test_walking_a_folder_finds_the_extensionless_pdf(self):
        import batch

        found = [os.path.basename(p) for p, _root in batch.expand_inputs([self.dir])]
        self.assertEqual(found, ["sem_extensao"])


if __name__ == "__main__":
    unittest.main()
