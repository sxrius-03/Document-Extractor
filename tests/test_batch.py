import inspect
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import batch


class TestConvertBatch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_batch_")
        self.src = tempfile.mkdtemp(prefix="de_src_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(shutil.rmtree, self.src, True)

    def _make(self, name):
        """convert_batch exige arquivo existente, entao o teste cria de fato."""
        path = os.path.join(self.src, name)
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write("x")
        return path

    def test_does_not_import_qt(self):
        """Um agente headless nao pode depender de PyQt6 nem de display.

        Checa os imports de verdade via AST: procurar a string "PyQt6" no
        texto do modulo acusaria ate a docstring que explica a regra.
        """
        import ast
        tree = ast.parse(inspect.getsource(batch))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertNotIn("PyQt6", imported)

    def test_writes_one_markdown_per_input(self):
        with patch.object(batch, "_run_one",
                          side_effect=lambda p, **k: {
                              "success": True,
                              "text": "# " + os.path.basename(p)}):
            results = batch.convert_batch([self._make("a.pdf"), self._make("b.pdf")],
                                          md_dir=self.dir)
        self.assertEqual(len(results), 2)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.md", "b.md"])

    def test_a_failure_does_not_stop_the_batch(self):
        def flaky(path, **kwargs):
            if "b" in os.path.basename(path):
                return {"success": False, "error": "boom"}
            return {"success": True, "text": "# ok"}

        with patch.object(batch, "_run_one", side_effect=flaky):
            results = batch.convert_batch(
                [self._make("a.pdf"), self._make("b.pdf"), self._make("c.pdf")],
                md_dir=self.dir)
        self.assertEqual([r["success"] for r in results], [True, False, True])
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.md", "c.md"])

    def test_result_carries_the_output_path(self):
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            results = batch.convert_batch([self._make("a.pdf")], md_dir=self.dir)
        self.assertEqual(results[0]["output"], os.path.join(self.dir, "a.md"))

    def test_failed_result_keeps_the_real_error(self):
        with patch.object(batch, "_run_one",
                          return_value={"success": False,
                                        "error": "std::bad_alloc"}):
            results = batch.convert_batch([self._make("a.pdf")], md_dir=self.dir)
        self.assertIn("bad_alloc", results[0]["error"])
        self.assertIsNone(results[0]["output"])

    def test_unsupported_extension_is_rejected_without_running(self):
        with patch.object(batch, "_run_one") as run:
            results = batch.convert_batch([self._make("notas.txt")], md_dir=self.dir)
        run.assert_not_called()
        self.assertFalse(results[0]["success"])
        self.assertIn("txt", results[0]["error"].lower())

    def test_events_reach_the_caller_when_a_callback_is_given(self):
        seen = []

        def fake(path, on_event=None, **kwargs):
            on_event({"type": "log", "level": "info", "message": "oi"})
            return {"success": True, "text": "# t"}

        with patch.object(batch, "_run_one", side_effect=fake):
            batch.convert_batch([self._make("a.pdf")], md_dir=self.dir,
                                on_event=seen.append)
        self.assertEqual(len(seen), 1)

    def test_output_dir_is_created_when_missing(self):
        target = os.path.join(self.dir, "novo", "fundo")
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            batch.convert_batch([self._make("a.pdf")], md_dir=target)
        self.assertTrue(os.path.exists(os.path.join(target, "a.md")))

    def test_batch_never_rewrites_the_saved_config(self):
        """Um lote do agente com --out nao pode repontar a pasta padrao da
        GUI. Rodar em lote e uso, nao reconfiguracao."""
        import config_schema
        before = io.open(config_schema.CONFIG_PATH, encoding="utf-8").read()
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            batch.convert_batch([self._make("a.pdf")], md_dir=self.dir,
                                overrides={"device": "cpu", "num_threads": 2})
        after = io.open(config_schema.CONFIG_PATH, encoding="utf-8").read()
        self.assertEqual(before, after)

    def test_overrides_reach_the_worker_without_touching_disk(self):
        seen = {}

        def capture(path, on_event=None, config_override=None, **kwargs):
            seen["cfg"] = config_override
            return {"success": True, "text": "# t"}

        with patch.object(batch, "_run_one", side_effect=capture):
            batch.convert_batch([self._make("a.pdf")], md_dir=self.dir,
                                overrides={"device": "cpu"})
        self.assertEqual(seen["cfg"]["device"], "cpu")
        self.assertEqual(seen["cfg"]["md_path"], os.path.abspath(self.dir))

    def test_non_ascii_content_is_written_as_utf8(self):
        with patch.object(batch, "_run_one",
                          return_value={"success": True,
                                        "text": "# Incidência de espectros"}):
            batch.convert_batch([self._make("a.pdf")], md_dir=self.dir)
        with io.open(os.path.join(self.dir, "a.md"), encoding="utf-8") as f:
            self.assertIn("Incidência", f.read())


class TestCli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_cli_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_json_output_is_machine_readable(self):
        with patch.object(batch, "convert_batch",
                          return_value=[{"input": "a.pdf", "success": True,
                                         "output": "a.md", "error": None}]):
            buf = io.StringIO()
            code = batch.main(["a.pdf", "--out", self.dir, "--json"],
                              stdout=buf)
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(buf.getvalue())[0]["success"])

    def test_exit_code_is_nonzero_when_a_file_fails(self):
        with patch.object(batch, "convert_batch",
                          return_value=[{"input": "a.pdf", "success": False,
                                         "output": None, "error": "boom"}]):
            code = batch.main(["a.pdf", "--out", self.dir, "--json"],
                              stdout=io.StringIO())
        self.assertEqual(code, 1)

    def test_missing_file_is_reported_per_file_not_as_a_blanket_error(self):
        """Um agente prefere um JSON dizendo qual arquivo faltou a um exit
        code generico para o lote inteiro."""
        results = batch.convert_batch([os.path.join(self.dir, "sumiu.pdf")],
                                      md_dir=self.dir)
        self.assertFalse(results[0]["success"])
        self.assertIn("nao encontrado", results[0]["error"].lower())

    def test_no_input_is_an_error_not_a_silent_success(self):
        code = batch.main(["--out", self.dir, "--json"], stdout=io.StringIO())
        self.assertNotEqual(code, 0)

    def test_flags_reach_convert_batch(self):
        with patch.object(batch, "convert_batch", return_value=[]) as conv:
            batch.main(["a.pdf", "--out", self.dir, "--device", "cpu",
                        "--threads", "4", "--no-ocr", "--lang", "eng",
                        "--json"], stdout=io.StringIO())
        overrides = conv.call_args.kwargs["overrides"]
        self.assertEqual(overrides["device"], "cpu")
        self.assertEqual(overrides["num_threads"], 4)
        self.assertFalse(overrides["ocr_enabled"])
        self.assertEqual(overrides["ocr_language"], "eng")

    def test_glob_is_expanded(self):
        pdf = os.path.join(self.dir, "doc.pdf")
        with io.open(pdf, "w", encoding="utf-8") as f:
            f.write("x")
        with patch.object(batch, "convert_batch", return_value=[]) as conv:
            batch.main([os.path.join(self.dir, "*.pdf"), "--out", self.dir,
                        "--json"], stdout=io.StringIO())
        self.assertEqual(conv.call_args.args[0], [pdf])


if __name__ == "__main__":
    unittest.main()
