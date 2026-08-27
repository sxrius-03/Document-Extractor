import inspect
import unittest
from unittest.mock import patch

import engines.extract_pdf as extract_pdf
import engines.utils as utils


class TestOcrWiring(unittest.TestCase):
    """As chaves de OCR do painel eram gravadas e lidas por ninguem: o caminho
    estava hardcoded e o idioma era a constante OCR_LANG."""

    def tearDown(self):
        utils.configure_ocr({})

    def test_configure_ocr_uses_the_configured_path(self):
        with patch("config_schema.resolve_tesseract",
                   return_value="C:/t/tesseract.exe"):
            utils.configure_ocr({"ocr_enabled": True})
        self.assertEqual(utils.tesseract_cmd(), "C:/t/tesseract.exe")

    def test_ocr_disabled_reports_unavailable(self):
        with patch("config_schema.resolve_tesseract",
                   return_value="C:/t/tesseract.exe"):
            self.assertFalse(utils.configure_ocr({"ocr_enabled": False}))
        self.assertFalse(utils.ocr_available())

    def test_missing_tesseract_reports_unavailable_instead_of_crashing(self):
        with patch("config_schema.resolve_tesseract", return_value=None):
            self.assertFalse(utils.configure_ocr({"ocr_enabled": True}))

    def test_language_comes_from_the_config(self):
        with patch("config_schema.resolve_tesseract",
                   return_value="C:/t/tesseract.exe"), \
             patch("config_schema.resolve_ocr_languages", return_value="por+eng"):
            utils.configure_ocr({"ocr_enabled": True})
        self.assertEqual(utils.ocr_language(), "por+eng")

    def test_explicit_language_reaches_the_engine(self):
        with patch("config_schema.resolve_tesseract",
                   return_value="C:/t/tesseract.exe"):
            utils.configure_ocr({"ocr_enabled": True, "ocr_language": "eng"})
        self.assertEqual(utils.ocr_language(), "eng")

    def test_pytesseract_receives_the_resolved_path(self):
        if not getattr(utils, "_PYTESSERACT_IMPORTED", False):
            self.skipTest("pytesseract nao instalado")
        with patch("config_schema.resolve_tesseract",
                   return_value="C:/t/tesseract.exe"):
            utils.configure_ocr({"ocr_enabled": True})
        import pytesseract
        self.assertEqual(pytesseract.pytesseract.tesseract_cmd,
                         "C:/t/tesseract.exe")


class TestNoHardcodedEnvironment(unittest.TestCase):
    """Valor de ambiente hardcoded contraria o padrao de codigo seguro do
    ecossistema. Os palpites de autodeteccao vivem em config_schema."""

    def test_utils_has_no_hardcoded_tesseract_path(self):
        self.assertNotIn(r"C:\Program Files\Tesseract-OCR",
                         inspect.getsource(utils))

    def test_extract_pdf_has_no_hardcoded_tesseract_path(self):
        self.assertNotIn(r"C:\Program Files\Tesseract-OCR",
                         inspect.getsource(extract_pdf))

    def test_no_module_level_ocr_lang_constant(self):
        self.assertFalse(hasattr(utils, "OCR_LANG"))
        self.assertFalse(hasattr(extract_pdf, "OCR_LANG"))


if __name__ == "__main__":
    unittest.main()
