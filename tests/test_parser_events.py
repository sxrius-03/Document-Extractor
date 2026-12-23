import os
import subprocess
import sys
import tempfile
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


# Filho spawnado (Windows) so herda ambiente/PYTHONPATH do pai: este
# sitecustomize, gated por env, troca o parse_document do filho por um
# os._exit(3) no meio da execucao -- morte dura tipo segfault/OOM do Docling,
# sem tocar codigo de produto nem o processo pai (ja iniciado).
_SPAWN_KILL_SITECUSTOMIZE = (
    "import os, sys\n"
    "if os.environ.get('DE_SPAWN_KILL_CHILD') == '1':\n"
    "    _root = os.environ.get('DE_SPAWN_KILL_ROOT', '')\n"
    "    if _root and _root not in sys.path:\n"
    "        sys.path.insert(0, _root)\n"
    "    import engines.parser as _p\n"
    "    def _boom(file_path, on_event=None, config_override=None, **kw):\n"
    "        if on_event is not None:\n"
    "            on_event({'type': 'log', 'message': 'child alive'})\n"
    "        os._exit(3)\n"
    "    _p.parse_document = _boom\n"
)


class TestSpawnedChildDeath(unittest.TestCase):
    def test_run_one_reports_error_when_spawned_child_dies_mid_run(self):
        """licoes-projetos/document-extractor.md:146 (spawn Windows): processo
        filho real morre no meio da extracao -> batch._run_one devolve erro
        'Worker morreu sem resultado', sem travar ate o timeout."""
        import batch

        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory(prefix="de_spawn_kill_") as stub_dir:
            with open(os.path.join(stub_dir, "sitecustomize.py"), "w", encoding="utf-8") as fh:
                fh.write(_SPAWN_KILL_SITECUSTOMIZE)
            env = {
                "PYTHONPATH": stub_dir,
                "DE_SPAWN_KILL_CHILD": "1",
                "DE_SPAWN_KILL_ROOT": repo_root,
            }
            with patch.dict(os.environ, env):
                res = batch._run_one("C:/docs/a.pdf", timeout=20)
        self.assertFalse(res["success"])
        self.assertIn("Worker morreu sem resultado", res["error"])
        self.assertIn("exitcode 3", res["error"])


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
