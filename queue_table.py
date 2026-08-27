"""Fila de documentos do Document Extractor.

Expoe o filtro de formatos suportados e o QTableWidget que aceita drop.
"""

import os

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QAbstractItemView, QTableWidget, QTableWidgetItem

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".pptx"})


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

    def __init__(self, parent=None):
        super().__init__(0, 2, parent)
        self.setHorizontalHeaderLabels(["Arquivo", "Status"])
        self.horizontalHeader().setStretchLastSection(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self._paths = []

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
        return added

    def set_status(self, row, status):
        self.item(row, 1).setText(status)

    def file_paths(self):
        return list(self._paths)
