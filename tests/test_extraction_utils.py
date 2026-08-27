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
    _apply_sub,
    _apply_sup,
    get_easyocr_reader,
    _ocr_image,
    _ocr_inline_easyocr,
    extract_images_with_ocr,
    inject_ocr_into_markdown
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


class TestExtractionUtils(unittest.TestCase):

    @patch("engines.utils._ocr_image")
    def test_crop_size_thresholds(self, mock_ocr_image):
        """Verify crop size threshold filtering works correctly for save and OCR actions."""
        mock_ocr_image.return_value = "MOCK_OCR"

        mock_doc = MagicMock()
        mock_doc.pictures = [
            MockPicture((100, 100), 1),  # Big: should save file and perform OCR
            MockPicture((50, 50), 2),    # Medium: should NOT save file but perform OCR
            MockPicture((5, 5), 3)       # Tiny: should NOT save file and NOT perform OCR
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            fig_count, results = extract_images_with_ocr(
                mock_doc, temp_dir, "test_doc", start_index=1, use_gpu=False
            )

            # Assertions
            self.assertEqual(fig_count, 1)  # Only the big figure is saved
            self.assertEqual(len(results), 3)

            # First picture: 100x100
            img_rel_1, page_1, ocr_1, is_fig_1 = results[0]
            self.assertEqual(page_1, 1)
            self.assertTrue(is_fig_1)
            self.assertEqual(ocr_1, "MOCK_OCR")
            self.assertIsNotNone(img_rel_1)
            # Verify file exists
            saved_file_1 = os.path.join(temp_dir, os.path.basename(img_rel_1))
            self.assertTrue(os.path.exists(saved_file_1))

            # Second picture: 50x50
            img_rel_2, page_2, ocr_2, is_fig_2 = results[1]
            self.assertEqual(page_2, 2)
            self.assertFalse(is_fig_2)
            self.assertEqual(ocr_2, "MOCK_OCR")
            self.assertIsNone(img_rel_2)

            # Third picture: 5x5
            img_rel_3, page_3, ocr_3, is_fig_3 = results[2]
            self.assertEqual(page_3, 3)
            self.assertFalse(is_fig_3)
            self.assertEqual(ocr_3, "")  # Bypassed because height/width < 8px
            self.assertIsNone(img_rel_3)

    @patch("engines.utils.get_easyocr_reader")
    def test_baseline_classification_logic(self, mock_get_reader):
        """Verify EasyOCR bounding boxes categorize subscripts, superscripts, and baseline text."""
        mock_reader = MagicMock()
        mock_get_reader.return_value = mock_reader

        # Simulated EasyOCR results for upscaled image of height 100 (img_h = 100)
        # Format: [(bbox, text, confidence)]
        # Bbox: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
        # Thresholds: sub_thresh = 45, sup_thresh = 55, small_limit = 55
        mock_reader.readtext.return_value = [
            ([[10, 50], [30, 50], [30, 65], [10, 65]], "2", 0.95),  # is_small=True, y_top=50 > sub_thresh(45) -> Subscript
            ([[40, 10], [60, 10], [60, 25], [40, 25]], "3", 0.92),  # is_small=True, y_bot=25 < sup_thresh(55) -> Superscript
            ([[70, 30], [90, 30], [90, 70], [70, 70]], "X", 0.99)   # is_small=False (height=40 < 55, wait, height < 55 is small, but y_top=30 <= 45 and y_bot=70 >= 55 -> Normal)
        ]

        img = PILImage.new("RGB", (10, 13))  # Upscaled 8x will be 80x104
        result = _ocr_inline_easyocr(img, use_gpu=False)

        # 2 -> ₂
        # 3 -> ³
        # X -> X
        # Sorted by x coord: x=10 (₂), x=40 (³), x=70 (X) -> ₂³X
        self.assertEqual(result, "₂³X")

    @patch("engines.utils.ocr_available", lambda: False)
    @patch("engines.utils.get_easyocr_reader", return_value=None)
    def test_missing_dependency_fallback(self, mock_get_reader):
        """Verify system degrades gracefully if Tesseract or EasyOCR are missing, saving images anyway."""
        mock_doc = MagicMock()
        mock_doc.pictures = [
            MockPicture((100, 100), 1)
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            fig_count, results = extract_images_with_ocr(
                mock_doc, temp_dir, "test_fallback", start_index=1, use_gpu=False
            )

            self.assertEqual(fig_count, 1)
            self.assertEqual(len(results), 1)

            img_rel, page, ocr_text, is_fig = results[0]
            self.assertTrue(is_fig)
            self.assertEqual(ocr_text, "")  # OCR text is bypassed safely
            self.assertIsNotNone(img_rel)

            saved_file = os.path.join(temp_dir, os.path.basename(img_rel))
            self.assertTrue(os.path.exists(saved_file))

    def test_inject_ocr_into_markdown(self):
        """Verify image references and blockquotes are correctly formatted or omitted."""
        md_text = "This is a paragraph.\n<!-- image -->\nThis is normal inline formula: <!-- image -->\nAnd a figure without text: <!-- image -->"
        ocr_results = [
            ("_imagens/doc/p1_fig1.png", 1, "Detected Figure Text", True),
            (None, 1, "H₂O", False),
            ("_imagens/doc/p1_fig2.png", 1, "", True),  # No text returned from OCR
        ]

        output = inject_ocr_into_markdown(md_text, ocr_results)

        # Figure with OCR -> image reference + blockquote
        self.assertIn("![Figura pág.1](_imagens/doc/p1_fig1.png)", output)
        self.assertIn("> **Texto na imagem:**\n> Detected Figure Text", output)

        # Inline formula -> inline inside backticks
        self.assertIn("`H₂O`", output)

        # Figure without OCR -> image reference, NO blockquote
        self.assertIn("![Figura pág.1](_imagens/doc/p1_fig2.png)", output)
        self.assertNotIn("Texto na imagem", output.split("![Figura pág.1](_imagens/doc/p1_fig2.png)")[1])

    def test_clean_markdown(self):
        """Verify clean_markdown strips out floating page numbers and too many blank lines."""
        bad_md = "Heading 1\n\n\n\n\nSome text here.\n   42   \nMore text."
        cleaned = clean_markdown(bad_md)
        self.assertIn("Heading 1\n\n\nSome text here.", cleaned)
        self.assertNotIn("42", cleaned)


if __name__ == "__main__":
    unittest.main()


class TestDiacriticRepair(unittest.TestCase):
    """PDFs gerados por LaTeX escrevem o acento como GLIFO SEPARADO.

    "funcao" sai do Docling como "fun" + U+00B8 + espaco + "c" + U+02DC +
    espaco + "ao". Nao e bug do Docling nem de encoding de leitura: o PDF nao
    tem a letra composta em lugar nenhum. Recompor e trabalho de pos-processo.
    """

    def test_cedilla_and_tilde_compose_into_the_word(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("fun\u00b8 c\u02dc ao"), "fun\u00e7\u00e3o")

    def test_acute_over_dotless_i(self):
        """LaTeX usa i sem pingo debaixo do acento; NFC nao compoe U+0131."""
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("dom\u00b4 \u0131nio"), "dom\u00ednio")

    def test_standalone_accent_keeps_the_word_break(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("A \u00b4 e o dom\u00ednio"),
                         "A \u00e9 o dom\u00ednio")

    def test_circumflex_composes(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("ex\u02c6 encia"), "ex\u00eancia")

    def test_untouched_when_there_is_nothing_to_repair(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("funcao ja correta"), "funcao ja correta")

    def test_clean_markdown_repairs_diacritics(self):
        self.assertIn("Fun\u00e7\u00e3o", clean_markdown("## Fun\u00b8 c\u02dc ao"))
