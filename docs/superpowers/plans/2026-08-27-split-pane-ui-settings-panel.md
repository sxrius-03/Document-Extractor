# Split-Pane UI & Settings Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **CONCLUIDO em 27-08-2026.** Plano migrado do GSD, consolidando os dois planos
> da Fase 4 (`04-01-PLAN.md` + `04-02-PLAN.md`) num unico documento — no modelo
> superpowers um plano entrega software funcionando e testavel por conta propria,
> e a fase inteira e essa unidade. Executado antes da adocao do formato, entao os
> ciclos abaixo registram a verificacao que de fato rodou.

**Goal:** Substituir o placeholder da Fase 3 por um `QSplitter` 40/60 com painel de configuracao completo a esquerda, dialogos nativos de selecao de pasta e persistencia automatica no `config.json`.

**Architecture:** O painel de configuracao vive em `settings_panel.py` (raiz, ao lado de `main.py`) expondo `SettingsPanel(QWidget)`; `main.py` cuida so da janela, do `QSplitter` e da composicao dos paineis. Essa separacao mantem `main.py` enxuto para a fila e os logs que chegam no plano seguinte. Um unico slot `_save_config()` le todos os widgets e grava o schema de 7 chaves.

**Tech Stack:** Python 3.12, PyQt6 6.11

**Spec:** `docs/superpowers/specs/2026-08-27-desktop-transition-design.md`

## Global Constraints

- Sem acoplamento com `engines/parser.py` alem de `CONFIG_PATH`, `load_config` e `save_config`.
- Nenhuma thread nova: todo widget e dialogo na thread principal do Qt.
- Sem QSS custom aqui — "Fusion" permanece; estilo e o plano `2026-08-27-design-system-and-styling`.
- Sem botao "Salvar" em lugar nenhum: auto-save e o modelo final (D-2 da spec).
- Sinais so podem ser conectados **depois** da hidratacao inicial dos widgets.

---

### Task 1: Schema canonico de configuracao com merge nao-destrutivo

**Files:**
- Create: `settings_panel.py`

**Interfaces:**
- Consumes: `engines.parser.load_config()`
- Produces: `DEFAULT_CONFIG: dict`, `load_merged_config() -> dict`

- [x] **Step 1: Definir o schema e o merge**

```python
DEFAULT_CONFIG = {
    "device": "auto",
    "md_path": "",
    "img_path": "",
    "num_threads": 1,
    "ocr_enabled": False,
    "tesseract_path": "",
    "ocr_language": "por",
}

def load_merged_config():
    """Le config.json e completa chaves faltantes com DEFAULT_CONFIG."""
    return {**DEFAULT_CONFIG, **load_config()}
```

O `config.json` em disco tinha so 4 chaves. O merge adiciona as tres de OCR
sem tocar no arquivo e sem sobrescrever valor existente.

- [x] **Step 2: Verificar o merge contra o arquivo real**

Run:
```bash
python -c "from settings_panel import load_merged_config; c = load_merged_config(); assert set(c) >= set(['device','md_path','img_path','num_threads','ocr_enabled','tesseract_path','ocr_language']); assert c['device'] == 'gpu'; print(c)"
```
Expected: imprime as 7 chaves, `device` continua `gpu` (default nao venceu)

- [x] **Step 3: Commit**

---

### Task 2: `SettingsPanel` com os tres grupos

**Files:**
- Modify: `settings_panel.py`

**Interfaces:**
- Consumes: `load_merged_config()`
- Produces: `SettingsPanel(QWidget)` com os atributos publicos `md_path_display`, `btn_md_path`, `img_path_display`, `btn_img_path`, `device_group` (`QButtonGroup`, ids 0=auto/1=cpu/2=gpu), `spin_threads`, `chk_ocr`, `tesseract_display`, `btn_tesseract`, `ocr_language`

- [x] **Step 1: Montar os grupos "📁 Paths", "⚙️ Processing" e "🔍 OCR"**

`QVBoxLayout` raiz com tres `QGroupBox` nessa ordem, borda titulada nativa
(sem `QFrame` separador). Displays de path sao `QLineEdit` read-only com botao
"Browse" ao lado. Os tres radios de device ficam lado a lado num `QHBoxLayout`:

```python
self.device_group = QButtonGroup(self)
self.device_group.addButton(self.rb_auto, 0)
self.device_group.addButton(self.rb_cpu, 1)
self.device_group.addButton(self.rb_gpu, 2)
```

- [x] **Step 2: Hidratar os widgets antes de qualquer sinal**

```python
def _apply_config(self, cfg):
    button = self.device_group.button(ID_BY_DEVICE.get(cfg["device"], 0))
    if button is not None:
        button.setChecked(True)
    self.md_path_display.setText(cfg["md_path"])
    ...
```

- [x] **Step 3: Confirmar que nenhum sinal foi conectado ainda**

Run: `grep -c "\.connect(" settings_panel.py`
Expected: `0` (auto-save so entra na Task 4)

- [x] **Step 4: Commit**

---

### Task 3: `QSplitter` 40/60 em `main.py`

