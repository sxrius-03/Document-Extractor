import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import audit_markdown


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="de_audit_")
        self.addCleanup(shutil.rmtree, self.root, True)

    def _write(self, name, text):
        path = os.path.join(self.root, name)
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_clean_tree_reports_nothing(self):
        self._write("ok.md", "# Função\n\nx > 0\n\n$$a = \\frac { 1 } { 2 }$$")
        counts, _examples, files = audit_markdown.audit(self.root)
        self.assertEqual(len(files), 1)
        self.assertEqual(sum(counts.values()), 0)

    def test_each_defect_class_is_caught(self):
        self._write("ruim.md",
                    "fun¸ c˜ ao\n\nx &gt; 0\n\n̸\n\n caso\n\n"
                    "$$\\frac { a } { b$$")
        counts, _examples, _files = audit_markdown.audit(self.root)
        for label in ("acento-solto", "entidade-html", "marca-combinante-orfa",
                      "glifo-de-montagem", "delimitador-sem-par"):
            self.assertTrue(counts[label], f"nao pegou {label}")

    def test_missing_figure_is_reported(self):
        self._write("fig.md", "![Figura pag.1](imagens/some/p1_fig1.png)")
        counts, _examples, _files = audit_markdown.audit(self.root)
        self.assertEqual(counts["imagem-inexistente"], 1)

    def test_existing_figure_is_not_reported(self):
        os.makedirs(os.path.join(self.root, "imagens"))
        open(os.path.join(self.root, "imagens", "p1_fig1.png"), "wb").close()
        self._write("fig.md", "![Figura pag.1](imagens/p1_fig1.png)")
        counts, _examples, _files = audit_markdown.audit(self.root)
        self.assertEqual(counts["imagem-inexistente"], 0)

    def test_exit_code_signals_findings(self):
        """Serve de portao em script: 0 limpo, 1 tem defeito."""
        self._write("ok.md", "tudo certo")
        self.assertEqual(audit_markdown.main([self.root], stdout=io.StringIO()), 0)
        self._write("ruim.md", "x &gt; 0")
        self.assertEqual(audit_markdown.main([self.root], stdout=io.StringIO()), 1)

    def test_repaired_text_passes_its_own_audit(self):
        """O reparo e a auditoria tem de concordar: o que sai limpo do
        primeiro nao pode ser acusado pelo segundo."""
        from engines.markdown_repairs import repair_markdown

        raw = ("## Fun¸ c˜ ao\n\na &gt; 0\n\n̸\n\n"
               "g ( x ) =    0\n\n$$x = 1" + " \\\\" * 40 + "$$")
        self._write("reparado.md", repair_markdown(raw))
        counts, examples, _files = audit_markdown.audit(self.root)
        self.assertEqual(sum(counts.values()), 0, dict(examples))


if __name__ == "__main__":
    unittest.main()
