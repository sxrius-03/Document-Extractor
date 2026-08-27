import unittest
from queue import Queue   # sincrona: multiprocessing.Queue entrega por thread e da flaky
from unittest.mock import patch

from engines import parser


class TestParserEvents(unittest.TestCase):
    def test_parse_document_without_callback_keeps_old_contract(self):
        with patch.object(parser, "check_docling", return_value=False):
            res = parser.parse_document("C:/docs/a.pdf")
        self.assertIn("success", res)

    def test_parse_document_emits_start_log_when_callback_given(self):
        events = []
        with patch.object(parser, "check_docling", return_value=False):
            parser.parse_document("C:/docs/a.pdf", on_event=events.append)
        self.assertTrue(any(e["type"] == "log" for e in events))

    def test_worker_puts_tagged_result_on_queue(self):
        q = Queue()
        with patch.object(parser, "check_docling", return_value=False):
            parser.parser_worker("C:/docs/a.pdf", q)
        seen = []
        while not q.empty():
            seen.append(q.get_nowait())
        self.assertTrue(all("type" in m for m in seen))
        self.assertEqual(seen[-1]["type"], "result")

    def test_worker_crash_still_emits_a_result(self):
        q = Queue()
        with patch.object(parser, "parse_document", side_effect=RuntimeError("boom")):
            parser.parser_worker("C:/docs/a.pdf", q)
        seen = []
        while not q.empty():
            seen.append(q.get_nowait())
        self.assertEqual(seen[-1]["type"], "result")
        self.assertFalse(seen[-1]["success"])
        self.assertIn("boom", seen[-1]["error"])


if __name__ == "__main__":
    unittest.main()
