"""Painel de configuracoes do Document Extractor (Fase 4).

Expoe o schema canonico do config.json e o widget SettingsPanel usado no
painel esquerdo do QSplitter da MainWindow.
"""

import os

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel,
    QLineEdit, QPushButton, QRadioButton, QButtonGroup, QSpinBox,
    QFileDialog, QMessageBox,
)

import config_schema as _schema
from engines.parser import CONFIG_PATH, load_config, save_config

# O schema mora em config_schema (sem Qt), para a API de lote poder usar o
# mesmo contrato sem importar PyQt6.
DEFAULT_CONFIG = _schema.DEFAULT_CONFIG

# Mapeamento id do QButtonGroup <-> valor persistido em config.json
DEVICE_BY_ID = {0: "auto", 1: "cpu", 2: "gpu"}
ID_BY_DEVICE = {v: k for k, v in DEVICE_BY_ID.items()}


def load_merged_config():
    """Le config.json e completa chaves faltantes com DEFAULT_CONFIG."""
    return {**DEFAULT_CONFIG, **load_config()}


def _is_writable_dir(path):
    """True apenas se o caminho existe, e diretorio e aceita escrita.

    No Windows os.access(path, os.W_OK) devolve True para diretorios onde a
    ACL nega escrita, entao a unica checagem confiavel e tentar criar um
    arquivo de verdade.

    Nao usar tempfile aqui: no Windows ele interpreta o PermissionError de uma
    pasta protegida como colisao de nome e repete ate TMP_MAX (~10 mil vezes),
    travando a thread da GUI por minutos. Uma tentativa unica, e so.
    """
    if not os.path.isdir(path):
        return False
    probe = os.path.join(path, ".document_extractor_write_test")
    try:
        fd = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:
        return False
    os.close(fd)
    try:
        os.remove(probe)
    except OSError:
        pass  # sonda criada mas nao removivel: escrever, que era a pergunta, funciona
    return True


