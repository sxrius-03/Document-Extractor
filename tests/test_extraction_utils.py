import unittest
from unittest.mock import patch, MagicMock
import os
import sys
import tempfile
from PIL import Image as PILImage

# Add parent path to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engines.utils import (
    sanitize_filename,
    clean_markdown,
    extract_figures,
    inject_figures,
)

# ──────────────────────────────────────────────
# MOCK STRUCTS FOR LAYOUT PICTURES
# ──────────────────────────────────────────────
class MockProv:
    def __init__(self, page_no):
        self.page_no = page_no


class MockImage:
    def __init__(self, size=(100, 100), mimetype="image/png"):
        self.pil_image = PILImage.new("RGB", size, color="blue")
        self.mimetype = mimetype


class MockPicture:
    def __init__(self, size, page_no):
        self.image = MockImage(size)
        self.prov = [MockProv(page_no)]


class TestFigureExtraction(unittest.TestCase):
    """Corte e gravacao das figuras. Sem OCR: o texto lido dos recortes era
    ruido ("Jy", "fOr TG, 6)") e sujava todo Markdown de material tecnico."""

    def test_only_big_pictures_become_files(self):
        mock_doc = MagicMock()
        mock_doc.pictures = [MockPicture((100, 100), 1),
                             MockPicture((50, 50), 2),
                             MockPicture((5, 5), 3)]

        with tempfile.TemporaryDirectory() as temp_dir:
            fig_count, results = extract_figures(
                mock_doc, temp_dir, "test_doc", start_index=1)

        self.assertEqual(fig_count, 1)
        self.assertEqual(len(results), 3)
        self.assertEqual([is_fig for _rel, _page, is_fig in results],
                         [True, False, False])

    def test_saved_figure_lands_on_disk_with_its_page(self):
        mock_doc = MagicMock()
        mock_doc.pictures = [MockPicture((100, 100), 7)]

        with tempfile.TemporaryDirectory() as temp_dir:
            _count, results = extract_figures(mock_doc, temp_dir, "doc")
            img_rel, page, is_fig = results[0]
            self.assertTrue(is_fig)
            self.assertEqual(page, 7)
            self.assertTrue(os.path.exists(
                os.path.join(temp_dir, os.path.basename(img_rel))))

    def test_picture_without_image_keeps_its_place(self):
        """O placeholder tem de continuar alinhado com os <!-- image --> do
        Markdown: perder um desalinha todos os seguintes."""
        empty = MockPicture((100, 100), 1)
        empty.image = None
        mock_doc = MagicMock()
        mock_doc.pictures = [empty, MockPicture((100, 100), 2)]

        with tempfile.TemporaryDirectory() as temp_dir:
            _count, results = extract_figures(mock_doc, temp_dir, "doc")
        self.assertEqual(len(results), 2)
        self.assertIsNone(results[0][0])


class TestFigureInjection(unittest.TestCase):
    def test_figure_becomes_an_image_link(self):
        md = "Paragrafo." + chr(10) + "<!-- image -->"
        out = inject_figures(md, [("imagens/doc/p1_fig1.png", 1, True)])
        self.assertIn("![Figura pag.1](imagens/doc/p1_fig1.png)", out)

    def test_no_ocr_blockquote_is_ever_written(self):
        md = "<!-- image -->"
        out = inject_figures(md, [("imagens/doc/p1_fig1.png", 1, True)])
        self.assertNotIn("Texto na imagem", out)

    def test_inline_picture_leaves_nothing_behind(self):
        """Formula inline virava OCR entre crases; agora o Docling decodifica
        formula de verdade e o recorte minusculo so estorvava."""
        md = "antes <!-- image --> depois"
        out = inject_figures(md, [(None, 1, False)])
        self.assertNotIn("<!-- image -->", out)
        self.assertNotIn("`", out)

    def test_extra_placeholders_survive_a_short_result_list(self):
        md = "<!-- image --><!-- image -->"
        out = inject_figures(md, [("a.png", 1, True)])
        self.assertIn("<!-- image -->", out)


    def test_clean_markdown(self):
        """Verify clean_markdown strips out floating page numbers and too many blank lines."""
        bad_md = "Heading 1\n\n\n\n\nSome text here.\n   42   \nMore text."
        cleaned = clean_markdown(bad_md)
        self.assertIn("Heading 1\n\n\nSome text here.", cleaned)
        self.assertNotIn("42", cleaned)


if __name__ == "__main__":
    unittest.main()


