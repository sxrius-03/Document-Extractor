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

        # DECORATIVE-SUSPECT (licoes-projetos/document-extractor.md:179): o
        # assert acima corta familia e tamanho dos dois lados, entao um DOCX
        # que perdesse bold/italic ou vazasse o sufixo cru da familia
        # ("Aptos,Bold") passava verde. Estilo separado e nome cru no DOCX.
        pdf_styles = set()
        for page in fitz.open(SAMPLE_PDF):
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line["spans"]:
                        if span["text"].strip():
                            raw_font = span["font"]
                            suffix = raw_font.split(",", 1)[-1].lower() \
                                if "," in raw_font else ""
                            family = raw_font.split(",")[0].split("-")[0].lower()
                            pdf_styles.add((family, "bold" in suffix,
                                            "italic" in suffix))
        docx_styles = set()
        docx_raw_names = set()
        for paragraph in word.paragraphs:
            for run in paragraph.runs:
                if run.text.strip():
                    name = run.font.name or paragraph.style.font.name or ""
                    docx_raw_names.add(name)
                    docx_styles.add((name.lower().split(",")[0].split("-")[0],
                                     bool(run.bold), bool(run.italic)))
        self.assertTrue(docx_raw_names)
        self.assertTrue(all("," not in name for name in docx_raw_names),
                        f"familia crua com sufixo vazou para o DOCX: {docx_raw_names}")
        self.assertTrue(pdf_styles <= docx_styles,
                        f"estilos do PDF ausentes no DOCX: {pdf_styles - docx_styles}")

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


