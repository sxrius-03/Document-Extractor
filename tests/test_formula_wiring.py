"""Formulas saiam do Docling como `<!-- formula-not-decoded -->`.

Sem o enriquecimento de formula ligado, todo material de matematica perde
exatamente a parte que importa. A opcao existe no Docling; faltava chegar
nela a partir do config.
"""

import unittest

import config_schema
from engines.parser import build_pipeline_options


class TestFormulaEnrichment(unittest.TestCase):
    def test_enabled_by_default_in_the_schema(self):
        self.assertTrue(config_schema.DEFAULT_CONFIG["formula_enrichment"])

    def test_config_turns_the_docling_option_on(self):
        opts = build_pipeline_options({"formula_enrichment": True,
                                       "num_threads": 1}, "cpu")
        self.assertTrue(opts.do_formula_enrichment)

    def test_config_turns_the_docling_option_off(self):
        opts = build_pipeline_options({"formula_enrichment": False,
                                       "num_threads": 1}, "cpu")
        self.assertFalse(opts.do_formula_enrichment)

    def test_threads_and_device_still_reach_the_accelerator(self):
        opts = build_pipeline_options({"num_threads": 3}, "cpu")
        self.assertEqual(opts.accelerator_options.num_threads, 3)


class TestFormulaCheckboxInThePanel(unittest.TestCase):
    """Enriquecimento pesa na conversao; quem esta com pressa precisa poder
    desligar sem editar JSON."""

    def setUp(self):
        import os, shutil, tempfile
        from unittest.mock import patch
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])

        # o painel salva sozinho a cada toggle: sem redirecionar o CONFIG_PATH
        # o teste reescreve o config.json de verdade do usuario
        tmp = tempfile.mkdtemp(prefix="de_panel_")
        self.addCleanup(shutil.rmtree, tmp, True)
        import config_schema, engines.parser as parser
        for target in (patch.object(config_schema, "CONFIG_PATH",
                                    os.path.join(tmp, "config.json")),
                       patch.object(parser, "CONFIG_PATH",
                                    os.path.join(tmp, "config.json"))):
            target.start()
            self.addCleanup(target.stop)

        from settings_panel import SettingsPanel
        self.panel = SettingsPanel()

    def test_panel_exposes_the_toggle(self):
        self.assertIsNotNone(self.panel.chk_formula)

    def test_collected_config_carries_the_toggle(self):
        self.panel.chk_formula.setChecked(False)
        self.assertFalse(self.panel._collect_config()["formula_enrichment"])


if __name__ == "__main__":
    unittest.main()