class TestDiacriticRepair(unittest.TestCase):
    """PDFs gerados por LaTeX escrevem o acento como GLIFO SEPARADO.

    "funcao" sai do Docling como "fun" + U+00B8 + espaco + "c" + U+02DC +
    espaco + "ao". Nao e bug do Docling nem de encoding de leitura: o PDF nao
    tem a letra composta em lugar nenhum. Recompor e trabalho de pos-processo.
    """

    def test_cedilla_and_tilde_compose_into_the_word(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("fun\u00b8 c\u02dc ao"), "fun\u00e7\u00e3o")

    def test_acute_over_dotless_i(self):
        """LaTeX usa i sem pingo debaixo do acento; NFC nao compoe U+0131."""
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("dom\u00b4 \u0131nio"), "dom\u00ednio")

    def test_standalone_accent_keeps_the_word_break(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("A \u00b4 e o dom\u00ednio"),
                         "A \u00e9 o dom\u00ednio")

    def test_circumflex_composes(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("ex\u02c6 encia"), "ex\u00eancia")

    def test_lone_uppercase_consonant_rejoins_its_word(self):
        """No PDF o acento de CALCULO fica solto no fim da linha; o Docling o
        reordena por posicao e produz "C ´ ALCULO". Consoante maiuscula
        sozinha nao e palavra em portugues, entao ali o acento junta os dois.
        """
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("GROSSO C ´ ALCULO I"),
                         "GROSSO CÁLCULO I")

    def test_lone_uppercase_vowel_stays_a_word(self):
        """"A", "E" e "O" sao palavras: juntar produziria "AÁRVORE"."""
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("A ´ ARVORE SECA"),
                         "A ÁRVORE SECA")

    def test_lowercase_word_before_the_accent_is_never_joined(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("um ´ unico caso"),
                         "um único caso")

    def test_untouched_when_there_is_nothing_to_repair(self):
        from engines.utils import repair_diacritics
        self.assertEqual(repair_diacritics("funcao ja correta"), "funcao ja correta")

    def test_clean_markdown_repairs_diacritics(self):
        self.assertIn("Fun\u00e7\u00e3o", clean_markdown("## Fun\u00b8 c\u02dc ao"))


class TestSanitizeKeepsTheOriginalName(unittest.TestCase):
    """A pasta de imagens leva o nome do documento. Ela tinha de ser copia
    exata do original: "Handout___002...pdf" virava
    "Handout_002_C_lculo_I_Fun_es", e o nome deixava de casar com o arquivo."""

    def test_repeated_underscores_survive(self):
        self.assertEqual(sanitize_filename("Handout___002_C_lculo_I___Fun__es"),
                         "Handout___002_C_lculo_I___Fun__es")

    def test_illegal_characters_still_become_underscore(self):
        self.assertEqual(sanitize_filename('rel:ato/rio*final'),
                         "rel_ato_rio_final")

    def test_accents_and_spaces_are_kept(self):
        self.assertEqual(sanitize_filename("Aula 3 - Funções"),
                         "Aula 3 - Funções")

    def test_trailing_dot_and_space_are_dropped(self):
        """Windows recusa nome terminado em ponto ou espaco."""
        self.assertEqual(sanitize_filename("relatorio. "), "relatorio")

    def test_长_names_are_capped(self):
        self.assertLessEqual(len(sanitize_filename("a" * 200)), 120)


class TestRunawayLatex(unittest.TestCase):
    """O modelo de formula decodifica em modo guloso e as vezes entra em
    repeticao: uma formula real de Baskara terminou com 3585 caracteres de
    barra invertida. O prefixo valido se aproveita; o resto e lixo."""

    def test_runaway_tail_is_cut_and_the_math_kept(self):
        from engines.utils import trim_runaway_latex
        md = "$$a x ^ { 2 } + b x + c = 0" + " \\\\" * 40 + "$$"
        out = trim_runaway_latex(md)
        self.assertIn("a x ^ { 2 } + b x + c = 0", out)
        self.assertNotIn("\\ \\ \\ \\\\", out)

    def test_the_cut_is_announced(self):
        from engines.utils import trim_runaway_latex
        md = "$$x = 1" + " \\\\" * 40 + "$$"
        self.assertIn("<!-- formula truncada", trim_runaway_latex(md))

    def test_legitimate_double_backslashes_are_untouched(self):
        """`\\` e quebra de linha em LaTeX: matriz e sistema usam varias."""
        from engines.utils import trim_runaway_latex
        md = "$$a = 1 \\ \\ b = 2 \\ c = 3$$"
        self.assertEqual(trim_runaway_latex(md), md)

    def test_block_that_is_only_garbage_becomes_a_marker(self):
        from engines.utils import trim_runaway_latex
        out = trim_runaway_latex("$$" + " \\\\" * 40 + "$$")
        self.assertNotIn("$$", out)
        self.assertIn("<!-- formula", out)

    def test_hallucinated_trailing_intertext_goes_with_the_tail(self):
        from engines.utils import trim_runaway_latex
        md = ("$$x = 0 \\ \intertext { f o r d i d o d o w } \quad"
              + " \\\\" * 40 + "$$")
        out = trim_runaway_latex(md)
        self.assertIn("x = 0", out)
        self.assertNotIn("intertext", out)

    def test_clean_markdown_trims_runaway_formulas(self):
        md = "$$x = 1" + " \\\\" * 40 + "$$"
        self.assertNotIn("\\ \\ \\ \\\\", clean_markdown(md))
