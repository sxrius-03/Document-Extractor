import inspect
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import batch


class TestExpandInputsByFlow(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_expand_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        with io.open(os.path.join(self.dir, "a.pdf"), "wb") as handle:
            handle.write(b"%PDF-1.7\n")
        with io.open(os.path.join(self.dir, "b.png"), "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 4)

    def test_md_flow_ignores_images_in_folders(self):
        found = [os.path.basename(p) for p, _root in batch.expand_inputs([self.dir])]
        self.assertEqual(found, ["a.pdf"])

    def test_docx_flow_takes_pdfs_and_images(self):
        found = [os.path.basename(p)
                 for p, _root in batch.expand_inputs([self.dir], flow="docx")]
        self.assertEqual(found, ["a.pdf", "b.png"])


class TestConvertBatch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_batch_")
        self.src = tempfile.mkdtemp(prefix="de_src_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(shutil.rmtree, self.src, True)

    # o tipo do documento vem do CONTEUDO, entao o arquivo de teste precisa
    # comecar como o formato que o nome promete
    HEADERS = {".pdf": b"%PDF-1.7\n", ".docx": None, ".pptx": None}

    def _make(self, name):
        """convert_batch exige arquivo existente, entao o teste cria de fato."""
        path = os.path.join(self.src, name)
        extension = os.path.splitext(name)[1].lower()
        header = self.HEADERS.get(extension)
        if header is None and extension in (".docx", ".pptx"):
            import zipfile
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml" if extension == ".docx"
                                 else "ppt/presentation.xml", "x")
            return path
        with io.open(path, "wb") as handle:
            handle.write(header or b"x")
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
        logs = [e for e in seen if e["type"] == "log"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["message"], "oi")

    def test_output_dir_is_created_when_missing(self):
        target = os.path.join(self.dir, "novo", "fundo")
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            batch.convert_batch([self._make("a.pdf")], md_dir=target)
        self.assertTrue(os.path.exists(os.path.join(target, "a.md")))

    def test_emits_file_start_and_file_done_around_each_file(self):
        seen = []
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            batch.convert_batch([self._make("a.pdf"), self._make("b.pdf")],
                                md_dir=self.dir, on_event=seen.append)
        kinds = [e["type"] for e in seen]
        self.assertEqual(kinds.count("file_start"), 2)
        self.assertEqual(kinds.count("file_done"), 2)

    def test_batch_events_carry_the_position_in_the_queue(self):
        seen = []
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            batch.convert_batch([self._make("a.pdf"), self._make("b.pdf")],
                                md_dir=self.dir, on_event=seen.append)
        starts = [e for e in seen if e["type"] == "file_start"]
        self.assertEqual([e["index"] for e in starts], [1, 2])
        self.assertTrue(all(e["batch_total"] == 2 for e in starts))

    def test_worker_events_are_tagged_with_the_file_they_belong_to(self):
        """Sem isto, um progresso 20/60 no meio do lote nao diz de quem e."""
        seen = []
        pdf = self._make("a.pdf")

        def fake(path, on_event=None, **kwargs):
            on_event({"type": "progress", "current": 20, "total": 60})
            return {"success": True, "text": "# t"}

        with patch.object(batch, "_run_one", side_effect=fake):
            batch.convert_batch([pdf], md_dir=self.dir, on_event=seen.append)
        progress = [e for e in seen if e["type"] == "progress"]
        self.assertEqual(progress[0]["file"], pdf)
        self.assertEqual(progress[0]["index"], 1)
        # o total de PAGINAS do worker sobrevive ao carimbo do lote
        self.assertEqual(progress[0]["current"], 20)
        self.assertEqual(progress[0]["total"], 60)
        self.assertEqual(progress[0]["batch_total"], 1)

    def test_file_done_reports_the_outcome(self):
        seen = []
        with patch.object(batch, "_run_one",
                          return_value={"success": False, "error": "boom"}):
            batch.convert_batch([self._make("a.pdf")], md_dir=self.dir,
                                on_event=seen.append)
        done = [e for e in seen if e["type"] == "file_done"][0]
        self.assertFalse(done["success"])
        self.assertIn("boom", done["error"])

    def test_an_unsupported_file_still_reports_start_and_done(self):
        """O agente conta eventos para saber que o lote andou; pular um
        arquivo em silencio quebraria essa contagem."""
        seen = []
        batch.convert_batch([self._make("notas.txt")], md_dir=self.dir,
                            on_event=seen.append)
        kinds = [e["type"] for e in seen]
        self.assertIn("file_start", kinds)
        self.assertIn("file_done", kinds)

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


class TestResume(unittest.TestCase):
    """`resume=True` pula o que ja converteu com sucesso e a fonte nao mudou."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_resume_")
        self.src = tempfile.mkdtemp(prefix="de_resume_src_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(shutil.rmtree, self.src, True)

    def _pdf(self, name):
        path = os.path.join(self.src, name)
        with io.open(path, "wb") as handle:
            handle.write(b"%PDF-1.7\n")
        return path

    def test_second_run_skips_the_already_converted_file(self):
        path = self._pdf("a.pdf")
        calls = []
        with patch.object(batch, "_run_one",
                          side_effect=lambda p, **k: calls.append(p) or
                          {"success": True, "text": "# a"}):
            batch.convert_batch([path], md_dir=self.dir, resume=True)
            batch.convert_batch([path], md_dir=self.dir, resume=True)
        self.assertEqual(calls, [path])

    def test_editing_the_source_forces_reconversion(self):
        path = self._pdf("a.pdf")
        calls = []
        with patch.object(batch, "_run_one",
                          side_effect=lambda p, **k: calls.append(p) or
                          {"success": True, "text": "# a"}):
            batch.convert_batch([path], md_dir=self.dir, resume=True)
            os.utime(path, (0, __import__("time").time() + 10))
            batch.convert_batch([path], md_dir=self.dir, resume=True)
        self.assertEqual(calls, [path, path])

    def test_without_resume_nothing_is_skipped_or_logged(self):
        path = self._pdf("a.pdf")
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# a"}):
            batch.convert_batch([path], md_dir=self.dir)
            batch.convert_batch([path], md_dir=self.dir)
        self.assertNotIn(".conversion_log.ndjson", os.listdir(self.dir))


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

    def test_progress_flag_streams_ndjson_to_stderr(self):
        """stdout fica so com o resultado final, para o agente parsear de uma
        vez; o progresso corre em stderr, linha a linha."""
        err = io.StringIO()

        def fake(paths, **kwargs):
            kwargs["on_event"]({"type": "file_start", "file": "a.pdf",
                                "index": 1, "batch_total": 1})
            return [{"input": "a.pdf", "success": True, "output": "a.md",
                     "error": None}]

        with patch.object(batch, "convert_batch", side_effect=fake):
            out = io.StringIO()
            batch.main(["a.pdf", "--out", self.dir, "--json", "--progress"],
                       stdout=out, stderr=err)
        lines = [line for line in err.getvalue().splitlines() if line.strip()]
        self.assertEqual(json.loads(lines[0])["type"], "file_start")
        self.assertTrue(json.loads(out.getvalue())[0]["success"])

    def test_glob_is_expanded(self):
        pdf = os.path.join(self.dir, "doc.pdf")
        with io.open(pdf, "wb") as f:
            f.write(b"%PDF-1.7\n")
        with patch.object(batch, "convert_batch", return_value=[]) as conv:
            batch.main([os.path.join(self.dir, "*.pdf"), "--out", self.dir,
                        "--json"], stdout=io.StringIO())
        # o par carrega a raiz da arvore; glob nao tem raiz
        self.assertEqual(conv.call_args.args[0], [(pdf, None)])


class TestCliEcho(unittest.TestCase):
    """A saida legivel do CLI (sem --json) quebrava com KeyError: o evento
    file_start carrega batch_total, e o echo lia total."""

    def test_plain_run_prints_progress_without_crashing(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(batch, "convert_batch") as conv:
            def run(paths, on_event=None, **kwargs):
                on_event({"type": "file_start", "file": "a.pdf", "index": 1,
                          "batch_total": 1})
                return [{"input": "a.pdf", "success": True, "output": "a.md",
                         "error": None}]
            conv.side_effect = run
            code = batch.main(["a.pdf"], stdout=out, stderr=err)
        self.assertEqual(code, 0)
        self.assertIn("[1/1]", err.getvalue())


if __name__ == "__main__":
    unittest.main()


class TestFolderMirroring(unittest.TestCase):
    """Uma pasta com subpastas entra; a mesma arvore sai do outro lado.

    Achatar tudo numa pasta so destroi a organizacao que o usuario ja tinha
    (e faz dois "Handout 001" de unidades diferentes colidirem pelo nome).
    """

    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="de_out_")
        self.src = tempfile.mkdtemp(prefix="de_tree_")
        self.addCleanup(shutil.rmtree, self.out, True)
        self.addCleanup(shutil.rmtree, self.src, True)
        self._touch("raiz.pdf")
        self._touch(os.path.join("Unidade I", "a.pdf"))
        self._touch(os.path.join("Unidade II", "sub", "b.docx"))
        self._touch(os.path.join("Unidade II", "leiame.txt"))

    def _touch(self, relative):
        path = os.path.join(self.src, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        extension = os.path.splitext(path)[1].lower()
        if extension == ".docx":
            import zipfile
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml", "x")
            return path
        with io.open(path, "wb") as handle:
            handle.write(b"%PDF-1.7\n" if extension == ".pdf" else b"x")
        return path

    def test_expand_walks_a_directory_and_keeps_the_root(self):
        pairs = batch.expand_inputs([self.src])
        found = sorted(os.path.relpath(p, self.src) for p, _ in pairs)
        self.assertEqual(found, sorted([
            os.path.join("Unidade I", "a.pdf"),
            os.path.join("Unidade II", "sub", "b.docx"),
            "raiz.pdf"]))
        self.assertTrue(all(root == self.src for _, root in pairs))

    def test_expand_keeps_plain_files_rootless(self):
        self.assertEqual(batch.expand_inputs(["a.pdf"]), [("a.pdf", None)])

    def test_output_mirrors_the_input_tree(self):
        with patch.object(batch, "_run_one",
                          side_effect=lambda p, **k: {"success": True,
                                                      "text": "# t"}):
            batch.convert_batch(batch.expand_inputs([self.src]), md_dir=self.out)
        for relative in ["raiz.md",
                         os.path.join("Unidade I", "a.md"),
                         os.path.join("Unidade II", "sub", "b.md")]:
            self.assertTrue(os.path.exists(os.path.join(self.out, relative)),
                            f"faltou {relative}")

    def test_images_follow_the_markdown_into_the_mirrored_folder(self):
        """O parser deriva a pasta de imagens de md_path, entao md_path tem de
        chegar ao worker ja apontando para a subpasta espelhada."""
        seen = {}

        def spy(path, config_override=None, **kwargs):
            seen[os.path.basename(path)] = config_override["md_path"]
            return {"success": True, "text": "# t"}

        with patch.object(batch, "_run_one", side_effect=spy):
            batch.convert_batch(batch.expand_inputs([self.src]), md_dir=self.out)
        self.assertEqual(seen["a.pdf"], os.path.join(self.out, "Unidade I"))
        self.assertEqual(seen["raiz.pdf"], self.out)

    def test_flat_file_list_still_lands_flat(self):
        """Nao regride o caso antigo: sem pasta de origem, sem espelho."""
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            batch.convert_batch([os.path.join(self.src, "Unidade I", "a.pdf")],
                                md_dir=self.out)
        self.assertEqual(os.listdir(self.out), ["a.md"])


SAMPLE_PDF = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "Present Perfect x Present Perfect Continuous.pdf")


def _run_inline(path, on_event=None, config_override=None, **_):
    """Dublê do _run_one do fluxo docx: mesma funcao, sem subprocesso."""
    from engines.to_docx import convert_to_docx

    return convert_to_docx(path, config_override["docx_target"], config_override,
                           lambda **event: on_event(event) if on_event else None)


class TestDocxFlow(unittest.TestCase):
    """Fluxo PDF/imagem -> DOCX pela API de lote (flow="docx")."""

    def setUp(self):
        self.src = tempfile.mkdtemp(prefix="de_docxsrc_")
        self.out = tempfile.mkdtemp(prefix="de_docxout_")
        self.addCleanup(shutil.rmtree, self.src, True)
        self.addCleanup(shutil.rmtree, self.out, True)

    def _file(self, name, data):
        path = os.path.join(self.src, name)
        with io.open(path, "wb") as handle:
            handle.write(data)
        return path

    def _sample(self, name):
        path = os.path.join(self.src, name)
        shutil.copy(SAMPLE_PDF, path)
        return path

    def _encrypted(self, name):
        import fitz

        path = os.path.join(self.src, name)
        doc = fitz.open(SAMPLE_PDF)
        doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256,
                 owner_pw="dono", user_pw="usuario")
        doc.close()
        return path

    def _zip_file(self, name, marker):
        import zipfile

        path = os.path.join(self.src, name)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(marker, "x")
        return path

    def test_unsupported_formats_are_rejected_and_the_rest_runs(self):
        docx_path = self._zip_file("nota.docx", "word/document.xml")
        pptx_path = self._zip_file("slides.pptx", "ppt/presentation.xml")
        with patch.object(batch, "_run_one", side_effect=_run_inline) as run:
            results = batch.convert_batch([docx_path, pptx_path, self._sample("a.pdf")],
                                          md_dir=self.out, flow="docx")
        self.assertFalse(results[0]["success"])
        self.assertIn("neste fluxo", results[0]["error"])
        self.assertFalse(results[1]["success"])
        self.assertIn("neste fluxo", results[1]["error"])
        self.assertTrue(results[2]["success"], results[2]["error"])
        run.assert_called_once()

    def test_docx_flow_end_to_end_mirrors_tree_and_reports_engines(self):
        """Pasta de entrada -> docx_path espelhado. PDF digital pelo layout,
        PNG pelo OCR (convert_with_docling mockado: sem modelo nesta suite)."""
        import docx as docx_lib
        import fitz

        os.makedirs(os.path.join(self.src, "unidade"))
        shutil.copy(SAMPLE_PDF, os.path.join(self.src, "unidade", "a.pdf"))
        with open(os.path.join(self.src, "scan.png"), "wb") as handle:
            handle.write(fitz.open(SAMPLE_PDF)[0].get_pixmap(dpi=100).tobytes("png"))
        seen = []
        with patch("engines.to_docx.convert_with_docling",
                   return_value=docx_lib.Document()) as ocr, \
                patch.object(batch, "_run_one", side_effect=_run_inline):
            results = batch.convert_batch(batch.expand_inputs([self.src], flow="docx"),
                                          on_event=seen.append, flow="docx",
                                          overrides={"docx_path": self.out})
        self.assertTrue(all(r["success"] for r in results), results)
        self.assertEqual(sorted(r["output"] for r in results),
                         sorted([os.path.join(self.out, "scan.docx"),
                                 os.path.join(self.out, "unidade", "a.docx")]))
        self.assertEqual(ocr.call_count, 1)
        self.assertEqual(sorted(e["engine"] for e in seen if e["type"] == "engine"),
                         ["layout", "ocr"])
        done = [e for e in seen if e["type"] == "file_done"]
        self.assertEqual(len(done), 2)
        self.assertTrue(all(e["success"] for e in done))

    def test_docx_flow_without_output_dir_fails_per_file(self):
        """Fail closed: sem docx_path nem --out, nao grava ao lado da origem."""
        pdf = self._sample("a.pdf")
        with patch.object(batch, "_run_one") as run:
            results = batch.convert_batch([pdf], flow="docx", overrides={"docx_path": ""})
        run.assert_not_called()
        self.assertFalse(results[0]["success"])
        self.assertIn("docx_path", results[0]["error"])
        self.assertEqual(os.listdir(self.src), ["a.pdf"])

    def test_empty_or_garbage_png_is_unsupported_and_never_runs(self):
        """Review Focus 2: 0 bytes ou lixo com nome .png nao vira arquivo valido."""
        empty = self._file("vazio.png", b"")
        garbage = self._file("lixo.png", b"isto nao e uma imagem" * 3)
        with patch.object(batch, "_run_one") as run:
            results = batch.convert_batch([empty, garbage], md_dir=self.out, flow="docx")
        run.assert_not_called()
        for result in results:
            self.assertFalse(result["success"])
            self.assertIn("Formato nao suportado", result["error"])

    def test_broken_pdfs_fail_alone_and_the_queue_goes_on(self):
        """Review Focus 1, com subprocesso real: o lote segue apos PDF ruim."""
        results = batch.convert_batch(
            [self._encrypted("cifrado.pdf"),
             self._file("quebrado.pdf", b"%PDF-1.4\n" + b"lixo" * 50),
             self._sample("bom.pdf")],
            md_dir=self.out, flow="docx")
        self.assertEqual([r["success"] for r in results], [False, False, True])
        self.assertTrue(results[0]["error"])
        self.assertTrue(os.path.isfile(results[2]["output"]))

    def test_docx_output_name_collisions_get_suffixes(self):
        """Mesmo stem, origens diferentes: nenhuma sobrescreve a outra."""
        pdf = self._sample("a.pdf")
        os.makedirs(os.path.join(self.src, "outra"))
        other = os.path.join(self.src, "outra", "a.pdf")
        shutil.copy(SAMPLE_PDF, other)
        with patch.object(batch, "_run_one", side_effect=_run_inline):
            results = batch.convert_batch([pdf, other], md_dir=self.out, flow="docx")
        self.assertTrue(all(r["success"] for r in results), results)
        self.assertEqual(results[0]["output"], os.path.join(self.out, "a.docx"))
        self.assertEqual(results[1]["output"], os.path.join(self.out, "a-2.docx"))

    def test_resume_log_is_per_flow(self):
        pdf = self._sample("a.pdf")
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# a"}):
            batch.convert_batch([pdf], md_dir=self.out, resume=True)
        with patch.object(batch, "_run_one", side_effect=_run_inline) as run:
            first = batch.convert_batch([pdf], md_dir=self.out, resume=True, flow="docx")
            second = batch.convert_batch([pdf], md_dir=self.out, resume=True, flow="docx")
        # o md ja convertido nao conta para o docx...
        self.assertFalse(first[0].get("skipped"))
        self.assertTrue(first[0]["success"], first[0]["error"])
        # ...mas o proprio docx, sim
        self.assertTrue(second[0].get("skipped"))
        run.assert_called_once()

    def test_resume_record_without_flow_field_counts_as_md(self):
        pdf = self._sample("a.pdf")
        log = os.path.join(self.out, batch.RESUME_LOG_NAME)
        with io.open(log, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"input": os.path.abspath(pdf),
                                     "mtime": os.path.getmtime(pdf)}) + "\n")
        with patch.object(batch, "_run_one") as run:
            results = batch.convert_batch([pdf], md_dir=self.out, resume=True)
        run.assert_not_called()
        self.assertTrue(results[0].get("skipped"))

    def test_pool_worker_converts_a_docx_flow_task(self):
        import queue as queue_mod

        from config_schema import load_config

        pdf = self._sample("a.pdf")
        target = os.path.join(self.out, "a.docx")
        cfg = dict(load_config(), flow="docx", docx_target=target)
        tasks, results = queue_mod.Queue(), queue_mod.Queue()
        tasks.put((pdf, 1, self.out, cfg))
        tasks.put(None)
        # o converter Docling nao e exercitado aqui: o caminho layout nao usa
        # modelo. Docling inteiro falso dentro do teste: patch.dict restaura
        # sys.modules ao sair, entao rodar sozinho ou na suite nao muda
        # (test_parser.py tambem troca docling por mocks em sys.modules)
        fake_docling = {"docling.datamodel.base_models": MagicMock(),
                        "docling.document_converter": MagicMock(),
                        "docling.pipeline.vlm_pipeline": MagicMock()}
        with patch.dict(sys.modules, fake_docling), \
                patch("engines.parser.build_vlm_options", return_value=MagicMock()), \
                patch("engines.parser.get_hardware_status",
                      return_value={"cuda_available": False}):
            batch._pool_worker(tasks, results, 0)
        outcomes = []
        while not results.empty():
            event = results.get()
            if event["type"] == "file_result":
                outcomes.append(event["outcome"])
        self.assertEqual(len(outcomes), 1)
        self.assertTrue(outcomes[0]["success"], outcomes[0].get("error"))
        self.assertTrue(os.path.isfile(target))

    def test_pool_worker_resolves_device_per_file(self):
        """device por arquivo manda no pool: cpu nao pode herdar o converter
        CUDA (2B) de um vizinho, entao a chave do cache leva o device."""
        import queue as queue_mod

        built = []

        def fake_build(cfg, device):
            built.append(device)
            opts = MagicMock()
            opts.vlm_options.model_spec.default_repo_id = "repo-x"
            return opts

        tasks, results = queue_mod.Queue(), queue_mod.Queue()
        tasks.put(("a.pdf", 1, self.out, {"device": "cpu", "flow": "md"}))
        tasks.put(("b.pdf", 2, self.out, {"device": "auto", "flow": "md"}))
        tasks.put(None)
        fake_docling = {"docling.datamodel.base_models": MagicMock(),
                        "docling.document_converter": MagicMock(),
                        "docling.pipeline.vlm_pipeline": MagicMock()}
        with patch.dict(sys.modules, fake_docling), \
                patch("engines.parser.build_vlm_options", side_effect=fake_build), \
                patch("engines.parser.get_hardware_status",
                      return_value={"cuda_available": True}), \
                patch("engines.parser.parse_document",
                      return_value={"success": True, "text": "# t"}):
            batch._pool_worker(tasks, results, 0)
        self.assertEqual(built, ["cpu", "cuda"])


class TestDocxCli(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="de_docxcli_")
        self.src = tempfile.mkdtemp(prefix="de_docxclisrc_")
        self.addCleanup(shutil.rmtree, self.out, True)
        self.addCleanup(shutil.rmtree, self.src, True)

    def test_cli_to_docx_flag_writes_docx(self):
        pdf = os.path.join(self.src, "a.pdf")
        shutil.copy(SAMPLE_PDF, pdf)
        with patch.object(batch, "_run_one", side_effect=_run_inline):
            code = batch.main([pdf, "--to", "docx", "--out", self.out,
                               "--workers", "0", "--json"], stdout=io.StringIO())
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "a.docx")))

    def test_cli_default_flow_is_md(self):
        with patch.object(batch, "convert_batch", return_value=[]) as conv:
            batch.main(["a.pdf", "--out", self.out, "--json"], stdout=io.StringIO())
        self.assertEqual(conv.call_args.kwargs["flow"], "md")
