import sys
import os
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QScrollArea, QProgressBar, QPushButton, QFileDialog, QCheckBox, QMenu,
    QButtonGroup, QLabel,
)
from PyQt6.QtGui import QIcon

from batch import (
    _already_converted, _destination, _load_resume_log, _record_conversion,
    _resume_log_path, expand_inputs,
)
from config_schema import FLOW_DOCX, FLOW_MD, flow_accepts
from engines.to_docx import unique_docx_path
from settings_panel import SettingsPanel, load_merged_config
from queue_table import QueueTable
from log_console import LogConsole
from pipeline import ExtractionRunner
from theme import build_stylesheet

# Filtro do diálogo de arquivos por fluxo; "Todos" fica de fora do dict porque
# vale para qualquer fluxo. flow_accepts continua decidindo o que entra.
FLOW_FILTERS = {
    FLOW_MD: "Documentos (*.pdf *.docx *.pptx *.sdocx *.spd)",
    FLOW_DOCX: "Imagens e PDF (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp)",
}
ALL_FILTER = "Todos (*.*)"

# Texto ao lado do seletor: diz o que o fluxo ativo faz, em uma linha
FLOW_HINTS = {
    FLOW_MD: "Documento vira Markdown; imagens vao para a pasta imagens",
    FLOW_DOCX: "PDF ou imagem vira DOCX editavel, com estilos do Word",
}

