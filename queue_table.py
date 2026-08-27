"""Fila de documentos do Document Extractor.

Expoe o filtro de formatos suportados e o QTableWidget que aceita drop.
"""

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem,
)

from theme import TOKENS

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".pptx"})

# Estado antes de estetica: a cor responde "o que terminou e o que quebrou"
# sem obrigar a ler. Sem verde de comemoracao — concluir e o esperado.
STATUS_COLORS = {
    "Queued": TOKENS["color_ink_muted"],
    "Running": TOKENS["color_accent"],
    "Done": TOKENS["color_ink"],
    "Failed": TOKENS["color_log_error"],
    "Canceled": TOKENS["color_log_warn"],
}


def supported_paths(urls):
    """Filtra QUrls, devolvendo so caminhos locais de formato suportado."""
    paths = []
    for url in urls:
        if not url.isLocalFile():
            continue
        path = url.toLocalFile()
        if os.path.splitext(path)[1].lower() in SUPPORTED_EXTENSIONS:
            paths.append(path)
    return paths


class QueueTable(QTableWidget):
    """Fila de documentos. Aceita drop de arquivos suportados."""

    files_dropped = pyqtSignal(list)

    # o vazio ensina a interface: diz a acao e os formatos aceitos
    EMPTY_MESSAGE = "Arraste PDF, DOCX ou PPTX aqui"

    def __init__(self, parent=None):
        super().__init__(0, 2, parent)
        self.setHorizontalHeaderLabels(["Arquivo", "Status"])
        for col in (0, 1):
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
        self._paths = []

    # ------------------------------------------------------------ empty state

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
        paths = supported_paths(event.mimeData().urls())
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        added = self.add_files(paths)
        if added:
            self.files_dropped.emit(added)

    # ------------------------------------------------------------------- api

    def add_files(self, paths):
        """Acrescenta caminhos ainda ausentes. Devolve os que entraram."""
        added = []
        for path in paths:
            if path in self._paths:
                continue
            row = self.rowCount()
            self.insertRow(row)
            self.setItem(row, 0, QTableWidgetItem(os.path.basename(path)))
            self.setItem(row, 1, QTableWidgetItem("Queued"))
            self._paths.append(path)
            added.append(path)
            self.set_status(row, "Queued")
        return added

    def set_status(self, row, status):
        item = self.item(row, 1)
        item.setText(status)
        color = STATUS_COLORS.get(status)
        if color is not None:
            item.setForeground(QColor(color))

    def file_paths(self):
        return list(self._paths)
