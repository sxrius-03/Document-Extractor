import io
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

import engines.parser as parser
import config_schema
from settings_panel import (
    DEFAULT_CONFIG, SettingsPanel, _is_writable_dir, load_merged_config,
)

_app = QApplication.instance() or QApplication([])

# Caminhos ficticios: os testes so verificam o transporte do valor, nunca
# executam o binario.
DETECTED_TESSERACT = "C:/detectado/tesseract.exe"
CONFIGURED_TESSERACT = "D:/escolhido/tesseract.exe"


class TestWritableDir(unittest.TestCase):
    def test_existing_dir_is_writable(self):
        self.assertTrue(_is_writable_dir("."))

    def test_missing_dir_is_not_writable(self):
        self.assertFalse(_is_writable_dir("./nao_existe_mesmo"))

    def test_a_file_is_not_a_writable_dir(self):
        self.assertFalse(_is_writable_dir(__file__))

    def test_protected_dir_is_rejected_fast(self):
        """os.access mente no Windows e tempfile trava: a sonda e uma
        tentativa unica de os.open, que responde instantaneamente."""
        start = time.time()
        result = _is_writable_dir(r"C:\Windows\System32\config")
        elapsed = time.time() - start
        self.assertFalse(result)
        self.assertLess(elapsed, 1.0,
                        "a sonda demorou: voltou a fazer retry como o tempfile")

    def test_probe_file_is_cleaned_up(self):
        target = tempfile.mkdtemp(prefix="de_probe_")
        try:
            self.assertTrue(_is_writable_dir(target))
            self.assertEqual(os.listdir(target), [])
        finally:
            shutil.rmtree(target, ignore_errors=True)


class TestSettingsPanelConfig(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_cfg_")
        self.cfg = os.path.join(self.dir, "config.json")
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"device": "gpu", "md_path": "C:/x"}, f)
        self.patcher = patch.object(parser, "CONFIG_PATH", self.cfg)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def _saved(self):
        with io.open(self.cfg, encoding="utf-8") as f:
            return json.load(f)

    def test_merge_fills_missing_keys_without_overwriting(self):
        cfg = load_merged_config()
        self.assertEqual(cfg["device"], "gpu")
        self.assertEqual(cfg["md_path"], "C:/x")
        self.assertEqual(set(cfg), set(DEFAULT_CONFIG))

    def test_startup_does_not_rewrite_the_file(self):
        """Sinais so podem ser conectados apos a hidratacao dos widgets."""
        before = os.path.getmtime(self.cfg)
        SettingsPanel()
        self.assertEqual(os.path.getmtime(self.cfg), before)

    def test_widgets_hydrate_from_disk(self):
        panel = SettingsPanel()
        self.assertEqual(panel.device_group.checkedId(), 2)   # gpu
        self.assertEqual(panel.md_path_display.text(), "C:/x")

    def test_changing_the_device_persists_immediately(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(self._saved()["device"], "cpu")

    def test_changing_threads_persists(self):
        panel = SettingsPanel()
        panel.spin_threads.setValue(3)
        self.assertEqual(self._saved()["num_threads"], 3)

    def test_round_trip_restores_every_key(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        panel.spin_threads.setValue(3)

        restored = SettingsPanel()
        self.assertEqual(restored.device_group.checkedId(), 1)
        self.assertEqual(restored.spin_threads.value(), 3)

    def test_unrelated_keys_survive_a_save(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(self._saved()["md_path"], "C:/x")

    def test_vlm_model_survives_a_save(self):
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"device": "gpu", "md_path": "C:/x",
                       "vlm_model": "granite_docling_v2_500m",
                       "vlm_engine": "api", "vlm_concurrency": 32}, f)
        panel = SettingsPanel()
        panel.rb_cpu.click()
        saved = self._saved()
        self.assertEqual(saved["vlm_model"], "granite_docling_v2_500m")
        self.assertEqual(saved["vlm_engine"], "api")
        self.assertEqual(saved["vlm_concurrency"], 32)

    def test_saved_file_always_holds_the_whole_schema(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(set(self._saved()), set(DEFAULT_CONFIG))

    def test_a_path_saved_but_now_invalid_still_shows(self):
        """Caminho que ficou invalido (pendrive removido, pasta apagada) tem
        de aparecer para o usuario corrigir, nao sumir calado."""
        panel = SettingsPanel()
        self.assertEqual(panel.md_path_display.text(), "C:/x")

    def test_corrupt_config_falls_back_instead_of_crashing(self):
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            f.write("{ isto nao e json")
        cfg = load_merged_config()
        self.assertEqual(set(cfg), set(DEFAULT_CONFIG))


class TestFlowAwarePanel(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_flow_")
        self.cfg = os.path.join(self.dir, "config.json")
        self.patcher = patch.object(parser, "CONFIG_PATH", self.cfg)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_set_flow_toggles_groups(self):
        panel = SettingsPanel()
        panel.set_flow("docx")
        self.assertFalse(panel.group_motor.isHidden())
        self.assertFalse(panel.group_paths_docx.isHidden())
        self.assertTrue(panel.group_paths_md.isHidden())
        panel.set_flow("md")
        self.assertTrue(panel.group_motor.isHidden())
        self.assertTrue(panel.group_paths_docx.isHidden())
        self.assertFalse(panel.group_paths_md.isHidden())

    def test_device_and_threads_stay_visible_in_both_flows(self):
        panel = SettingsPanel()
        for flow in ("md", "docx"):
            panel.set_flow(flow)
            self.assertFalse(panel.rb_auto.isHidden())
            self.assertFalse(panel.spin_threads.isHidden())

    def test_ocr_hint_only_in_docx(self):
        panel = SettingsPanel()
        panel.set_flow("docx")
        self.assertFalse(panel.lbl_ocr_hint.isHidden())
        panel.set_flow("md")
        self.assertTrue(panel.lbl_ocr_hint.isHidden())

    def test_docx_path_persists_and_hydrates(self):
        target = tempfile.mkdtemp(prefix="de_out_")
        self.addCleanup(shutil.rmtree, target, True)
        panel = SettingsPanel()
        with patch("settings_panel.QFileDialog.getExistingDirectory",
                   return_value=target):
            panel.btn_docx_path.click()
        self.assertEqual(load_merged_config()["docx_path"], target)
        restored = SettingsPanel()
        self.assertEqual(restored.docx_path_display.text(), target)


if __name__ == "__main__":
    unittest.main()


class TestFlowPanelWidth(unittest.TestCase):
    """Painel do fluxo docx nao pode ser mais largo que o do md: a coluna
    esquerda tem ~40% da janela e o excesso vira scroll horizontal cortando
    botoes (Browse, Threads)."""

    def test_docx_flow_min_width_fits_md_flow(self):
        from config_schema import FLOW_DOCX, FLOW_MD

        panel = SettingsPanel()
        panel.set_flow(FLOW_MD)
        md_width = panel.minimumSizeHint().width()
        panel.set_flow(FLOW_DOCX)
        docx_width = panel.minimumSizeHint().width()
        self.assertLessEqual(docx_width, md_width + 16)