# Coluna Motor: o evento "engine" do worker vira um rotulo curto
ENGINE_LABELS = {"layout": "Layout", "ocr": "OCR"}

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.flow = FLOW_MD
        self.setWindowTitle("Document Extractor")
        self.resize(1024, 768)

        # Garante a resolução e localização corretas de ativos/ícones em builds empacotados
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))

        icon_path = os.path.join(base_path, "icone.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self._build_left_panel())
        self.splitter.addWidget(self._build_right_panel())

        # Proporção fixa 40/60, sem colapso de nenhum dos lados.
        # setSizes semeia a divisão inicial (que senão viria do sizeHint dos
        # painéis); os stretch factors mantêm a razão nos resizes seguintes.
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setSizes([int(self.width() * 0.4), int(self.width() * 0.6)])
        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, False)

        central = QWidget()
        column = QVBoxLayout(central)
        # a barra fica na altura natural; so o splitter recebe o espaco extra
        column.addWidget(self._build_flow_bar(), 0)
        column.addWidget(self.splitter, 1)
        self.setCentralWidget(central)
        self.set_flow(FLOW_MD)

    def _build_flow_bar(self):
        """Seletor de fluxo no topo: troca o painel esquerdo e a coluna Motor."""
        self.seg_md = QPushButton("Markdown")
        # → e a seta de "PDF -> DOCX"; escape para o literal ficar ASCII
        self.seg_docx = QPushButton("PDF → DOCX")
        self.flow_group = QButtonGroup(self)
        for button in (self.seg_md, self.seg_docx):
            button.setCheckable(True)
            # a QSS mira este objectName para os estados do seletor
            button.setObjectName("flow_segment")
            self.flow_group.addButton(button)
        self.seg_md.clicked.connect(lambda: self.set_flow(FLOW_MD))
        self.seg_docx.clicked.connect(lambda: self.set_flow(FLOW_DOCX))

        self.lbl_flow_hint = QLabel()
        # sem wrap o texto inteiro vira largura minima e estoura a barra em janela estreita
        self.lbl_flow_hint.setWordWrap(True)
        row = QHBoxLayout()
        row.setContentsMargins(8, 8, 8, 0)
        row.addWidget(self.seg_md)
        row.addWidget(self.seg_docx)
        row.addSpacing(12)
        row.addWidget(self.lbl_flow_hint, 1)
        bar = QWidget()
        bar.setLayout(row)
        return bar

    def set_flow(self, flow):
        """Troca o fluxo ativo e propaga para a fila, o painel e o filtro.

        O marcado e setado pelo botao que vai ficar ativo: o grupo exclusivo
        nao deixa desmarcar o unico marcado, entao a ordem aqui importa.
        """
        self.flow = flow
        (self.seg_docx if flow == FLOW_DOCX else self.seg_md).setChecked(True)
        self.lbl_flow_hint.setText(FLOW_HINTS[flow])
        self.queue_table.set_flow(flow)
        self.settings_panel.set_flow(flow)

    def _build_left_panel(self):
        self.settings_panel = SettingsPanel()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.settings_panel)
        return scroll

    def _build_right_panel(self):
        self.right_panel = QWidget()
        layout = QVBoxLayout(self.right_panel)

        self.queue_table = QueueTable()
        self.log_console = LogConsole()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)  # sem isto o valor default e -1, nao 0
        self.btn_process = QPushButton("Processar fila")
        # a QSS mira este objectName para dar a cor de acao so a ele
        self.btn_process.setObjectName("btn_process")
        self.btn_process.clicked.connect(self.process_queue)

        # o menu chama por lambda para o clique resolver self.add_* na hora
        self.btn_add = QPushButton("Adicionar na Fila")
        add_menu = QMenu(self.btn_add)
        add_menu.addAction("Arquivos…", lambda: self.add_files())
        add_menu.addAction("Pasta…", lambda: self.add_folder())
        self.btn_add.setMenu(add_menu)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_processing)

        self.chk_resume = QCheckBox("Retomar (pular ja convertidos)")
        self.chk_resume.setChecked(True)

        # os botoes ficam na largura natural, alinhados a direita: em largura
        # total o ambar dominaria a tela em vez de marcar uma acao
        actions = QHBoxLayout()
        actions.addWidget(self.btn_add)
        actions.addWidget(self.chk_resume)
        actions.addStretch(1)
        actions.addWidget(self.btn_cancel)
        actions.addWidget(self.btn_process)

        layout.addWidget(self.queue_table, 2)
        layout.addLayout(actions)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.log_console, 3)

        self._current_row = None
        # (raiz do destino, log carregado) -- recarrega so quando a raiz muda,
        # nao a cada linha da fila
        self._resume_cache = (None, {})
        # alvos DOCX ja dados nesta janela: dois a.pdf de pastas diferentes
        # ganham nomes distintos (a.docx, a-2.docx)
        self._docx_claimed = {}

        self.runner = ExtractionRunner(self)
        self.runner.event_received.connect(self._on_event)
        self.runner.finished.connect(self._on_finished)
        return self.right_panel

    def closeEvent(self, event):
        """Sem isto o worker persistente (pipeline.ExtractionRunner) fica
        orfao quando a janela fecha, travando VRAM."""
        self.runner.shutdown()
        super().closeEvent(event)

    def add_files(self):
        """Enfileira arquivos escolhidos, so os que o fluxo ativo aceita.

        Recusado nao vira linha Failed: nunca entrou na fila, so vira aviso.
        """
        filters = f"{FLOW_FILTERS[self.flow]};;{ALL_FILTER}"
        paths, _ = QFileDialog.getOpenFileNames(self, "Escolher arquivos", "", filters)
        if not paths:
            return
        accepted = [path for path in paths if flow_accepts(self.flow, path)]
        skipped = len(paths) - len(accepted)
        self.queue_table.add_files(accepted)
        if skipped:
            self.log_console.append_event({
                "type": "log", "level": "warn",
                "message": f"{skipped} arquivo(s) ignorado(s) neste fluxo"})

    def add_folder(self):
        """Enfileira uma pasta inteira, subpastas incluidas.

        A raiz escolhida viaja com cada arquivo: e ela que faz a saida repetir
        a arvore de entrada em vez de achatar tudo numa pasta so.
        """
        folder = QFileDialog.getExistingDirectory(self, "Escolher pasta")
        if not folder:
            return
        added = self.queue_table.add_files(expand_inputs([folder], self.flow))
        self.log_console.append_event({
            "type": "log", "level": "info",
            "message": f"{len(added)} arquivo(s) adicionados de {folder}"})

    def _on_event(self, event):
        if event["type"] == "progress":
            if event["total"]:
                self.progress_bar.setValue(
                    int(event["current"] / event["total"] * 100))
            return
        if event["type"] == "engine":
            # informativo: so preenche a coluna Motor da linha em andamento
            if self._current_row is not None:
                self.queue_table.set_engine(
                    self._current_row, ENGINE_LABELS.get(event.get("engine"), ""))
            return
        self.log_console.append_event(event)

    def _on_finished(self, result):
        level = "info" if result.get("success") else "error"
        message = ("Extracao concluida" if result.get("success")
                   else result.get("error", "Falhou"))
        self.log_console.append_event(
            {"type": "log", "level": level, "message": message})

        if self._current_row is not None:
            source = self.queue_table.file_paths()[self._current_row]
            if result.get("success"):
                if self.flow == FLOW_DOCX:
                    # o worker ja gravou o DOCX: aqui so registra
                    self._log_docx_saved(source, result.get("output") or "")
                else:
                    self._save_markdown(source, result.get("text") or "")
            self.queue_table.set_status(
                self._current_row, "Done" if result.get("success") else "Failed")
            self._current_row = None
        # um arquivo que falhou nao interrompe a fila: o proximo segue
        self._start_next()

    def _output_key(self):
        """Chave do config que guarda a pasta de saida do fluxo ativo."""
        return "docx_path" if self.flow == FLOW_DOCX else "md_path"

    def _resume_done_log(self, target_dir, flow):
        """Log de conversoes bem-sucedidas na raiz do destino, cacheado
        enquanto a raiz e o fluxo nao mudam -- sem isto, uma fila de milhares
        de linhas reabriria o arquivo de log uma vez por linha."""
        if not target_dir:
            return {}
        cached_key, cached_log = self._resume_cache
        if cached_key == (target_dir, flow):
            return cached_log
        done = _load_resume_log(_resume_log_path(target_dir), flow)
        self._resume_cache = ((target_dir, flow), done)
        return done

    def _target_dir(self, source_path):
        """Pasta de destino deste arquivo.

        Arquivo vindo de uma pasta arrastada reproduz o subcaminho dela dentro
        da pasta de saida do fluxo; arquivo avulso cai direto nela, como
        sempre. Mesma regra do lote headless — dividir isso em duas
        implementacoes so faria GUI e CLI divergirem.
        """
        config = load_merged_config()
        base = config[self._output_key()] or os.path.dirname(source_path)
        return _destination(source_path,
                            self.queue_table.root_for(source_path), base)

    def _log_docx_saved(self, source_path, output):
        """Registra o DOCX que o worker gravou e, com retomada ligada, o log
        de conversoes do fluxo docx (chave propria, fora do Markdown)."""
        self.log_console.append_event({
            "type": "log", "level": "info", "message": f"Salvo em {output}"})
        docx_root = load_merged_config()["docx_path"]
        if docx_root and self.chk_resume.isChecked():
            _record_conversion(_resume_log_path(docx_root), source_path, FLOW_DOCX)
            self._resume_cache = (None, {})

    def _skip_row(self, row, message, level="warn"):
        """Linha que nao roda neste fluxo: Failed com um aviso no log. A fila
        segue -- uma linha ruim nao pode parar as demais."""
        self.queue_table.set_status(row, "Failed")
        self.log_console.append_event({
            "type": "log", "level": level, "message": message})

    def _save_markdown(self, source_path, text):
        """Grava o Markdown extraido em md_path.

        Isto era trabalho da thread de background do app.py Flask, removida na
        Fase 3 sem substituto: a extracao rodava inteira e nao deixava arquivo.
        """
        target_dir = self._target_dir(source_path)
        name = os.path.splitext(os.path.basename(source_path))[0] + ".md"
        target = os.path.join(target_dir, name)
        try:
            # a subpasta espelhada pode nao existir ainda; criar aqui dentro
            # do try porque md_path apontando para um ARQUIVO tambem cai como
            # OSError, e isso tem de virar mensagem, nao stack trace
            os.makedirs(target_dir, exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            # preserva a mensagem real: "erro ao salvar" generico ja escondeu
            # causa raiz por horas neste ecossistema
            self.log_console.append_event({
                "type": "log", "level": "error",
                "message": f"Erro ao salvar {target}: {e}"})
            return
        self.log_console.append_event({
            "type": "log", "level": "info", "message": f"Salvo em {target}"})

        base = load_merged_config()["md_path"]
        if base and self.chk_resume.isChecked():
            _record_conversion(_resume_log_path(base), source_path)
            self._resume_cache = (None, {})  # log mudou, cache invalida

    def process_queue(self):
        """Processa a fila do inicio, um arquivo por vez.

        Linhas canceladas voltam para a fila: cancelar foi decisao do usuario,
        e clicar em processar de novo e o jeito natural de retomar. Done e
        Failed ficam como estao.
        """
        for row in range(self.queue_table.rowCount()):
            if self.queue_table.item(row, 1).text() == "Canceled":
                self.queue_table.set_status(row, "Queued")
        self._start_next()

    def cancel_processing(self):
        """Derruba o processo em andamento e para a fila onde esta.

        Cancelar e uma decisao do usuario, nao uma falha: a fila nao avanca
        para o proximo arquivo como faria depois de um erro.
        """
        self.runner.cancel()
        if self._current_row is not None:
            self.queue_table.set_status(self._current_row, "Canceled")
            self._current_row = None
        self.log_console.append_event({
            "type": "log", "level": "warn", "message": "Extracao cancelada"})
        self.progress_bar.setValue(0)
        self._set_running(False)

    def _set_running(self, running):
        self.btn_process.setEnabled(not running)
        self.btn_cancel.setEnabled(running)
        # o fluxo nao troca no meio de uma execucao: worker e fila sao de um so
        self.seg_md.setEnabled(not running)
        self.seg_docx.setEnabled(not running)

    def _start_next(self):
        """Dispara a proxima linha ainda em 'Queued'. Sem nenhuma, para.

        Linha que o fluxo ativo nao aceita vira 'Failed' com aviso e a fila
        segue. Com o checkbox de retomada marcado, linha cuja fonte ja
        convertida com sucesso neste fluxo (e sem mudanca desde entao) vira
        'Done' sem rodar nada -- so avanca pra proxima, no mesmo laco.
        """
        flow = self.flow
        config = load_merged_config()
        target_dir = config[self._output_key()]
        done_log = (self._resume_done_log(target_dir, flow)
                    if self.chk_resume.isChecked() else {})
        for row, path in enumerate(self.queue_table.file_paths()):
            if self.queue_table.item(row, 1).text() != "Queued":
                continue
            # o fluxo md segue como sempre: o runner recusa o formato errado
            # com "Formato nao suportado" e a linha vira Failed do mesmo jeito
            if flow == FLOW_DOCX and not flow_accepts(flow, path):
                self._skip_row(row, f"{path} ignorado neste fluxo")
                continue
            if flow == FLOW_DOCX and not target_dir:
                # fail closed: sem docx_path nao grava DOCX ao lado da origem
                self._skip_row(row, "Pasta de destino do DOCX nao configurada: "
                                    "defina docx_path", level="error")
                continue
            if done_log and _already_converted(done_log, path):
                self.queue_table.set_status(row, "Done")
                self.log_console.append_event({
                    "type": "log", "level": "info",
                    "message": f"Pulado (ja convertido): {path}"})
                continue
            self._current_row = row
            self.queue_table.set_status(row, "Running")
            self.progress_bar.setValue(0)
            self._set_running(True)
            if flow == FLOW_DOCX:
                target = unique_docx_path(self._target_dir(path), path,
                                          self._docx_claimed)
                self.runner.start(path, config_override=dict(
                    config, docx_target=target), flow=FLOW_DOCX)
            else:
                # o worker precisa do destino ja espelhado: e de md_path que ele
                # deriva a subpasta das imagens recortadas
                self.runner.start(path, config_override=dict(
                    config, md_path=self._target_dir(path)))
            return
        self._set_running(False)

def main():
    app = QApplication(sys.argv)
    # Fusion primeiro, folha depois: o estilo base sobrescreve QSS aplicada
    # antes dele
    app.setStyle("Fusion")
    app.setStyleSheet(build_stylesheet())

    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
