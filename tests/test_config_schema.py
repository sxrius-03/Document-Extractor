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


class TestImageDir(unittest.TestCase):
    def test_images_live_in_a_subfolder_of_the_markdown_dir(self):
        self.assertEqual(image_dir_for("C:/out"),
                         os.path.join("C:/out", "imagens"))


if __name__ == "__main__":
    unittest.main()
