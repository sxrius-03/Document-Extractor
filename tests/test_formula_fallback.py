"""Formula que nao renderiza vira imagem recortada do PDF.

O leitor prefere ver a equacao como ela foi impressa a ver um erro do KaTeX
ou o codigo cru. O corte so acontece quando o LaTeX REPROVA na validacao:
formula boa continua sendo texto, que e pesquisavel e copiavel.
"""

import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engines.formula_fallback import (
    FALLBACK_NOTE,
    is_renderable,
    replace_unrenderable_formulas,
)


class TestIsRenderable(unittest.TestCase):
    def test_ordinary_formula_passes(self):
        self.assertTrue(is_renderable(r"a x ^ { 2 } + b x + c = 0"))

    def test_fraction_and_environment_pass(self):
        self.assertTrue(is_renderable(
            r"\begin{cases} x + 1 & x \geq 0 \\ - x & x < 0 \end{cases}"))

    def test_corrupted_environment_fails(self):
        """Sobra real do corpus: o \\begin{array} truncado no meio."""
        self.assertFalse(is_renderable(r"\begin{array} { \end{array}}"))

    def test_left_without_right_fails(self):
        self.assertFalse(is_renderable(r"\cos \left ( \frac { \pi } { 2 }"))

    def test_empty_is_not_renderable(self):
        self.assertFalse(is_renderable("   "))

    def test_validator_blowing_up_means_not_renderable(self):
        """Falha fechada: erro inesperado do validador nao pode virar
        aprovacao silenciosa."""
        with patch("engines.formula_fallback._convert",
                   side_effect=RuntimeError("boom")):
            self.assertFalse(is_renderable("qualquer coisa"))


class TestReplaceUnrenderableFormulas(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="de_formula_")
        self.addCleanup(shutil.rmtree, self.out, True)
        self.cropped = []

        def fake_crop(pdf_path, page_no, bbox, target_path, scale=3.0):
            self.cropped.append((page_no, bbox, target_path))
            open(target_path, "wb").close()
            return True

        self.crop = fake_crop

    def _run(self, md, formulas):
        return replace_unrenderable_formulas(
            md, formulas, pdf_path="doc.pdf", img_subdir=self.out,
            rel_img_dir="imagens/doc_extracted", crop=self.crop)

    def test_valid_formula_stays_as_text(self):
        md = "$$a + b = c$$"
        formulas = [{"text": "a + b = c", "page": 1, "bbox": (0, 0, 10, 10)}]
        self.assertEqual(self._run(md, formulas), md)
        self.assertEqual(self.cropped, [])

    def test_broken_formula_becomes_an_image_link(self):
        md = r"$$\begin{array} { \end{array}}$$"
        formulas = [{"text": r"\begin{array} { \end{array}}", "page": 4,
                     "bbox": (1, 2, 3, 4)}]
        out = self._run(md, formulas)
        self.assertNotIn("$$", out)
        self.assertIn("![Fórmula pag.4](imagens/doc_extracted/p4_formula1.png)", out)
        self.assertIn(FALLBACK_NOTE, out)
        self.assertEqual(self.cropped[0][0], 4)

    def test_the_right_formula_is_cropped_when_several_exist(self):
        """O bloco casa com o item do documento pelo inicio do LaTeX: os
        reparos mexem no fim (truncam, fecham), nunca no comeco."""
        md = "$$a = 1$$\n\ntexto\n\n" + r"$$\cos \left ( \frac { \pi } { 2 }$$"
        formulas = [{"text": "a = 1", "page": 1, "bbox": (0, 0, 1, 1)},
                    {"text": r"\cos \left ( \frac { \pi } { 2 } \right )",
                     "page": 7, "bbox": (5, 6, 7, 8)}]
        out = self._run(md, formulas)
        self.assertIn("$$a = 1$$", out)
        self.assertEqual(len(self.cropped), 1)
        self.assertEqual(self.cropped[0][0], 7)

    def test_block_truncated_inside_the_match_window_still_matches(self):
        r"""Caso real do corpus: o reparo cortou "\begin{array} { c c c ... }"
        no meio da especificacao de colunas. Sobraram 14 caracteres iguais e
        nenhuma das duas cadeias era prefixo da outra, entao casar por
        igualdade de prefixo deixava a formula passar sem virar imagem."""
        md = r"$$\begin{array} { \end{array}}$$"
        formulas = [{"text": r"\begin{array} { c c c c c c c c c c c c }",
                     "page": 3, "bbox": (1, 2, 3, 4)}]
        out = self._run(md, formulas)
        self.assertIn("p3_formula1.png", out)

    def test_a_different_formula_is_not_matched_by_coincidence(self):
        """Prefixo curto em comum nao basta: senao qualquer bloco quebrado
        recortaria a primeira formula parecida da pagina."""
        md = r"$$\begin{array} { \end{array}}$$"
        formulas = [{"text": r"\frac { a } { b } = c", "page": 2,
                     "bbox": (1, 2, 3, 4)}]
        self.assertEqual(self._run(md, formulas), md)
        self.assertEqual(self.cropped, [])

    def test_block_without_a_matching_item_is_left_alone(self):
        """Sem bbox nao ha o que recortar; melhor LaTeX quebrado do que link
        para imagem que nao existe."""
        md = r"$$\begin{array} { \end{array}}$$"
        out = self._run(md, [])
        self.assertEqual(out, md)

    def test_failed_crop_leaves_the_formula_untouched(self):
        def failing_crop(*args, **kwargs):
            return False

        md = r"$$\begin{array} { \end{array}}$$"
        formulas = [{"text": r"\begin{array} { \end{array}}", "page": 1,
                     "bbox": (0, 0, 1, 1)}]
        out = replace_unrenderable_formulas(
            md, formulas, pdf_path="doc.pdf", img_subdir=self.out,
            rel_img_dir="imagens/doc_extracted", crop=failing_crop)
        self.assertEqual(out, md)

    def test_images_are_numbered_per_document(self):
        md = (r"$$\begin{array} { \end{array}}$$" + "\n\n"
              + r"$$\cos \left ( \frac { \pi } { 2 }$$")
        formulas = [{"text": r"\begin{array} { \end{array}}", "page": 1,
                     "bbox": (0, 0, 1, 1)},
                    {"text": r"\cos \left ( \frac { \pi } { 2 }", "page": 2,
                     "bbox": (0, 0, 1, 1)}]
        out = self._run(md, formulas)
        self.assertIn("p1_formula1.png", out)
        self.assertIn("p2_formula2.png", out)


