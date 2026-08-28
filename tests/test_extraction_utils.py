import unittest
from unittest.mock import patch, MagicMock
import os
import sys
import tempfile
from PIL import Image as PILImage

# Add parent path to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engines.utils import (
    sanitize_filename,
    clean_markdown,
    extract_figures,
    inject_figures,
)

# ──────────────────────────────────────────────
# MOCK STRUCTS FOR LAYOUT PICTURES
# ──────────────────────────────────────────────
class MockProv:
    def __init__(self, page_no):
        self.page_no = page_no


class MockImage:
    def __init__(self, size=(100, 100), mimetype="image/png"):
        self.pil_image = PILImage.new("RGB", size, color="blue")
        self.mimetype = mimetype


class MockPicture:
    def __init__(self, size, page_no):
        self.image = MockImage(size)
        self.prov = [MockProv(page_no)]


class TestFigureExtraction(unittest.TestCase):
    """Corte e gravacao das figuras. Sem OCR: o texto lido dos recortes era
    ruido ("Jy", "fOr TG, 6)") e sujava todo Markdown de material tecnico."""

    def test_only_big_pictures_become_files(self):
        mock_doc = MagicMock()
        mock_doc.pictures = [MockPicture((100, 100), 1),
                             MockPicture((50, 50), 2),
                             MockPicture((5, 5), 3)]

        with tempfile.TemporaryDirectory() as temp_dir:
            fig_count, results = extract_figures(
                mock_doc, temp_dir, "test_doc", start_index=1)

        self.assertEqual(fig_count, 1)
        self.assertEqual(len(results), 3)
        self.assertEqual([is_fig for _rel, _page, is_fig in results],
                         [True, False, False])

    def test_saved_figure_lands_on_disk_with_its_page(self):
        mock_doc = MagicMock()
        mock_doc.pictures = [MockPicture((100, 100), 7)]

        with tempfile.TemporaryDirectory() as temp_dir:
            _count, results = extract_figures(mock_doc, temp_dir, "doc")
            img_rel, page, is_fig = results[0]
            self.assertTrue(is_fig)
            self.assertEqual(page, 7)
            self.assertTrue(os.path.exists(
                os.path.join(temp_dir, os.path.basename(img_rel))))

    def test_picture_without_image_keeps_its_place(self):
        """O placeholder tem de continuar alinhado com os <!-- image --> do
        Markdown: perder um desalinha todos os seguintes."""
        empty = MockPicture((100, 100), 1)
        empty.image = None
        mock_doc = MagicMock()
        mock_doc.pictures = [empty, MockPicture((100, 100), 2)]

        with tempfile.TemporaryDirectory() as temp_dir:
            _count, results = extract_figures(mock_doc, temp_dir, "doc")
        self.assertEqual(len(results), 2)
        self.assertIsNone(results[0][0])


class TestFigureInjection(unittest.TestCase):
    def test_figure_becomes_an_image_link(self):
        md = "Paragrafo." + chr(10) + "<!-- image -->"
        out = inject_figures(md, [("imagens/doc/p1_fig1.png", 1, True)])
        self.assertIn("![Figura pag.1](imagens/doc/p1_fig1.png)", out)

    def test_no_ocr_blockquote_is_ever_written(self):
        md = "<!-- image -->"
        out = inject_figures(md, [("imagens/doc/p1_fig1.png", 1, True)])
        self.assertNotIn("Texto na imagem", out)

    def test_inline_picture_leaves_nothing_behind(self):
        """Formula inline virava OCR entre crases; agora o Docling decodifica
        formula de verdade e o recorte minusculo so estorvava."""
        md = "antes <!-- image --> depois"
        out = inject_figures(md, [(None, 1, False)])
        self.assertNotIn("<!-- image -->", out)
        self.assertNotIn("`", out)

    def test_extra_placeholders_survive_a_short_result_list(self):
        md = "<!-- image --><!-- image -->"
        out = inject_figures(md, [("a.png", 1, True)])
        self.assertIn("<!-- image -->", out)


    def test_clean_markdown(self):
        """Verify clean_markdown strips out floating page numbers and too many blank lines."""
        bad_md = "Heading 1\n\n\n\n\nSome text here.\n   42   \nMore text."
        cleaned = clean_markdown(bad_md)
        self.assertIn("Heading 1\n\n\nSome text here.", cleaned)
        self.assertNotIn("42", cleaned)


if __name__ == "__main__":
    unittest.main()


class TestSanitizeKeepsTheOriginalName(unittest.TestCase):
    """A pasta de imagens leva o nome do documento. Ela tinha de ser copia
    exata do original: "Handout___002...pdf" virava
    "Handout_002_C_lculo_I_Fun_es", e o nome deixava de casar com o arquivo."""

    def test_repeated_underscores_survive(self):
        self.assertEqual(sanitize_filename("Handout___002_C_lculo_I___Fun__es"),
                         "Handout___002_C_lculo_I___Fun__es")

    def test_illegal_characters_still_become_underscore(self):
        self.assertEqual(sanitize_filename('rel:ato/rio*final'),
                         "rel_ato_rio_final")

    def test_accents_and_spaces_are_kept(self):
        self.assertEqual(sanitize_filename("Aula 3 - Funções"),
                         "Aula 3 - Funções")

    def test_trailing_dot_and_space_are_dropped(self):
        """Windows recusa nome terminado em ponto ou espaco."""
        self.assertEqual(sanitize_filename("relatorio. "), "relatorio")

    def test_长_names_are_capped(self):
        self.assertLessEqual(len(sanitize_filename("a" * 200)), 120)


