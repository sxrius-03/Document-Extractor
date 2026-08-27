import os
import tempfile
import unittest
from unittest.mock import patch

import config_schema
from config_schema import (
    DEFAULT_CONFIG, image_dir_for, resolve_ocr_languages, resolve_tesseract,
)


class TestSchema(unittest.TestCase):
    def test_threads_default_matches_physical_cores(self):
        self.assertEqual(DEFAULT_CONFIG["num_threads"],
                         config_schema.default_threads())

    def test_default_threads_never_exceeds_logical_cpus(self):
        self.assertLessEqual(config_schema.default_threads(), os.cpu_count())

    def test_default_threads_is_at_least_one(self):
        self.assertGreaterEqual(config_schema.default_threads(), 1)

    def test_img_path_is_no_longer_part_of_the_schema(self):
        self.assertNotIn("img_path", DEFAULT_CONFIG)


class TestTesseract(unittest.TestCase):
    def test_configured_path_wins_when_it_exists(self):
        handle, fake = tempfile.mkstemp(suffix=".exe")
        os.close(handle)
        self.addCleanup(os.remove, fake)
        self.assertEqual(resolve_tesseract({"tesseract_path": fake}), fake)

    def test_falls_back_to_autodetect_when_configured_path_is_gone(self):
        with patch.object(config_schema, "_autodetect_tesseract",
                          return_value="C:/found/tesseract.exe"):
            found = resolve_tesseract({"tesseract_path": "C:/nao/existe.exe"})
        self.assertEqual(found, "C:/found/tesseract.exe")

    def test_returns_none_when_nothing_is_found(self):
        with patch.object(config_schema, "_autodetect_tesseract",
                          return_value=None):
            self.assertIsNone(resolve_tesseract({"tesseract_path": ""}))

    def test_empty_config_still_autodetects(self):
        with patch.object(config_schema, "_autodetect_tesseract",
                          return_value="C:/found/tesseract.exe"):
            self.assertEqual(resolve_tesseract({}), "C:/found/tesseract.exe")


class TestOcrLanguages(unittest.TestCase):
    def test_auto_joins_every_installed_language(self):
        with patch.object(config_schema, "installed_languages",
                          return_value=["eng", "osd", "por"]):
            self.assertEqual(resolve_ocr_languages({"ocr_language": "auto"}),
                             "por+eng")

    def test_auto_puts_portuguese_first(self):
        with patch.object(config_schema, "installed_languages",
                          return_value=["eng", "por"]):
            self.assertTrue(
                resolve_ocr_languages({"ocr_language": "auto"}).startswith("por"))

    def test_osd_is_never_an_ocr_language(self):
        # osd detecta orientacao e script, nao le texto: passar como idioma
        # de OCR faz o Tesseract falhar
        with patch.object(config_schema, "installed_languages",
                          return_value=["osd", "eng"]):
            self.assertNotIn("osd", resolve_ocr_languages({"ocr_language": "auto"}))

    def test_explicit_language_is_respected(self):
        self.assertEqual(resolve_ocr_languages({"ocr_language": "eng"}), "eng")

    def test_auto_with_nothing_installed_falls_back_to_por(self):
        with patch.object(config_schema, "installed_languages", return_value=[]):
            self.assertEqual(resolve_ocr_languages({"ocr_language": "auto"}),
                             "por")

    def test_blank_language_is_treated_as_auto(self):
        with patch.object(config_schema, "installed_languages",
                          return_value=["por", "eng"]):
            self.assertEqual(resolve_ocr_languages({"ocr_language": "  "}),
                             "por+eng")


class TestImageDir(unittest.TestCase):
    def test_images_live_in_a_subfolder_of_the_markdown_dir(self):
        self.assertEqual(image_dir_for("C:/out"),
                         os.path.join("C:/out", "imagens"))


if __name__ == "__main__":
    unittest.main()
