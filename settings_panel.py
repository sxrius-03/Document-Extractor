"""Painel de configuracoes do Document Extractor (Fase 4).

Expoe o schema canonico do config.json e o widget SettingsPanel usado no
painel esquerdo do QSplitter da MainWindow.
"""

import os

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel,
    QLineEdit, QPushButton, QRadioButton, QButtonGroup, QSpinBox, QCheckBox,
)

from engines.parser import load_config

# Schema canonico. Chaves ausentes no config.json herdam estes valores.
DEFAULT_CONFIG = {
    "device": "auto",
    "md_path": "",
    "img_path": "",
    "num_threads": 1,
    "ocr_enabled": False,
    "tesseract_path": "",
    "ocr_language": "por",
}

# Mapeamento id do QButtonGroup <-> valor persistido em config.json
DEVICE_BY_ID = {0: "auto", 1: "cpu", 2: "gpu"}
ID_BY_DEVICE = {v: k for k, v in DEVICE_BY_ID.items()}


def load_merged_config():
    """Le config.json e completa chaves faltantes com DEFAULT_CONFIG."""
    return {**DEFAULT_CONFIG, **load_config()}


class SettingsPanel(QWidget):
    """Painel rolavel com os grupos Paths / Processing / OCR."""

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.addWidget(self._build_paths_group())
        layout.addWidget(self._build_processing_group())
        layout.addWidget(self._build_ocr_group())
        layout.addStretch(1)

        self._config = load_merged_config()
        self._apply_config(self._config)

    # ------------------------------------------------------------------ UI

    def _build_paths_group(self):
        box = QGroupBox("📁 Paths")
        grid = QGridLayout(box)

        self.md_path_display = QLineEdit()
        self.md_path_display.setReadOnly(True)
        self.btn_md_path = QPushButton("Browse")
        grid.addWidget(QLabel("Markdown:"), 0, 0)
        grid.addWidget(self.md_path_display, 0, 1)
        grid.addWidget(self.btn_md_path, 0, 2)

        self.img_path_display = QLineEdit()
        self.img_path_display.setReadOnly(True)
        self.btn_img_path = QPushButton("Browse")
        grid.addWidget(QLabel("Imagens:"), 1, 0)
        grid.addWidget(self.img_path_display, 1, 1)
        grid.addWidget(self.btn_img_path, 1, 2)

        grid.setColumnStretch(1, 1)
        return box

    def _build_processing_group(self):
        box = QGroupBox("⚙️ Processing")
        layout = QGridLayout(box)

        self.rb_auto = QRadioButton("Auto")
        self.rb_cpu = QRadioButton("CPU")
        self.rb_gpu = QRadioButton("GPU")

        self.device_group = QButtonGroup(self)
        self.device_group.addButton(self.rb_auto, 0)
        self.device_group.addButton(self.rb_cpu, 1)
        self.device_group.addButton(self.rb_gpu, 2)

        devices = QHBoxLayout()
        devices.addWidget(self.rb_auto)
        devices.addWidget(self.rb_cpu)
        devices.addWidget(self.rb_gpu)
        devices.addStretch(1)

        layout.addWidget(QLabel("Device:"), 0, 0)
        layout.addLayout(devices, 0, 1)

        self.spin_threads = QSpinBox()
        self.spin_threads.setRange(1, os.cpu_count() or 8)
        layout.addWidget(QLabel("Threads:"), 1, 0)
        layout.addWidget(self.spin_threads, 1, 1)

        layout.setColumnStretch(1, 1)
        return box

    def _build_ocr_group(self):
        box = QGroupBox("🔍 OCR")
        grid = QGridLayout(box)

        self.chk_ocr = QCheckBox("Enable OCR")
        grid.addWidget(self.chk_ocr, 0, 0, 1, 3)

        self.tesseract_display = QLineEdit()
        self.tesseract_display.setReadOnly(True)
        self.btn_tesseract = QPushButton("Browse")
        grid.addWidget(QLabel("Tesseract:"), 1, 0)
        grid.addWidget(self.tesseract_display, 1, 1)
        grid.addWidget(self.btn_tesseract, 1, 2)

        self.ocr_language = QLineEdit()
        self.ocr_language.setPlaceholderText("por")
        grid.addWidget(QLabel("Idioma:"), 2, 0)
        grid.addWidget(self.ocr_language, 2, 1)

        grid.setColumnStretch(1, 1)
        return box

    # -------------------------------------------------------------- Config

    def _apply_config(self, cfg):
        """Hidrata os widgets. Chamado antes de qualquer conexao de sinal."""
        button = self.device_group.button(ID_BY_DEVICE.get(cfg["device"], 0))
        if button is not None:
            button.setChecked(True)

        self.md_path_display.setText(cfg["md_path"])
        self.img_path_display.setText(cfg["img_path"])
        self.spin_threads.setValue(
            max(self.spin_threads.minimum(),
                min(int(cfg["num_threads"]), self.spin_threads.maximum()))
        )
        self.chk_ocr.setChecked(bool(cfg["ocr_enabled"]))
        self.tesseract_display.setText(cfg["tesseract_path"])
        self.ocr_language.setText(cfg["ocr_language"])
