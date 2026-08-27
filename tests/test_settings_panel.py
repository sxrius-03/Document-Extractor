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
        self.assertEqual(cfg["ocr_language"], "auto")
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
        self.assertEqual(panel.ocr_language.currentData(), "auto")

    def test_changing_the_device_persists_immediately(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(self._saved()["device"], "cpu")

    def test_changing_threads_persists(self):
        panel = SettingsPanel()
        panel.spin_threads.setValue(3)
        self.assertEqual(self._saved()["num_threads"], 3)

    def test_toggling_ocr_persists(self):
        panel = SettingsPanel()
        panel.chk_ocr.setChecked(True)
        self.assertTrue(self._saved()["ocr_enabled"])

    def test_language_is_a_closed_list_with_auto_first(self):
        """Campo livre deixava digitar "pt", que nao existe no Tesseract (o
        codigo e "por"): o OCR rodava no idioma errado sem um aviso."""
        panel = SettingsPanel()
        self.assertEqual(panel.ocr_language.itemData(0), "auto")
        codes = [panel.ocr_language.itemData(i)
                 for i in range(panel.ocr_language.count())]
        self.assertNotIn("pt", codes)
        for lang in config_schema.installed_languages():
            if lang != "osd":
                self.assertIn(lang, codes)

    def test_osd_is_not_offered_as_a_language(self):
        panel = SettingsPanel()
        codes = [panel.ocr_language.itemData(i)
                 for i in range(panel.ocr_language.count())]
        self.assertNotIn("osd", codes)

    def test_language_not_installed_still_shows_instead_of_resetting(self):
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"ocr_language": "jpn"}, f)
        panel = SettingsPanel()
        self.assertEqual(panel.ocr_language.currentData(), "jpn")

    def test_tesseract_autofills_when_the_config_is_empty(self):
        with patch.object(config_schema, "resolve_tesseract",
                          return_value=DETECTED_TESSERACT):
            panel = SettingsPanel()
        self.assertEqual(panel.tesseract_display.text(), DETECTED_TESSERACT)

    def test_the_autofilled_tesseract_gets_persisted_on_the_next_save(self):
        """O startup nao pode escrever em disco, entao o caminho detectado so
        vira arquivo na primeira alteracao. Se ele nao viajasse junto, a GUI
        mostraria um caminho que o config nunca teve."""
        with patch.object(config_schema, "resolve_tesseract",
                          return_value=DETECTED_TESSERACT):
            panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(self._saved()["tesseract_path"], DETECTED_TESSERACT)

    def test_a_configured_tesseract_is_not_overwritten_by_autodetection(self):
        with io.open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"tesseract_path": CONFIGURED_TESSERACT}, f)
        with patch.object(config_schema, "resolve_tesseract",
                          return_value=DETECTED_TESSERACT):
            panel = SettingsPanel()
        self.assertEqual(panel.tesseract_display.text(), CONFIGURED_TESSERACT)

    def test_round_trip_restores_every_key(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        panel.spin_threads.setValue(3)
        panel.chk_ocr.setChecked(True)
        panel._select_language("eng")

        restored = SettingsPanel()
        self.assertEqual(restored.device_group.checkedId(), 1)
        self.assertEqual(restored.spin_threads.value(), 3)
        self.assertTrue(restored.chk_ocr.isChecked())
        self.assertEqual(restored.ocr_language.currentData(), "eng")

    def test_unrelated_keys_survive_a_save(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(self._saved()["md_path"], "C:/x")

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


if __name__ == "__main__":
    unittest.main()
