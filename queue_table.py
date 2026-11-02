"""Fila de documentos do Document Extractor.

Expoe o filtro de formatos suportados e o QTableWidget que aceita drop.
"""

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem,
)

from batch import expand_inputs
from config_schema import FLOW_DOCX, FLOW_MD, flow_accepts
from theme import TOKENS

# Estado antes de estetica: a cor responde "o que terminou e o que quebrou"
# sem obrigar a ler. Sem verde de comemoracao — concluir e o esperado.
STATUS_COLORS = {
    "Queued": TOKENS["color_ink_muted"],
    "Running": TOKENS["color_accent"],
    "Done": TOKENS["color_ink"],
    "Failed": TOKENS["color_log_error"],
    "Canceled": TOKENS["color_log_warn"],
}


def supported_paths(urls, flow=FLOW_MD):
    """Filtra QUrls e devolve pares `(caminho, raiz)` de formato suportado.

    Pasta solta na fila entra inteira, subpastas incluidas, e a raiz viaja
    junto: e ela que faz a saida repetir a arvore de entrada em vez de
    achatar tudo numa pasta so. Arquivo avulso nao tem raiz.

    A expansao e a mesma da CLI (`batch.expand_inputs`) de proposito: duas
    implementacoes divergem, e a GUI passaria a enfileirar coisa diferente do
    lote headless.
    """
    pairs = []
    for url in urls:
        if not url.isLocalFile():
            continue
        path = url.toLocalFile()
        if os.path.isdir(path):
            pairs.extend(expand_inputs([path], flow))
        elif flow_accepts(flow, path):
            pairs.append((path, None))
    return pairs


class QueueTable(QTableWidget):
    """Fila de documentos. Aceita drop de arquivos suportados."""

    files_dropped = pyqtSignal(list)

    # o vazio ensina a interface: diz a acao e os formatos aceitos
    EMPTY_MESSAGE = "Arraste PDF, DOCX, PPTX — ou uma pasta inteira — aqui"
    EMPTY_MESSAGE_DOCX = "Arraste PDF ou imagens — ou uma pasta inteira — aqui"

    def __init__(self, parent=None):
        super().__init__(0, 3, parent)
        self.setHorizontalHeaderLabels(["Arquivo", "Status", "Motor"])
        for col in (0, 1, 2):
            self.horizontalHeaderItem(col).setTextAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header = self.horizontalHeader()
        # o nome do arquivo e o dado que importa: ele leva o espaco, e o
        # status encolhe para o proprio conteudo
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        # ponytail: coluna Motor nasce oculta e so aparece no fluxo docx
        self.setColumnHidden(2, True)
        self._paths = []
        self._roots = {}
        self._flow = FLOW_MD

    # ------------------------------------------------------------ empty state

    def set_flow(self, flow):
        """Troca a mensagem do vazio e mostra a coluna Motor so no fluxo docx.

        Os itens da fila ficam: trocar de fluxo nao apaga o que ja foi
        enfileirado. Guarda o fluxo tambem para o drop filtrar por ele.
        """
        self._flow = flow
        is_docx = flow == FLOW_DOCX
        self.EMPTY_MESSAGE = self.EMPTY_MESSAGE_DOCX if is_docx else type(self).EMPTY_MESSAGE
        self.setColumnHidden(2, not is_docx)
        self.viewport().update()

    def set_engine(self, row, engine):
        """Grava o motor usado na linha ("Layout" ou "OCR")."""
        self.item(row, 2).setText(engine)

    def shows_empty_state(self):
        return self.rowCount() == 0

    def paintEvent(self, event):
        """Desenha a dica sobre o viewport vazio.

        Pintar direto evita um QLabel sobreposto que teria de ser reposicionado
        a cada resize.
        """
        super().paintEvent(event)
        if not self.shows_empty_state():
            return
        painter = QPainter(self.viewport())
        painter.setPen(QColor(TOKENS["color_ink_muted"]))
        painter.drawText(self.viewport().rect(),
                         Qt.AlignmentFlag.AlignCenter, self.EMPTY_MESSAGE)
        painter.end()

    # -------------------------------------------------------------- drag/drop

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = supported_paths(event.mimeData().urls(), self._flow)
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        added = self.add_files(paths)
        if added:
            self.files_dropped.emit(added)

    # ------------------------------------------------------------------- api

    def add_files(self, paths):
        """Acrescenta caminhos ainda ausentes. Devolve os que entraram.

        Aceita caminho solto e o par `(caminho, raiz)` de `supported_paths`.
        """
        added = []
        for item in paths:
            path, root = item if isinstance(item, tuple) else (item, None)
            if path in self._paths:
                continue
            row = self.rowCount()
            self.insertRow(row)
            self.setItem(row, 0, QTableWidgetItem(self._label(path, root)))
            self.setItem(row, 1, QTableWidgetItem("Queued"))
            self.setItem(row, 2, QTableWidgetItem(""))
            self._paths.append(path)
            self._roots[path] = root
            added.append(path)
            self.set_status(row, "Queued")
        return added

    @staticmethod
    def _label(path, root):
        """Nome exibido: relativo a raiz quando veio de uma pasta.

        So o basename apagaria a diferenca entre dez "aula.pdf" de unidades
        diferentes na mesma fila.
        """
        if not root:
            return os.path.basename(path)
        return os.path.relpath(path, root)

    def root_for(self, path):
        """Pasta de origem do arquivo, ou None se ele entrou avulso."""
        return self._roots.get(path)

    def set_status(self, row, status):
        item = self.item(row, 1)
        item.setText(status)
        color = STATUS_COLORS.get(status)
        if color is not None:
            item.setForeground(QColor(color))

    def file_paths(self):
        return list(self._paths)
