"""Roteador e motor de layout do fluxo PDF/imagem -> DOCX.

Fixture: o PDF digital de exemplo em tests/. Os PDFs so-imagem e hibrido sao
montados aqui, numa pasta temporaria, a partir da primeira pagina do exemplo.
"""

import io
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


class TestAppendDocling(unittest.TestCase):
    def setUp(self):
        from docling_core.types.doc import DoclingDocument

        self.doc = DoclingDocument(name="teste")
        self.events = []

    def _emit(self, **event):
        self.events.append(event)

    def _append(self):
        from engines.to_docx import append_docling

        word = docx.Document()
        append_docling(word, self.doc, self._emit)
        return word

    def test_append_docling_heading_levels(self):
        from docling_core.types.doc import DocItemLabel

        self.doc.add_heading("Unit 3", level=1)
        self.doc.add_heading("Grammar", level=2)
        self.doc.add_text(label=DocItemLabel.TEXT, text="Corpo do texto")
        word = self._append()

        styles = [p.style.name for p in word.paragraphs]
        texts = [p.text for p in word.paragraphs]
        self.assertEqual(styles, ["Heading 1", "Heading 2", "Normal"])
        self.assertEqual(texts, ["Unit 3", "Grammar", "Corpo do texto"])

    def test_append_docling_lists_and_table(self):
        from docling_core.types.doc import TableCell, TableData

        bullets = self.doc.add_list_group()
        self.doc.add_list_item("marcador um", parent=bullets)
        self.doc.add_list_item("marcador dois", parent=bullets)
        numbered = self.doc.add_list_group()
        self.doc.add_list_item("primeiro", enumerated=True, parent=numbered)
        cells = [
            TableCell(text=f"c{r}{c}", start_row_offset_idx=r, end_row_offset_idx=r + 1,
                      start_col_offset_idx=c, end_col_offset_idx=c + 1)
            for r in range(2) for c in range(2)
        ]
        self.doc.add_table(data=TableData(num_rows=2, num_cols=2, table_cells=cells))
        word = self._append()

        styles = [p.style.name for p in word.paragraphs]
        self.assertEqual(styles, ["List Bullet", "List Bullet", "List Number"])
        self.assertEqual(len(word.tables), 1)
        self.assertEqual(word.tables[0].cell(1, 1).text, "c11")

    def test_append_docling_unknown_level_warns(self):
        heading = self.doc.add_heading("Sem nivel", level=2)
        heading.level = None
        word = self._append()

        self.assertEqual(word.paragraphs[0].style.name, "Heading 2")
        self.assertTrue(any(e.get("type") == "log" and e.get("level") == "warn"
                            for e in self.events))

    def test_append_docling_empty_table_falls_back_to_paragraphs(self):
        from docling_core.types.doc import TableCell, TableData

        cell = TableCell(text="linha solta", start_row_offset_idx=0, end_row_offset_idx=1,
                         start_col_offset_idx=0, end_col_offset_idx=1)
        self.doc.add_table(data=TableData(num_rows=0, num_cols=0, table_cells=[cell]))
        word = self._append()

        self.assertEqual(len(word.tables), 0)
        self.assertIn("linha solta", [p.text for p in word.paragraphs])


    def _page_text(self, page_no, text):
        from docling_core.types.doc import BoundingBox, DocItemLabel, ProvenanceItem

        prov = ProvenanceItem(page_no=page_no, bbox=BoundingBox(l=0, t=0, r=1, b=1),
                              charspan=(0, len(text)))
        self.doc.add_text(label=DocItemLabel.TEXT, text=text, prov=prov)

    def test_append_docling_page_break_between_pages(self):
        self._page_text(1, "pagina um")
        self._page_text(2, "pagina dois")
        word = self._append()

        self.assertEqual(word.element.body.xml.count('w:type="page"'), 1)

    def test_append_docling_page_break_across_chunks(self):
        from docling_core.types.doc import (
            BoundingBox, DocItemLabel, DoclingDocument, ProvenanceItem,
        )
        from engines.to_docx import append_docling

        self._page_text(19, "fim do bloco um")
        word = docx.Document()
        last_page = append_docling(word, self.doc, self._emit)
        self.assertEqual(last_page, 19)

        second = DoclingDocument(name="bloco dois")
        prov = ProvenanceItem(page_no=20, bbox=BoundingBox(l=0, t=0, r=1, b=1),
                              charspan=(0, 5))
        second.add_text(label=DocItemLabel.TEXT, text="inicio do bloco dois", prov=prov)
        append_docling(word, second, self._emit, last_page=last_page)

        self.assertEqual(word.element.body.xml.count('w:type="page"'), 1)


if __name__ == "__main__":
    unittest.main()
