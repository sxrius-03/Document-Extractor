"""Roteador e motor de layout do fluxo PDF/imagem -> DOCX.

Fixture: o PDF digital de exemplo em tests/. Os PDFs so-imagem e hibrido sao
montados aqui, numa pasta temporaria, a partir da primeira pagina do exemplo.
"""

import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import docx
import fitz
import pypdfium2 as pdfium

from engines.to_docx import ROUTE_LAYOUT, ROUTE_OCR, convert_layout, route_for

HERE = os.path.dirname(__file__)
SAMPLE_PDF = os.path.join(HERE, "Present Perfect x Present Perfect Continuous.pdf")


def _words(text):
    return re.findall(r"\w+", text.lower())


class TestRouteFor(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_route_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.page_png = fitz.open(SAMPLE_PDF)[0].get_pixmap(dpi=100).tobytes("png")

    def _image_only_pdf(self, name):
        path = os.path.join(self.dir, name)
        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=self.page_png)
        doc.save(path)
        doc.close()
        return path

    def test_route_digital_pdf_is_layout(self):
        self.assertEqual(route_for(SAMPLE_PDF), ROUTE_LAYOUT)

    def test_route_image_pdf_is_ocr(self):
        self.assertEqual(route_for(self._image_only_pdf("scan.pdf")), ROUTE_OCR)

    def test_route_png_is_ocr(self):
        path = os.path.join(self.dir, "page.png")
        with open(path, "wb") as handle:
            handle.write(self.page_png)
        self.assertEqual(route_for(path), ROUTE_OCR)

    def test_route_hybrid_pdf_is_ocr(self):
        # Pagina 1 digital + pagina 2 so imagem: o arquivo inteiro vai para OCR.
        path = os.path.join(self.dir, "hybrid.pdf")
        doc = fitz.open()
        doc.insert_pdf(fitz.open(SAMPLE_PDF), from_page=0, to_page=0)
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=self.page_png)
        doc.save(path)
        doc.close()
        self.assertEqual(route_for(path), ROUTE_OCR)


class TestConvertLayout(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_layout_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_convert_layout_keeps_text_and_fonts(self):
        dest = os.path.join(self.dir, "out.docx")
        events = []
        convert_layout(SAMPLE_PDF, dest, lambda **event: events.append(event))

        self.assertTrue(os.path.isfile(dest))
        word = docx.Document(dest)
        docx_text = "\n".join(p.text for p in word.paragraphs)
        for table in word.tables:
            for row in table.rows:
                for cell in row.cells:
                    docx_text += "\n" + cell.text

        pdf_text = "\n".join(page.get_text() for page in fitz.open(SAMPLE_PDF))
        self.assertEqual(sorted(_words(docx_text)), sorted(_words(pdf_text)))

        pdf_fonts = set()
        for page in fitz.open(SAMPLE_PDF):
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line["spans"]:
                        if span["text"].strip():
                            family = span["font"].split(",")[0].split("-")[0]
                            pdf_fonts.add((family.lower(), round(span["size"])))
        docx_fonts = set()
        for paragraph in word.paragraphs:
            for run in paragraph.runs:
                if run.text.strip() and run.font.size is not None:
                    name = run.font.name or paragraph.style.font.name or ""
                    docx_fonts.add((name.split(",")[0].split("-")[0].lower(),
                                    round(run.font.size.pt)))
        self.assertTrue(pdf_fonts)
        self.assertTrue(pdf_fonts <= docx_fonts,
                        f"fontes do PDF ausentes no DOCX: {pdf_fonts - docx_fonts}")

        self.assertEqual(os.listdir(self.dir), ["out.docx"])
        self.assertTrue(any(e.get("type") == "log" for e in events))


if __name__ == "__main__":
    unittest.main()
