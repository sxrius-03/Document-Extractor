import sys
import os
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel, QSplitter,
    QScrollArea,
)
from PyQt6.QtGui import QIcon

from settings_panel import SettingsPanel

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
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

        self.setCentralWidget(self.splitter)

    def _build_left_panel(self):
        self.settings_panel = SettingsPanel()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.settings_panel)
        return scroll

    def _build_right_panel(self):
        # Substituído pela fila de arquivos e stream de logs na Fase 5
        self.right_panel = QWidget()
        layout = QVBoxLayout(self.right_panel)
        placeholder = QLabel("Drop files to start extraction")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(placeholder)
        return self.right_panel

def main():
    app = QApplication(sys.argv)
    # Define o estilo padrão Fusion
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
