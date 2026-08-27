import unittest

from PyQt6.QtCore import QUrl

from queue_table import supported_paths


class TestSupportedPaths(unittest.TestCase):
    def test_keeps_supported_extensions(self):
        urls = [QUrl.fromLocalFile("C:/docs/a.pdf"),
                QUrl.fromLocalFile("C:/docs/b.docx"),
                QUrl.fromLocalFile("C:/docs/c.pptx")]
        self.assertEqual(len(supported_paths(urls)), 3)

    def test_drops_unsupported_extensions(self):
        urls = [QUrl.fromLocalFile("C:/docs/a.pdf"),
                QUrl.fromLocalFile("C:/docs/notes.txt"),
                QUrl.fromLocalFile("C:/docs/img.png")]
        result = supported_paths(urls)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].endswith("a.pdf"))

    def test_extension_match_is_case_insensitive(self):
        urls = [QUrl.fromLocalFile("C:/docs/REPORT.PDF")]
        self.assertEqual(len(supported_paths(urls)), 1)

    def test_ignores_non_local_urls(self):
        urls = [QUrl("https://example.com/a.pdf")]
        self.assertEqual(supported_paths(urls), [])


if __name__ == "__main__":
    unittest.main()
