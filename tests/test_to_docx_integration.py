"""Integracao do motor Docling -> Word com modelos reais.

Lenta (baixa e roda o Docling). So roda com RUN_SLOW=1:
    $env:RUN_SLOW="1"; python -m unittest tests.test_to_docx_integration -v
"""

import io
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import fitz
from PIL import Image

from engines.to_docx import convert_with_docling

SAMPLE_PDF = os.path.join(os.path.dirname(__file__), "Present Perfect x Present Perfect Continuous.pdf")
CFG = {"formula_enrichment": False}


def _words(text):
    return set(re.findall(r"[^\W_]+", text.lower()))  # sem "_": linhas de blank


@unittest.skipUnless(os.environ.get("RUN_SLOW") == "1", "lenta: defina RUN_SLOW=1")
class TestConvertWithDoclingIntegration(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_docling_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.pages_png = [fitz.open(SAMPLE_PDF)[i].get_pixmap(dpi=200).tobytes("png")
                          for i in range(2)]

    def _docx_text(self, document):
        text = "\n".join(p.text for p in document.paragraphs)
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    text += "\n" + cell.text
        return text.lower()

    def test_ocr_png_roundtrip(self):
        path = os.path.join(self.dir, "page.png")
        with open(path, "wb") as handle:
            handle.write(self.pages_png[0])
        document = convert_with_docling(path, CFG, lambda **event: None)
        text = self._docx_text(document)
        self.assertIn("present perfect", text)
        self.assertIn("choose the correct", text)

    def test_multipage_tiff_all_pages(self):
        frames = [Image.open(io.BytesIO(png)).convert("RGB") for png in self.pages_png]
        path = os.path.join(self.dir, "pages.tiff")
        frames[0].save(path, save_all=True, append_images=frames[1:])

        page1, page2 = [_words(page.get_text()) for page in fitz.open(SAMPLE_PDF)]
        only_first = max(page1 - page2, key=len)
        only_second = max(page2 - page1, key=len)

        document = convert_with_docling(path, CFG, lambda **event: None)
        text = self._docx_text(document)
        self.assertIn(only_first, text)
        self.assertIn(only_second, text)


if __name__ == "__main__":
    unittest.main()
