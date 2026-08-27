"""Console de log do Document Extractor."""

import html

from PyQt6.QtWidgets import QPlainTextEdit


class LogConsole(QPlainTextEdit):
    """Console read-only. Colore por nivel e segue o fim enquanto o usuario
    nao rolar para cima."""

    COLORS = {
        "info": "#9aa4b2",
        "warn": "#d9a441",
        "error": "#e05252",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(5000)  # limita memoria em documentos longos

    def is_scroll_locked(self):
        """True quando a barra esta no fim — so ai o auto-scroll e desejado."""
        bar = self.verticalScrollBar()
        return bar.value() >= bar.maximum()

    def append_event(self, event):
        if event.get("type") != "log":
            return
        was_locked = self.is_scroll_locked()
        color = self.COLORS.get(event.get("level"), self.COLORS["info"])
        # escape nao e detalhe: nome de arquivo e mensagem de erro do Docling
        # entram aqui, e um "<" solto comeria a linha inteira do log
        message = html.escape(str(event.get("message", "")))
        self.appendHtml(f'<span style="color:{color}">{message}</span>')
        if was_locked:
            bar = self.verticalScrollBar()
            bar.setValue(bar.maximum())
