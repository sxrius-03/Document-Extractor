import os
import subprocess
import sys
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


class TestHubKernelsEnvDefault(unittest.TestCase):
    def test_parser_import_sets_use_hub_kernels_0_before_heavy_imports(self):
        """DOC-ONLY (licoes-projetos/document-extractor.md:219): no Windows o
        transformers liga use_kernels e importa triton, que nao existe aqui.
        O default precisa estar no ambiente ja no import do parser, antes de
        qualquer import pesado (docling/transformers sao lazy)."""
        env = {k: v for k, v in os.environ.items() if k != "USE_HUB_KERNELS"}
        code = (
            "import sys\n"
            "import engines.parser\n"
            "import os\n"
            "print(os.environ.get('USE_HUB_KERNELS', ''))\n"
            "print('transformers' in sys.modules)\n"
            "print('docling' in sys.modules)\n"
        )
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True,
            env=env, cwd=repo_root, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(lines, ["0", "False", "False"])


if __name__ == "__main__":
    unittest.main()