class SettingsPanel(QWidget):
    """Painel rolavel com os grupos Paths / Processing / OCR."""

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        self.group_paths_md = self._build_paths_group()
        self.group_paths_docx = self._build_paths_docx_group()
        self.group_motor = self._build_motor_group()
        layout.addWidget(self.group_paths_md)
        layout.addWidget(self.group_paths_docx)
        layout.addWidget(self.group_motor)
        layout.addWidget(self._build_processing_group())
        layout.addStretch(1)

        self._config = load_merged_config()
        self._apply_config(self._config)
        self._connect_signals()
        self.set_flow(_schema.FLOW_MD)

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

        grid.addWidget(QLabel("Imagens:"), 1, 0)
        # sem seletor: as imagens nascem numa subpasta do destino do Markdown
        self.lbl_img_hint = QLabel(f"subpasta \"{_schema.IMAGE_SUBDIR}\" no destino acima")
        grid.addWidget(self.lbl_img_hint, 1, 1, 1, 2)

        grid.setColumnStretch(1, 1)
        return box

    def _build_paths_docx_group(self):
        box = QGroupBox("📁 Paths (DOCX)")
        grid = QGridLayout(box)

        self.docx_path_display = QLineEdit()
        self.docx_path_display.setReadOnly(True)
        self.btn_docx_path = QPushButton("Browse")
        grid.addWidget(QLabel("DOCX:"), 0, 0)
        grid.addWidget(self.docx_path_display, 0, 1)
        grid.addWidget(self.btn_docx_path, 0, 2)

        # sem pasta de figuras: elas vao embutidas no proprio .docx
        figuras = QLabel("Figuras: ficam dentro do .docx, sem pasta separada")
        figuras.setWordWrap(True)
        grid.addWidget(figuras, 1, 0, 1, 3)

        grid.setColumnStretch(1, 1)
        return box

    def _build_motor_group(self):
        """Informativo: o motor sai do arquivo, o usuario nao escolhe."""
        box = QGroupBox("Motor")
        layout = QVBoxLayout(box)
        # quebra de linha: sem ela o rotulo longo define a largura minima do painel
        for text in ("Layout: PDF com texto selecionavel. Rapido e fiel ao layout.",
                     "OCR: PDF escaneado ou imagem. Reconhece o texto das paginas."):
            label = QLabel(text)
            label.setWordWrap(True)
            layout.addWidget(label)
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

        self.lbl_ocr_hint = QLabel("Device e Threads valem para o motor VLM.")
        layout.addWidget(self.lbl_ocr_hint, 3, 0, 1, 2)

        layout.setColumnStretch(1, 1)
        return box

    def _apply_config(self, cfg):
        """Hidrata os widgets. Chamado antes de qualquer conexao de sinal."""
        self._vlm_model = cfg.get("vlm_model", "")
        self._vlm_engine = cfg.get(
            "vlm_engine", _schema.DEFAULT_CONFIG["vlm_engine"])
        self._vlm_api_url = cfg.get(
            "vlm_api_url", _schema.DEFAULT_CONFIG["vlm_api_url"])
        self._vlm_concurrency = cfg.get(
            "vlm_concurrency", _schema.DEFAULT_CONFIG["vlm_concurrency"])
        button = self.device_group.button(ID_BY_DEVICE.get(cfg["device"], 0))
        if button is not None:
            button.setChecked(True)

        self.md_path_display.setText(cfg["md_path"])
        self.docx_path_display.setText(cfg["docx_path"])
        self.spin_threads.setValue(
            max(self.spin_threads.minimum(),
                min(int(cfg["num_threads"]), self.spin_threads.maximum()))
        )

    def _connect_signals(self):
        """Liga tudo ao unico slot de auto-save. Chamado apos _apply_config."""
        self.btn_md_path.clicked.connect(
            lambda: self._pick_directory(self.md_path_display))
        self.btn_docx_path.clicked.connect(
            lambda: self._pick_directory(self.docx_path_display))

        self.device_group.buttonClicked.connect(self._save_config)
        self.spin_threads.valueChanged.connect(self._save_config)
        # Os displays de path sao read-only: quem salva e o proprio seletor,
        # senao cada escolha gravaria duas vezes.

    def _collect_config(self):
        """Le o estado atual dos widgets e monta o dict completo."""
        return {
            "device": DEVICE_BY_ID.get(self.device_group.checkedId(), "auto"),
            "md_path": self.md_path_display.text(),
            "docx_path": self.docx_path_display.text(),
            "num_threads": self.spin_threads.value(),
            "vlm_model": getattr(self, "_vlm_model", ""),
            "vlm_engine": getattr(
                self, "_vlm_engine", _schema.DEFAULT_CONFIG["vlm_engine"]),
            "vlm_api_url": getattr(
                self, "_vlm_api_url", _schema.DEFAULT_CONFIG["vlm_api_url"]),
            "vlm_concurrency": getattr(
                self, "_vlm_concurrency",
                _schema.DEFAULT_CONFIG["vlm_concurrency"]),
        }

    def set_flow(self, flow):
        """Mostra os grupos do fluxo escolhido. Oculta por visibilidade: os
        widgets sao os mesmos, so muda o que aparece."""
        is_docx = flow == _schema.FLOW_DOCX
        self.group_paths_md.setVisible(not is_docx)
        self.group_paths_docx.setVisible(is_docx)
        self.group_motor.setVisible(is_docx)
        self.lbl_ocr_hint.setVisible(is_docx)

    def _save_config(self, *_args):
        cfg = self._collect_config()
        if not save_config(cfg):
            QMessageBox.warning(
                self, "Configuracao nao salva",
                f"Nao foi possivel gravar as configuracoes em:\n{CONFIG_PATH}",
            )
            return
        self._config = cfg

    # ------------------------------------------------------------- Dialogos

    def _pick_directory(self, display_widget):
        path = QFileDialog.getExistingDirectory(
            self, "Selecione a pasta", display_widget.text() or "")
        if not path:
            return
        if not _is_writable_dir(path):
            QMessageBox.warning(
                self, "Pasta invalida",
                f"Sem permissao de escrita em:\n{path}\n\n"
                "Escolha outra pasta. O valor anterior foi mantido.",
            )
            return
        display_widget.setText(path)
        self._save_config()
