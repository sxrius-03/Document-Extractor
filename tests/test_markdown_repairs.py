"""Um caso de teste por classe de defeito, com o defeito real que o originou."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engines.markdown_repairs import (
    NEGATION_LOST_NOTE,
    TRUNCATED_NOTE,
    UNBALANCED_NOTE,
    close_latex_delimiters,
    drop_orphan_marks,
    join_spelled_out_words,
    normalize_math_glyphs,
    repair_diacritics,
    repair_markdown,
    restore_negations,
    trim_runaway_latex,
    unescape_html_entities,
)


class TestDiacritics(unittest.TestCase):
    def test_cedilla_and_tilde_compose(self):
        self.assertEqual(repair_diacritics("fun\u00b8 c\u02dc ao"), "fun\u00e7\u00e3o")

    def test_acute_over_dotless_i(self):
        self.assertEqual(repair_diacritics("dom\u00b4 \u0131nio"), "dom\u00ednio")

    def test_standalone_accent_keeps_the_word_break(self):
        self.assertEqual(repair_diacritics("A \u00b4 e o fim"), "A \u00e9 o fim")

    def test_lone_consonant_rejoins_its_word(self):
        self.assertEqual(repair_diacritics("GROSSO C \u00b4 ALCULO"),
                         "GROSSO C\u00c1LCULO")

    def test_lone_vowel_stays_a_word(self):
        self.assertEqual(repair_diacritics("A \u00b4 ARVORE"), "A \u00c1RVORE")


class TestHtmlEntities(unittest.TestCase):
    """106 ocorrencias num semestre: o Docling escapa < e > ao montar o md."""

    def test_inline_comparison_is_unescaped(self):
        self.assertEqual(unescape_html_entities("- f(x) = ax, a &gt; 0"),
                         "- f(x) = ax, a > 0")

    def test_ampersand_and_less_than(self):
        self.assertEqual(unescape_html_entities("0 &lt; x &amp; y"), "0 < x & y")

    def test_line_initial_gt_stays_escaped(self):
        """Desescapar ali transformaria a linha em citacao Markdown."""
        self.assertEqual(unescape_html_entities("&gt; nao vira citacao"),
                         "&gt; nao vira citacao")

    def test_code_fences_are_left_alone(self):
        fenced = "```\nif a &gt; b:\n```"
        self.assertEqual(unescape_html_entities(fenced), fenced)


class TestMathGlyphs(unittest.TestCase):
    """Delimitador grande do LaTeX vem em pedacos, um glifo por pedaco."""

    def test_piecewise_brace_pieces_become_one_brace(self):
        self.assertEqual(normalize_math_glyphs("g ( x ) = \uf8f1 \uf8f2 \uf8f3 0 se"),
                         "g ( x ) = { 0 se")

    def test_underbrace_pieces_become_one_character(self):
        out = normalize_math_glyphs("sen( \u03c0 + x \ufe38\ufe37\ufe37\ufe38 \u03b1 )")
        self.assertEqual(out, "sen( \u03c0 + x \u23df \u03b1 )")

    def test_underbrace_pieces_split_across_lines_still_collapse(self):
        self.assertEqual(normalize_math_glyphs("x \ufe38 \ufe37\ufe37 \ufe38\n\n\u03b1"),
                         "x \u23df\n\n\u03b1")

    def test_mapsto_pair_becomes_one_arrow(self):
        self.assertEqual(normalize_math_glyphs("a \u21a6\u2192 b"), "a \u21a6 b")

    def test_other_private_use_glyphs_are_dropped(self):
        self.assertEqual(normalize_math_glyphs("x\ue123y"), "xy")


class TestRunawayLatex(unittest.TestCase):
    def test_backslash_run_is_cut_and_math_kept(self):
        out = trim_runaway_latex("$$a x + b = 0" + " \\\\" * 40 + "$$")
        self.assertIn("a x + b = 0", out)
        self.assertIn(TRUNCATED_NOTE, out)

    def test_repeated_column_spec_is_cut(self):
        """\\begin{array} saiu com 60 colunas "c" numa tabela de 4."""
        out = trim_runaway_latex("$$\\begin{array} { " + "c " * 40 + "}$$")
        self.assertNotIn("c c c c c c c c c c", out)

    def test_legitimate_double_backslashes_survive(self):
        md = "$$a = 1 \\\\ \\\\ b = 2$$"
        self.assertEqual(trim_runaway_latex(md), md)

    def test_hallucinated_intertext_goes_with_the_tail(self):
        out = trim_runaway_latex(
            "$$x = 0 \\\\ \\intertext { f o r d i d o } \\quad" + " \\\\" * 40 + "$$")
        self.assertIn("x = 0", out)
        self.assertNotIn("intertext", out)


class TestSpelledOutWords(unittest.TestCase):
    def test_text_letters_are_joined(self):
        self.assertEqual(join_spelled_out_words("\\text { a n e l }"),
                         "\\text {anel}")

    def test_array_column_spec_is_not_a_word(self):
        """{ c c c } e especificacao de colunas, nao palavra soletrada."""
        spec = "\\begin{array} { c c c }"
        self.assertEqual(join_spelled_out_words(spec), spec)

    def test_normal_text_is_untouched(self):
        self.assertEqual(join_spelled_out_words("\\text {se } x"), "\\text {se } x")


class TestLatexDelimiters(unittest.TestCase):
    """Bloco que nao fecha nao renderiza: o KaTeX aborta e mostra codigo cru."""

    def test_missing_closing_brace_is_added(self):
        out = close_latex_delimiters("$$\\frac { a } { b$$")
        self.assertIn("{ b}", out)

    def test_missing_right_is_added(self):
        out = close_latex_delimiters("$$f ( x ) = \\left \\{ \\begin{array} { c } 1 \\end{array}$$")
        self.assertIn("\\right.", out)

    def test_missing_end_is_added(self):
        out = close_latex_delimiters("$$\\begin{cases} a & b$$")
        self.assertIn("\\end{cases}", out)

    def test_balanced_block_is_untouched(self):
        md = "$$\\frac { a } { b }$$"
        self.assertEqual(close_latex_delimiters(md), md)

    def test_hopeless_block_is_flagged_instead_of_invented(self):
        """Fechar 9 chaves no chute produz formula errada com cara de certa."""
        out = close_latex_delimiters("$$" + "\\frac { a { b { c { d { e { f { g { h { i " + "$$")
        self.assertIn(UNBALANCED_NOTE, out)

    def test_duplicate_environment_gets_its_own_end(self):
        r"""Dois \begin{cases} com um \end so ainda deixam um aberto."""
        out = close_latex_delimiters(
            r"$$\begin{cases} a \begin{cases} b \end{cases}$$")
        self.assertEqual(out.count(r"\end{cases}"), 2)

    def test_stray_closing_brace_is_removed(self):
        """Chave sobrando encerra a formula cedo e o KaTeX aborta o bloco."""
        out = close_latex_delimiters(r"$$a } + \frac { b } { c }$$")
        self.assertNotIn("a } +", out)
        self.assertIn(r"\frac { b } { c }", out)

    def test_escaped_braces_do_not_count(self):
        md = "$$\\{ x \\}$$"
        self.assertEqual(close_latex_delimiters(md), md)


class TestOrphanMarks(unittest.TestCase):
    def test_line_with_only_a_combining_mark_goes(self):
        self.assertNotIn("\u0338", drop_orphan_marks("texto\n\n\u0338\n\nmais"))

    def test_mark_after_a_space_goes(self):
        self.assertEqual(drop_orphan_marks("x \u0338y"), "x y")

    def test_accented_letters_are_not_touched(self):
        self.assertEqual(drop_orphan_marks("fun\u00e7\u00e3o"), "fun\u00e7\u00e3o")


class TestRestoreNegations(unittest.TestCase):
    """O "≠" e "=" com barra por cima; separados, o texto passa a afirmar o
    contrario do documento. A posicao vem do PDF, nao de chute."""

    def test_equals_becomes_not_equals_at_the_right_place(self):
        pdf = "Seja a \u2208 R, com a > 0 e a \u0338= 1.\nf : R \u2192 R"
        md = "Seja a \u2208 R , com a > 0 e a = 1."
        self.assertIn("a \u2260 1", restore_negations(md, pdf))

    def test_only_the_negated_equals_changes(self):
        pdf = "( f/g )( x ) = f ( x ) g ( x ) para g ( x ) \u0338= 0"
        md = "- ( f/g )( x ) = f ( x ) g ( x ) para g ( x ) = 0"
        out = restore_negations(md, pdf)
        self.assertIn("g ( x ) \u2260 0", out)
        self.assertIn("( f/g )( x ) = f", out)

    def test_pdf_without_negation_changes_nothing(self):
        md = "a = 1"
        self.assertEqual(restore_negations(md, "a = 1"), md)

    def test_unplaceable_negation_is_announced(self):
        pdf = "algo bem diferente \u0338= 5"
        md = "o markdown nao tem essa frase"
        self.assertIn(NEGATION_LOST_NOTE, restore_negations(md, pdf))


class TestPipeline(unittest.TestCase):
    def test_repairs_compose_over_one_document(self):
        md = ("## Fun\u00b8 c\u02dc ao\n\n- a &gt; 0\n\n\u0338\n\n"
              "$$x = 1" + " \\\\" * 40 + "$$")
        out = repair_markdown(md)
        self.assertIn("Fun\u00e7\u00e3o", out)
        self.assertIn("a > 0", out)
        self.assertNotIn("\u0338", out)
        self.assertIn(TRUNCATED_NOTE, out)


if __name__ == "__main__":
    unittest.main()
