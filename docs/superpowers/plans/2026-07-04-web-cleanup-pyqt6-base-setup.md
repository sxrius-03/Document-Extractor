# Web Cleanup & PyQt6 Base Setup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **CONCLUIDO em 04-07-2026.** Plano migrado do GSD (`.planning/phases/03-web-cleanup-pyqt6-base-setup/03-01-PLAN.md`).
> Executado antes da adocao do formato superpowers, entao os ciclos TDD abaixo
> descrevem a verificacao que **de fato** foi rodada, nao um roteiro teste-primeiro
> reconstruido depois. Preservado como registro do que mudou e por que.

**Goal:** Remover o servidor Flask, rotas, templates e estaticos, limpar as dependencias web e estabelecer um entry point desktop unico com uma janela PyQt6 base.

**Architecture:** `main.py` inicializa um event loop PyQt6 padrao com um `QMainWindow` estilizado com "Fusion". Os helpers de escrita de configuracao (`save_config`) saem de `app.py` para `engines/parser.py`, desacoplando gestao de config dos entry points. Pacotes de servidor web, pastas estaticas, templates HTML e testes de API legados sao removidos.

**Tech Stack:** Python 3.12, PyQt6, unittest

**Spec:** `docs/superpowers/specs/2026-08-27-desktop-transition-design.md`

## Global Constraints

- Entry point unico: `python main.py`.
- Estilo Qt: `app.setStyle("Fusion")`.
- Path resolution suporta binario congelado (`sys.frozen`), para PyInstaller.
- Processamento pesado permanece isolavel em `multiprocessing.Process` (nao usado nesta fase, mas a base nao pode impedir).
- `requirements.txt` precisa continuar totalmente satisfeito, incluindo PyQt6.

---

### Task 1: Migrar `save_config` e atualizar os testes

**Files:**
- Modify: `engines/parser.py`
- Modify: `tests/test_config.py`
- Modify: `requirements.txt`

**Interfaces:**
- Consumes: schema do `config.json`
- Produces: `save_config(config_data) -> bool` em `engines/parser.py`

- [x] **Step 1: Mover `save_config` de `app.py` para `engines/parser.py`**

Colar logo abaixo de `load_config`, mantendo o contrato de retorno booleano:

```python
def save_config(config_data):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config_data, f, indent=2)
        return True
    except Exception:
        return False
```

- [x] **Step 2: Repontar os imports do teste**

Em `tests/test_config.py`, trocar `from app import save_config` por
`from engines.parser import save_config`. Remover o patcher de
`app.CONFIG_PATH` do setup/teardown — `engines.parser.CONFIG_PATH` cobre
ambas as funcoes agora que elas vivem no mesmo modulo.

- [x] **Step 3: Rodar os testes de config**

Run: `python -m unittest tests.test_config -v`
Expected: PASS, exit code 0, sem `ModuleNotFoundError: app`

- [x] **Step 4: Adicionar PyQt6 ao `requirements.txt`**

- [x] **Step 5: Commit**

```bash
git add engines/parser.py tests/test_config.py requirements.txt
git commit -m "feat(config): migrate save_config to engines/parser and update tests"
```

---

### Task 2: Remover os arquivos, pastas e testes do servidor web

**Files:**
- Delete: `app.py`, `tests/test_api.py`, `tests/test_gui_process.py`
- Delete: `templates/`, `static/`, `uploads/`
- Modify: `requirements.txt`

**Interfaces:**
- Produces: nada (remocao de superficie web morta)

- [x] **Step 1: Apagar entry point e testes web**

```bash
git rm app.py tests/test_api.py tests/test_gui_process.py
git rm -r templates static uploads
```

- [x] **Step 2: Remover as dependencias Flask do `requirements.txt`**

Linhas removidas: `Flask==3.1.3`, `Jinja2==3.1.6`, `Werkzeug==3.1.8`,
`itsdangerous==2.2.0`, `MarkupSafe==3.0.3`.

- [x] **Step 3: Rodar a suite inteira para pegar import quebrado**

Run: `python -m unittest discover -s tests`
Expected: PASS, sem erro de import vindo dos modulos apagados

- [x] **Step 4: Commit**

```bash
git add -A
git commit -m "chore(03-01): delete legacy static/ and templates/ web assets"
```

---

### Task 3: Criar a janela base PyQt6

**Files:**
- Create: `main.py`

**Interfaces:**
- Produces: `MainWindow(QMainWindow)` e `main()` — consumidos pelo plano `2026-08-27-split-pane-ui-settings-panel`

- [x] **Step 1: Escrever `main.py`**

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

        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))

        icon_path = os.path.join(base_path, "icone.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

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
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
```

- [x] **Step 2: Rodar e conferir a janela nativa**

Run: `python main.py`
Expected: janela 1024x768 com os dois labels; fecha com exit code 0

- [x] **Step 3: Rodar a suite para garantir que nada regrediu**

Run: `python -m unittest discover -s tests`
Expected: PASS

- [x] **Step 4: Commit**

```bash
git add main.py
git commit -m "feat(03-01): web cleanup and PyQt6 base setup"
```

---

## Verification Criteria

1. `Test-Path app.py`, `templates`, `static`, `uploads` → `False` em todos.
2. `python main.py` sobe a GUI nativa e fecha limpo.
3. `Select-String -Path requirements.txt -Pattern "Flask","Werkzeug","Jinja2"` → sem match.
4. `python -m unittest discover -s tests` → 0 falhas, sem erro de resolucao de modulo.

## Resultado

Entregue. `run.bat` continuava apontando para o `app.py` deletado e foi
corrigido em commit separado (`318d7bb`) — o plano nao previa esse arquivo.

Registro original: `docs/superpowers/history/phase-03/03-01-SUMMARY.md`.
