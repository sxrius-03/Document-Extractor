import json
import os
import tempfile
import unittest
from unittest.mock import patch

import config_schema
from config_schema import DEFAULT_CONFIG, image_dir_for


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

    def test_ocr_keys_are_gone(self):
        """O OCR de recorte saiu; chave que nao controla nada e configuracao
        decorativa, que este projeto ja pagou para descobrir."""
        for key in ("ocr_enabled", "ocr_language", "tesseract_path"):
            self.assertNotIn(key, DEFAULT_CONFIG)


class TestDocxPathConfig(unittest.TestCase):
    def test_default_config_has_docx_path(self):
        self.assertEqual(DEFAULT_CONFIG["docx_path"], "")

    def test_load_config_keeps_stored_docx_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            stored = os.path.join(tmp, "config.json")
            with open(stored, "w", encoding="utf-8") as handle:
                json.dump({"docx_path": "C:/saida"}, handle)
            with patch.object(config_schema, "CONFIG_PATH", stored):
                self.assertEqual(config_schema.load_config()["docx_path"], "C:/saida")


class TestImageDir(unittest.TestCase):
    def test_images_live_in_a_subfolder_of_the_markdown_dir(self):
        self.assertEqual(image_dir_for("C:/out"),
                         os.path.join("C:/out", "imagens"))


if __name__ == "__main__":
    unittest.main()