class TestUniqueDocxPath(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_names_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_unique_docx_path_collision(self):
        from engines.to_docx import unique_docx_path

        claimed = {}
        pdf = os.path.join(self.dir, "a.pdf")
        png = os.path.join(self.dir, "a.png")
        first = unique_docx_path(self.dir, pdf, claimed)
        second = unique_docx_path(self.dir, png, claimed)
        self.assertEqual(os.path.basename(first), "a.docx")
        self.assertEqual(os.path.basename(second), "a-2.docx")
        # mesma origem reprocessada reaproveita o proprio alvo
        self.assertEqual(unique_docx_path(self.dir, pdf, claimed), first)

    def test_unique_docx_path_long_unicode_name(self):
        from engines.to_docx import unique_docx_path

        long_name = "Exercício de Inglês com espaços " * 12
        claimed = {}
        first = unique_docx_path(self.dir, os.path.join(self.dir, long_name + ".pdf"), claimed)
        second = unique_docx_path(self.dir, os.path.join(self.dir, long_name + "x.pdf"), claimed)
        for path in (first, second):
            self.assertLessEqual(len(path), 240)
            self.assertTrue(path.endswith(".docx"))
        self.assertNotEqual(first, second)


class TestEnsureSaneDpi(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_dpi_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _cleanup(self, path):
        def remove():
            if path and os.path.exists(path):
                os.remove(path)
        self.addCleanup(remove)

    def test_png_without_dpi_is_normalized(self):
        from PIL import Image

        from engines.to_docx import _ensure_sane_dpi

        src = os.path.join(self.dir, "sem_dpi.png")
        Image.new("RGB", (20, 10), "white").save(src)
        out = _ensure_sane_dpi(src)
        self._cleanup(out)
        self.assertNotEqual(out, src)
        with Image.open(out) as reopened:
            dpi = reopened.info.get("dpi")
        self.assertIsNotNone(dpi)
        self.assertAlmostEqual(dpi[0], 200, places=2)
        self.assertAlmostEqual(dpi[1], 200, places=2)

    def test_png_with_sane_dpi_unchanged(self):
        from PIL import Image

        from engines.to_docx import _ensure_sane_dpi

        src = os.path.join(self.dir, "com_dpi.png")
        Image.new("RGB", (20, 10), "white").save(src, dpi=(300, 300))
        self.assertEqual(_ensure_sane_dpi(src), src)

    def test_multipage_tiff_with_absurd_dpi_preserves_frames(self):
        from PIL import Image

        from engines.to_docx import _ensure_sane_dpi

        src = os.path.join(self.dir, "multi.tiff")
        first = Image.new("RGB", (20, 10), "white")
        second = Image.new("RGB", (20, 10), "black")
        first.save(src, save_all=True, append_images=[second], dpi=(1, 1))
        out = _ensure_sane_dpi(src)
        self._cleanup(out)
        self.assertNotEqual(out, src)
        with Image.open(out) as reopened:
            self.assertEqual(reopened.n_frames, 2)
            dpi = reopened.info.get("dpi")
        self.assertIsNotNone(dpi)
        self.assertAlmostEqual(dpi[0], 200, places=2)
        self.assertAlmostEqual(dpi[1], 200, places=2)


class TestConvertToDocx(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_docx_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.events = []

    def _emit(self, **event):
        self.events.append(event)

    def _convert(self, src, target):
        from engines.to_docx import convert_to_docx

        return convert_to_docx(src, target, {}, self._emit)

    def _assert_failed_cleanly(self, result, target, src_name):
        self.assertFalse(result["success"])
        self.assertTrue(result["error"])
        self.assertIsNone(result["output"])
        self.assertFalse(os.path.exists(target))
        self.assertEqual(os.listdir(self.dir), [src_name])

    def test_layout_writes_file_and_reports_engine(self):
        target = os.path.join(self.dir, "saida.docx")
        result = self._convert(SAMPLE_PDF, target)
        self.assertTrue(result["success"], result["error"])
        self.assertEqual(result["engine"], "layout")
        self.assertEqual(result["output"], target)
        self.assertTrue(docx.Document(target).paragraphs)
        self.assertEqual(os.listdir(self.dir), ["saida.docx"])
        self.assertIn({"type": "engine", "engine": "layout"}, self.events)

    def test_layout_log_names_final_target_not_temp(self):
        target = os.path.join(self.dir, "saida.docx")
        self._convert(SAMPLE_PDF, target)
        concluido = [e["message"] for e in self.events
                     if e.get("type") == "log" and "Layout concluido" in e.get("message", "")]
        self.assertEqual(concluido, ["Layout concluido: saida.docx"])

    def test_encrypted_pdf_fails_with_message_and_does_not_raise(self):
        """Review Focus 1: PDF protegido por senha nao derruba o lote."""
        import fitz

        src = os.path.join(self.dir, "cifrado.pdf")
        doc = fitz.open(SAMPLE_PDF)
        doc.save(src, encryption=fitz.PDF_ENCRYPT_AES_256,
                 owner_pw="dono", user_pw="usuario")
        doc.close()
        target = os.path.join(self.dir, "saida.docx")
        self._assert_failed_cleanly(self._convert(src, target), target, "cifrado.pdf")

    def test_corrupt_pdf_fails_with_message_and_does_not_raise(self):
        """Review Focus 1: PDF corrompido vira falha com mensagem."""
        src = os.path.join(self.dir, "quebrado.pdf")
        with open(src, "wb") as handle:
            handle.write(b"%PDF-1.4\n" + b"lixo" * 50)
        target = os.path.join(self.dir, "saida.docx")
        self._assert_failed_cleanly(self._convert(src, target), target, "quebrado.pdf")

    def test_permission_error_cites_the_path_the_os_reports(self):
        """Sem filename2, o caminho citado e o que o erro traz (filename)."""
        from unittest.mock import patch

        target = os.path.join(self.dir, "saida.docx")
        locked = os.path.join(self.dir, "outra.docx")
        with patch("engines.to_docx.os.replace",
                   side_effect=PermissionError(13, "negado", locked)):
            result = self._convert(SAMPLE_PDF, target)
        self.assertIn(locked, result["error"])

    def test_permission_error_from_replace_cites_the_target_not_the_temp(self):
        """os.replace(tmp, alvo) grava o tmp em filename e o alvo em filename2:
        o usuario precisa fechar o alvo, nao o temporario."""
        from unittest.mock import patch

        target = os.path.join(self.dir, "saida.docx")
        with patch("engines.to_docx.os.replace",
                   side_effect=PermissionError(13, "negado", "tmp.docx", None, target)):
            result = self._convert(SAMPLE_PDF, target)
        self.assertIn(target, result["error"])
        self.assertNotIn("tmp.docx", result["error"])

    def test_locked_target_keeps_original_and_cites_path(self):
        """Review Focus 3: DOCX aberto no Word (PermissionError no replace)."""
        from unittest.mock import patch

        target = os.path.join(self.dir, "saida.docx")
        with open(target, "wb") as handle:
            handle.write(b"ORIGINAL")
        with patch("engines.to_docx.os.replace",
                   side_effect=PermissionError(13, "acesso negado")):
            result = self._convert(SAMPLE_PDF, target)
        self.assertFalse(result["success"])
        self.assertIn(target, result["error"])
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b"ORIGINAL")
        self.assertEqual(os.listdir(self.dir), ["saida.docx"])

    def test_long_unicode_path_writes_within_windows_limit(self):
        """Review Focus 4: nome com acento e pasta longa nao estouram 240."""
        from engines.to_docx import unique_docx_path

        src = os.path.join(self.dir, "Exercício de Inglês com acentuação e espaços " * 3 + ".pdf")
        shutil.copy(SAMPLE_PDF, src)
        dest_dir = os.path.join(self.dir, "d" * 100, "e" * 60)
        os.makedirs(dest_dir)
        target = unique_docx_path(dest_dir, src, {})
        result = self._convert(src, target)
        self.assertTrue(result["success"], result["error"])
        self.assertLessEqual(len(target), 240)
        self.assertTrue(os.path.isfile(target))


class TestConvertWithDoclingPartial(unittest.TestCase):
    def test_supplied_converter_skips_label_and_warns_on_partial(self):
        """Converter reusado (pool): rotulo so ao construir; status parcial
        vira warn que o tracked() do convert_to_docx captura."""
        from unittest.mock import patch

        from docling_core.types.doc import DoclingDocument

        from engines.to_docx import convert_with_docling

        fake_result = type("R", (), {
            "status": "ConversionStatus.PARTIAL_SUCCESS",
            "document": DoclingDocument(name="t"),
        })()

        class FakeConverter:
            def convert(self, src, **kwargs):
                return fake_result

        events = []
        with patch("engines.parser.build_vlm_options") as build, \
                patch("engines.parser.get_hardware_status",
                      return_value={"cuda_available": False}):
            convert_with_docling(SAMPLE_PDF, {}, lambda **e: events.append(e),
                                 converter=FakeConverter())
        build.assert_not_called()
        self.assertFalse(any("Modelo VLM" in e.get("message", "")
                             for e in events))
        self.assertTrue(any(e.get("type") == "log" and e.get("level") == "warn"
                            and "PARTIAL_SUCCESS" in e.get("message", "")
                            for e in events), events)


if __name__ == "__main__":
    unittest.main()

