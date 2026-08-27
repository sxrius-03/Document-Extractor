"""Painel de configuracoes do Document Extractor (Fase 4).

Expoe o schema canonico do config.json e o widget SettingsPanel usado no
painel esquerdo do QSplitter da MainWindow.
"""

import os

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel,
    QLineEdit, QPushButton, QRadioButton, QButtonGroup, QSpinBox, QCheckBox,
    QComboBox, QFileDialog, QMessageBox,
)

import config_schema as _schema
from engines.parser import CONFIG_PATH, load_config, save_config

# O schema mora em config_schema (sem Qt), para a API de lote poder usar o
# mesmo contrato sem importar PyQt6.
DEFAULT_CONFIG = _schema.DEFAULT_CONFIG

# Rotulo do modo automatico. O valor persistido continua sendo "auto".
AUTO_LABEL = "Automatico"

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
        layout.addWidget(self._build_paths_group())
        layout.addWidget(self._build_processing_group())
        layout.addWidget(self._build_ocr_group())
        layout.addStretch(1)

        self._config = load_merged_config()
        self._apply_config(self._config)
        self._connect_signals()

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

        # sem isto toda equacao vira "<!-- formula-not-decoded -->" no .md
        self.chk_formula = QCheckBox("Formulas em LaTeX")
        self.chk_formula.setToolTip(
            "Converte equacoes em LaTeX. Baixa um modelo na primeira vez e "
            "deixa a conversao mais lenta.")
        layout.addWidget(self.chk_formula, 2, 0, 1, 2)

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

        # Combo, e nao campo livre: digitar "pt" ali (o codigo certo e "por")
        # falhava calado, com o OCR rodando no idioma errado sem avisar.
        self.ocr_language = QComboBox()
        self.ocr_language.addItem(AUTO_LABEL, "auto")
        for lang in _schema.installed_languages():
            if lang != "osd":   # osd le orientacao, nao texto
                self.ocr_language.addItem(lang, lang)
        grid.addWidget(QLabel("Idioma:"), 2, 0)
        grid.addWidget(self.ocr_language, 2, 1, 1, 2)

        grid.setColumnStretch(1, 1)
        return box

    # -------------------------------------------------------------- Config

    def _apply_config(self, cfg):
        """Hidrata os widgets. Chamado antes de qualquer conexao de sinal."""
        button = self.device_group.button(ID_BY_DEVICE.get(cfg["device"], 0))
        if button is not None:
            button.setChecked(True)

        self.md_path_display.setText(cfg["md_path"])
        self.spin_threads.setValue(
            max(self.spin_threads.minimum(),
                min(int(cfg["num_threads"]), self.spin_threads.maximum()))
        )
        self.chk_ocr.setChecked(bool(cfg["ocr_enabled"]))
        self.chk_formula.setChecked(bool(cfg["formula_enrichment"]))
        # "deixe o caminho do tesseract salvo por padrao": config vazio nasce
        # com a autodeteccao ja preenchida. So no display — gravar aqui seria
        # escrever em disco no startup, e e justamente o que nao pode.
        self.tesseract_display.setText(
            cfg["tesseract_path"] or _schema.resolve_tesseract(cfg) or "")
        self._select_language(cfg["ocr_language"])

    def _select_language(self, code):
        """Seleciona o idioma salvo; um codigo nao instalado entra na lista em
        vez de ser trocado calado por outro."""
        code = (code or "auto").strip() or "auto"
        index = self.ocr_language.findData(code)
        if index < 0:
            self.ocr_language.addItem(code, code)
            index = self.ocr_language.count() - 1
        self.ocr_language.setCurrentIndex(index)

    def _connect_signals(self):
        """Liga tudo ao unico slot de auto-save. Chamado apos _apply_config."""
        self.btn_md_path.clicked.connect(
            lambda: self._pick_directory(self.md_path_display))
        self.btn_tesseract.clicked.connect(self._pick_tesseract)

        self.device_group.buttonClicked.connect(self._save_config)
        self.spin_threads.valueChanged.connect(self._save_config)
        self.chk_ocr.toggled.connect(self._save_config)
        self.chk_formula.toggled.connect(self._save_config)
        self.ocr_language.currentIndexChanged.connect(self._save_config)
        # Os displays de path sao read-only: quem salva e o proprio seletor,
        # senao cada escolha gravaria duas vezes.

    def _collect_config(self):
        """Le o estado atual dos widgets e monta o dict completo."""
        return {
            "device": DEVICE_BY_ID.get(self.device_group.checkedId(), "auto"),
            "md_path": self.md_path_display.text(),
            "num_threads": self.spin_threads.value(),
            "ocr_enabled": self.chk_ocr.isChecked(),
            "tesseract_path": self.tesseract_display.text(),
            "ocr_language": self.ocr_language.currentData() or "auto",
            "formula_enrichment": self.chk_formula.isChecked(),
        }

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

    def _pick_tesseract(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, "Selecione tesseract.exe", self.tesseract_display.text() or "",
            "Executaveis (*.exe);;Todos os arquivos (*)")
        if not path:
            return
        if not os.path.isfile(path):
            QMessageBox.warning(
                self, "Executavel invalido",
                f"Arquivo nao encontrado:\n{path}",
            )
            return
        self.tesseract_display.setText(path)
        self._save_config()
