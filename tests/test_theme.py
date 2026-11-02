import re
import unittest

from theme import TOKENS, build_stylesheet


def _relative_luminance(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(fg, bg):
    a, b = _relative_luminance(fg), _relative_luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


class TestTokens(unittest.TestCase):
    def test_every_color_token_is_hex(self):
        for name, value in TOKENS.items():
            if name.startswith("color_"):
                self.assertRegex(value, r"^#[0-9a-fA-F]{6}$",
                                 f"{name} nao e hex: o parser de QSS do Qt "
                                 f"nao entende oklch()")

    def test_font_stacks_declare_a_fallback(self):
        self.assertIn(",", TOKENS["font_family"])
        self.assertIn(",", TOKENS["font_mono"])


class TestContrast(unittest.TestCase):
    """Contraste medido, nao estimado. Densidade nunca e paga com cinza claro."""

    def _check(self, fg, bg, minimum):
        ratio = contrast_ratio(TOKENS[fg], TOKENS[bg])
        self.assertGreaterEqual(
            ratio, minimum,
            f"{fg} sobre {bg} = {ratio:.2f}:1, abaixo do minimo {minimum}")

    def test_body_text_on_every_surface(self):
        for surface in ("color_bg", "color_panel", "color_surface"):
            self._check("color_ink", surface, 4.5)

    def test_muted_text_on_every_surface(self):
        # rotulos e cabecalho de tabela sao texto de corpo, nao decoracao
        for surface in ("color_bg", "color_panel", "color_surface"):
            self._check("color_ink_muted", surface, 4.5)

    def test_accent_is_visible_against_the_background(self):
        self._check("color_accent", "color_bg", 3.0)

    def test_text_on_the_accent_fill_is_readable(self):
        self._check("color_accent_ink", "color_accent", 4.5)

    def test_log_levels_are_readable(self):
        self._check("color_log_warn", "color_surface", 4.5)
        self._check("color_log_error", "color_surface", 4.5)


class TestStylesheet(unittest.TestCase):
    def test_no_unresolved_placeholder(self):
        # QSS e cheia de chaves por ser sintaxe CSS; o que nao pode sobrar e
        # placeholder de f-string, do formato {nome_do_token}
        leftovers = re.findall(r"\{[a-z_]+\}", build_stylesheet())
        self.assertEqual(leftovers, [])

    def test_styles_the_core_widgets(self):
        qss = build_stylesheet()
        for widget in ["QGroupBox", "QPushButton", "QLineEdit", "QSpinBox",
                       "QTableWidget", "QHeaderView", "QPlainTextEdit",
                       "QProgressBar", "QScrollBar", "QRadioButton",
                       "QCheckBox", "QSplitter"]:
            self.assertIn(widget, qss, f"{widget} sem estilo: voltaria ao "
                                       f"cinza do Fusion no meio do tema")

    def test_interactive_states_are_all_declared(self):
        qss = build_stylesheet()
        for state in ["QPushButton:hover", "QPushButton:pressed",
                      "QPushButton:focus", "QPushButton:disabled"]:
            self.assertIn(state, qss)

    def test_primary_button_is_targeted_by_object_name(self):
        # so o botao de processar leva a cor de acao; Browse fica secundario
        self.assertIn("QPushButton#btn_process", build_stylesheet())

    def test_segmented_control_has_every_state(self):
        qss = build_stylesheet()
        for selector in ["QPushButton#flow_segment",
                         "QPushButton#flow_segment:hover",
                         "QPushButton#flow_segment:focus",
                         "QPushButton#flow_segment:checked",
                         "QPushButton#flow_segment:disabled"]:
            self.assertIn(f"{selector} {{", qss)

    def test_no_raw_color_literal_outside_the_tokens(self):
        qss = build_stylesheet()
        used = set(re.findall(r"#[0-9a-fA-F]{6}", qss))
        known = {v for k, v in TOKENS.items() if k.startswith("color_")}
        self.assertEqual(used - known, set(),
                         "cor escrita solta na folha em vez de vir de TOKENS")


if __name__ == "__main__":
    unittest.main()
