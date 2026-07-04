import sys
import os
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel
from PyQt6.QtGui import QIcon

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
            
        # Widget Central Provisório (Substituído por Splitter nas próximas fases)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        layout = QVBoxLayout(central_widget)
        
        self.lbl_title = QLabel("Document Extractor - PyQt6 Shell Launcher")
        self.lbl_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(self.lbl_title)
        
        self.lbl_status = QLabel("Base setup completed. UI ready for integration.")
        layout.addWidget(self.lbl_status)

def main():
    app = QApplication(sys.argv)
    # Define o estilo padrão Fusion
    app.setStyle("Fusion")
    
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