**Files:**
- Modify: `main.py`

**Interfaces:**
- Consumes: `SettingsPanel`
- Produces: `MainWindow.splitter`, `MainWindow.settings_panel`, `MainWindow.right_panel` — o painel direito e o ponto de extensao do plano da fila

- [x] **Step 1: Trocar o central widget pelo splitter**

Esquerda: `QScrollArea` com `setWidgetResizable(True)` embrulhando o
`SettingsPanel`. Direita: `QWidget` com `QLabel("Drop files to start extraction")`
centralizado.

- [x] **Step 2: Semear a razao 40/60 explicitamente**

```python
self.splitter.setStretchFactor(0, 2)
self.splitter.setStretchFactor(1, 3)
self.splitter.setSizes([int(self.width() * 0.4), int(self.width() * 0.6)])
```

`setSizes` **depois** dos stretch factors. Sem ele o primeiro layout vem do
`sizeHint` (medido 551/469 = 54/46). `setSizes([2, 3])` proporcional tambem
nao serve — o Qt distribuiu o restante sozinho e entregou 30/70.

- [x] **Step 3: Medir a razao no start e apos resize**

Run: script que instancia a janela, imprime `splitter.sizes()`, redimensiona
para 1400px e imprime de novo.
Expected: `[408, 612]` (40/60) e `[558, 838]` (40/60)

- [x] **Step 4: Confirmar que nenhum painel colapsa**

Run: `moveSplitter` nos dois extremos, imprimir `sizes()`
Expected: minimos `70` / `163`, nunca `0` — `setCollapsible(False)` dos dois lados

- [x] **Step 5: Commit**

---

### Task 4: Dialogos nativos, validacao de path e auto-save

**Files:**
- Modify: `settings_panel.py`

**Interfaces:**
- Consumes: `engines.parser.save_config`, `CONFIG_PATH`
- Produces: `_is_writable_dir(path) -> bool`, `_collect_config() -> dict`, `_save_config()`, `_pick_directory(display_widget)`, `_pick_tesseract()`

- [x] **Step 1: Validar pasta gravavel com uma tentativa unica de escrita**

```python
def _is_writable_dir(path):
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
        pass  # criou mas nao removeu: escrever, que era a pergunta, funciona
    return True
```

Nao usar `os.access(W_OK)` (mente no Windows) nem `tempfile` (retry ate
TMP_MAX travando a GUI) — ver D-3 da spec.

- [x] **Step 2: Medir a validacao nos tres casos, inclusive o protegido**

Run:
```bash
python -u -c "import time
from settings_panel import _is_writable_dir
for p in ['.', './nao_existe', r'C:\Windows\System32\config']:
    t=time.time(); r=_is_writable_dir(p); print(p, r, f'{time.time()-t:.3f}s')"
```
Expected: `True` / `False` / `False`, todos em 0.000s (com `tempfile` a terceira linha nao retornava em 30s)

- [x] **Step 3: Ligar os Browse ao `QFileDialog` na thread principal**

`getExistingDirectory` para as pastas; `getOpenFileName` filtrando `*.exe`
para o Tesseract. Cancelar e no-op. Path invalido dispara `QMessageBox.warning`
e **mantem** o valor anterior.

- [x] **Step 4: Slot unico de auto-save, conectado apos a hidratacao**

```python
def _connect_signals(self):
    self.device_group.buttonClicked.connect(self._save_config)
    self.spin_threads.valueChanged.connect(self._save_config)
    self.chk_ocr.toggled.connect(self._save_config)
    self.ocr_language.textChanged.connect(self._save_config)
    # displays de path sao read-only: quem salva e o proprio seletor,
    # senao cada escolha gravaria duas vezes
```

- [x] **Step 5: Verificar no-op de startup e round-trip das 7 chaves**

Run: script que grava o `mtime` do `config.json`, instancia o painel, confere
que o `mtime` nao mudou, muda cada widget, rele o arquivo e instancia um
painel novo.
Expected: `mtime` inalterado no startup; `device: "cpu"`, `num_threads: 4`,
`ocr_enabled: true`, `ocr_language: "eng"` no disco; `md_path` preservado;
painel novo restaura tudo

- [x] **Step 6: Commit**

---

## Verification Criteria

1. `python main.py` abre 1024x768 sem traceback; fecha com exit code 0.
2. Splitter 40/60 no start e apos resize; nenhum painel colapsavel.
3. Os tres grupos renderizam com todos os controles de GUI-04.
4. Abrir e fechar sem interagir nao reescreve o `config.json`.
5. Round-trip completo das 7 chaves entre GUI e disco.
6. `python -m unittest discover -s tests` → 14 testes, OK.
7. Screenshot conferido via `QWidget.grab()` (Playwright nao se aplica a PyQt6).

## Resultado

Entregue. GUI-01, GUI-03 e GUI-04 fechados.

**Divida deixada:** zero teste automatizado sobre o `SettingsPanel` — toda a
verificacao acima foi script manual. Fechada no plano
`2026-08-27-e2e-and-headless-harness`, Task 1.

Registro original: `docs/superpowers/history/phase-04/`.