class TestCropAgainstARealPdf(unittest.TestCase):
    """O recorte de verdade, contra um PDF do corpus, quando ele existir."""

    PDF = ("C:/Eduardo/UFMT/materiais/20222 - AG - Cálculo I/"
           "01 - Unidade I - Funções (Pré- Cálculo)/"
           "Handout___002_C_lculo_I___Fun__es.pdf")

    def setUp(self):
        if not os.path.exists(self.PDF):
            self.skipTest("PDF do corpus nao esta nesta maquina")
        self.out = tempfile.mkdtemp(prefix="de_crop_")
        self.addCleanup(shutil.rmtree, self.out, True)

    def test_crop_writes_a_real_image_of_the_region(self):
        from PIL import Image

        from engines.formula_fallback import crop_formula

        target = os.path.join(self.out, "recorte.png")
        ok = crop_formula(self.PDF, 1, (100.0, 300.0, 400.0, 340.0), target)
        self.assertTrue(ok)
        with Image.open(target) as image:
            self.assertGreater(image.width, 100)
            self.assertGreater(image.height, 10)

    def test_bbox_outside_the_page_fails_closed(self):
        from engines.formula_fallback import crop_formula

        target = os.path.join(self.out, "fora.png")
        self.assertFalse(
            crop_formula(self.PDF, 99, (0.0, 0.0, 10.0, 10.0), target))
        self.assertFalse(os.path.exists(target))

    def test_end_to_end_with_the_real_crop(self):
        """Caminho inteiro sem dublê: bloco reprovado -> PNG em disco -> link.

        O bbox e o da formula "G_f = {(x, f(x)|x in A}" da pagina 1, conferido
        olhando o recorte.
        """
        from PIL import Image

        md = r"$$\begin{array} { \end{array}}$$"
        formulas = [{"text": r"\begin{array} { \end{array}}", "page": 1,
                     "bbox": (125.3, 484.7, 240.3, 496.1)}]
        out = replace_unrenderable_formulas(
            md, formulas, pdf_path=self.PDF, img_subdir=self.out,
            rel_img_dir="imagens/doc_extracted")

        self.assertIn("![Fórmula pag.1](imagens/doc_extracted/p1_formula1.png)", out)
        written = os.path.join(self.out, "p1_formula1.png")
        self.assertTrue(os.path.exists(written))
        with Image.open(written) as image:
            self.assertGreater(image.width, 200)


if __name__ == "__main__":
    unittest.main()
