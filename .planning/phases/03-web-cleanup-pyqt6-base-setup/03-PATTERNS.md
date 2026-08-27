# Phase 3: Web Cleanup & PyQt6 Base Setup - Pattern Map

**Mapped:** 2026-07-03
**Files analyzed:** 5
**Analogs found:** 3 / 3 (main window entry points and dependency config)

Este documento mapeia os padrões de código, arquivos análogos e a estrutura recomendada para a transição do Document Extractor de uma aplicação Flask web para uma aplicação desktop nativa baseada em PyQt6.

## Classificação dos Arquivos

| Arquivo Novo/Modificado/Deletado | Papel (Role) | Fluxo de Dados (Data Flow) | Arquivo Análogo Próximo | Qualidade do Match |
| :--- | :--- | :--- | :--- | :--- |
| [main.py](file:///D:/Programação/Projetos/Programas/Document-Extractor/main.py) | Entry Point / UI Controller | Inicialização do loop de eventos Qt, carregamento de configuração básica e exibição da janela central. | [main.py (EscalaLouvor)](file:///D:/Programação/Projetos/Programas/EscalaLouvor-Dev/main.py)<br>[main.py (Experimentos)](file:///D:/Programação/Projetos/Programas/Sistema-Acompanhamento-Experimentos/main.py) | Role-Match (Alta) |
| [requirements.txt](file:///D:/Programação/Projetos/Programas/Document-Extractor/requirements.txt) | Dependências | Configuração de pacotes de runtime do Python e drivers (remoção de Flask/Werkzeug e adição de PyQt6). | [requirements.txt (Experimentos)](file:///D:/Programação/Projetos/Programas/Sistema-Acompanhamento-Experimentos/requirements.txt) | Exact |
| [app.py](file:///D:/Programação/Projetos/Programas/Document-Extractor/app.py) | Cleanup / Remoção | Arquivo de entrada do servidor web Flask antigo a ser removido. | N/A (Deleção) | N/A |
| `templates/` e `static/` | Cleanup / Remoção | Diretórios de recursos frontend HTML/CSS/JS antigos a serem removidos. | N/A (Deleção) | N/A |
| `uploads/` | Cleanup / Remoção | Cache temporário de uploads antigos a ser removido (o processamento será local/in-place). | N/A (Deleção) | N/A |
| [tests/test_api.py](file:///D:/Programação/Projetos/Programas/Document-Extractor/tests/test_api.py) | Cleanup / Depreciação | Suite de testes legada do Flask que deve ser desabilitada ou limpa. | N/A (Deleção) | N/A |

---

## Atribuições de Padrão (Pattern Assignments)

### 1. Novo Entry Point (`main.py`)

**Análogos:** 
- [main.py (EscalaLouvor)](file:///D:/Programação/Projetos/Programas/EscalaLouvor-Dev/main.py) (para ciclo de inicialização do PyQt6 com folha de estilos base e tratamento de caminhos relativos de ícones).
- [main.py (Experimentos)](file:///D:/Programação/Projetos/Programas/Sistema-Acompanhamento-Experimentos/main.py) (para setup limpo e estruturado).

#### Padrão de Inicialização de Janela PyQt6 Base
```python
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
```

---

### 2. Modificação de Dependências (`requirements.txt`)

**Análogo:** [requirements.txt (Experimentos)](file:///D:/Programação/Projetos/Programas/Sistema-Acompanhamento-Experimentos/requirements.txt)

#### Padrão de Dependências PyQt6
Adicionar `PyQt6` no topo ou seção apropriada e remover explicitamente todas as bibliotecas vinculadas ao Flask/web server.

**Modificação esperada no arquivo:**
```diff
-Flask==3.1.3
-Jinja2==3.1.6
-Werkzeug==3.1.8
-blinker==1.9.0
-itsdangerous==2.2.0
-MarkupSafe==3.0.3
+PyQt6
```

---

## Padrões Compartilhados (Shared Patterns)

### Gerenciamento de Caminhos e Ambiente Nativo
Para garantir a portabilidade no Windows (onde caminhos podem ser referenciados incorretamente se a aplicação for inicializada a partir de outros diretórios de trabalho), o padrão de resolução deve utilizar `os.path.abspath` baseado em `__file__`, semelhante ao que é feito nos motores e no antigo picker de arquivos:

```python
# Padrão de Caminho Absoluto Compartilhado
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
```

---

## Ativos Sem Análogo e Ações de Cleanup

### Suite de Testes Legada (`test_api.py`)
- **Problema**: O arquivo [tests/test_api.py](file:///D:/Programação/Projetos/Programas/Document-Extractor/tests/test_api.py) realiza chamadas à API REST do Flask (`app.test_client()`). Com a deleção de `app.py`, as importações irão falhar imediatamente.
- **Ação**: O arquivo deve ser deletado ou limpo nesta fase. Como a modelagem de testes do PyQt6 é tratada na Fase 7, este arquivo e quaisquer referências aos clientes de teste web devem ser expurgados da pasta de testes para evitar que a execução geral do `pytest` falhe.

### Pastas de Assets Web (`templates/`, `static/`, `uploads/`)
- **Ação**: Deletar permanentemente as pastas.
- **Backup**: Assegurar commits git recentes antes da deleção, garantindo que o histórico do Git permaneça como mecanismo de rollback caso necessário.

---

## Metadados

- **Escopo do Escaneamento de Análogos**: `D:/Programação/Projetos/Programas/*` (especificamente `EscalaLouvor-Dev` e `Sistema-Acompanhamento-Experimentos`).
- **Data de Extração**: 2026-07-03
