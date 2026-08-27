# Drag-and-Drop Queue & Processing Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **CONCLUIDO em 27-08-2026.** 61 testes verdes. Ver "Desvios" no fim.

**Goal:** Preencher o painel direito com uma fila de arquivos por drag-and-drop, rodar a extracao num processo isolado e transmitir log e progresso para a GUI em tempo real, sem travar o event loop.

**Architecture:** Tres pecas novas, cada uma num arquivo proprio. `queue_table.py` e um `QTableWidget` subclassado que aceita drop de arquivos suportados. `engines/parser.py` ganha um callback opcional `on_event` que `parser_worker` conecta na fila do `multiprocessing`, transformando o protocolo de "um resultado no fim" em mensagens tagueadas ao longo da execucao (D-4 da spec). `pipeline.py` orquestra: spawna o processo, drena a fila com `get_nowait()` num `QTimer` de 100ms e emite sinais Qt — sem `QThread`, sem `join()` bloqueante (D-5).

**Tech Stack:** Python 3.12, PyQt6 6.11, multiprocessing, unittest

**Spec:** `docs/superpowers/specs/2026-08-27-desktop-transition-design.md`

## Global Constraints

- Nenhum objeto Qt cruza a fronteira do `multiprocessing` — nao e picklavel.
- Nunca `join()` nem `queue.get(block=True)` na thread da GUI.
- `queue.Empty` significa "nada novo agora", nunca erro.
- Widget so e tocado na thread principal.
- Testes rodam headless com `QT_QPA_PLATFORM=offscreen`.
- Formatos aceitos: `.pdf`, `.docx`, `.pptx` — em minusculas e maiusculas.

---

### Task 1: Filtro de arquivos suportados

**Files:**
- Create: `queue_table.py`
- Test: `tests/test_queue_table.py`

**Interfaces:**
- Produces: `SUPPORTED_EXTENSIONS: frozenset`, `supported_paths(urls) -> list[str]`

Esta e a costura testavel do drag-and-drop: simular um `QDropEvent` completo e
fragil e testa mais o Qt do que o nosso codigo. A decisao que **e** nossa —
quais URLs viram linhas na fila — sai numa funcao pura.

- [x] **Step 1: Escrever o teste que falha**

```python
# tests/test_queue_table.py
import unittest
from PyQt6.QtCore import QUrl
from queue_table import supported_paths


class TestSupportedPaths(unittest.TestCase):
    def test_keeps_supported_extensions(self):
        urls = [QUrl.fromLocalFile("C:/docs/a.pdf"),
                QUrl.fromLocalFile("C:/docs/b.docx"),
                QUrl.fromLocalFile("C:/docs/c.pptx")]
        self.assertEqual(len(supported_paths(urls)), 3)

    def test_drops_unsupported_extensions(self):
        urls = [QUrl.fromLocalFile("C:/docs/a.pdf"),
                QUrl.fromLocalFile("C:/docs/notes.txt"),
                QUrl.fromLocalFile("C:/docs/img.png")]
        result = supported_paths(urls)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].endswith("a.pdf"))

    def test_extension_match_is_case_insensitive(self):
        urls = [QUrl.fromLocalFile("C:/docs/REPORT.PDF")]
        self.assertEqual(len(supported_paths(urls)), 1)

    def test_ignores_non_local_urls(self):
        urls = [QUrl("https://example.com/a.pdf")]
        self.assertEqual(supported_paths(urls), [])


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar o teste e ver falhar**

Run: `python -m unittest tests.test_queue_table -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'queue_table'`

- [x] **Step 3: Implementar o minimo**

```python
# queue_table.py
import os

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
```

- [x] **Step 4: Rodar o teste e ver passar**

Run: `python -m unittest tests.test_queue_table -v`
Expected: 4 tests, OK

- [x] **Step 5: Commit**

```bash
git add queue_table.py tests/test_queue_table.py
git commit -m "feat(queue): add supported file filter for the drop queue"
```

---

### Task 2: `QTableWidget` que aceita drop

**Files:**
- Modify: `queue_table.py`
- Test: `tests/test_queue_table.py`

**Interfaces:**
- Consumes: `supported_paths`
- Produces: `QueueTable(QTableWidget)` com `files_dropped = pyqtSignal(list)`, `add_files(paths)`, `set_status(row, status)`, `file_paths() -> list[str]`

- [x] **Step 1: Escrever o teste que falha**

```python
# acrescentar a tests/test_queue_table.py
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from queue_table import QueueTable

_app = QApplication.instance() or QApplication([])


class TestQueueTable(unittest.TestCase):
    def setUp(self):
        self.table = QueueTable()

    def test_add_files_creates_one_row_each(self):
        self.table.add_files(["C:/docs/a.pdf", "C:/docs/b.docx"])
        self.assertEqual(self.table.rowCount(), 2)

    def test_new_rows_start_queued(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.item(0, 1).text(), "Queued")

    def test_first_column_shows_basename_not_full_path(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.item(0, 0).text(), "a.pdf")

    def test_file_paths_returns_full_paths(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.file_paths(), ["C:/docs/a.pdf"])

    def test_duplicates_are_ignored(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.table.rowCount(), 1)

    def test_set_status_updates_the_row(self):
        self.table.add_files(["C:/docs/a.pdf"])
        self.table.set_status(0, "Done")
        self.assertEqual(self.table.item(0, 1).text(), "Done")

    def test_accepts_drops(self):
        self.assertTrue(self.table.acceptDrops())
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_queue_table -v`
Expected: FAIL com `ImportError: cannot import name 'QueueTable'`

- [x] **Step 3: Implementar**

```python
# acrescentar a queue_table.py
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QTableWidget, QTableWidgetItem, QAbstractItemView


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
```

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_queue_table -v`
Expected: 11 tests, OK

- [x] **Step 5: Commit**

```bash
git add queue_table.py tests/test_queue_table.py
git commit -m "feat(queue): drag-and-drop QTableWidget with status column"
```

---

### Task 3: Protocolo de eventos no worker

**Files:**
- Modify: `engines/parser.py:210` (`parse_document`), `engines/parser.py:440` (`parser_worker`)
- Test: `tests/test_parser_events.py`

**Interfaces:**
- Consumes: nada novo
- Produces: `parse_document(file_path, on_event=None)`; `parser_worker(file_path, queue)` passando a emitir `{"type": "log"|"progress"|"result", ...}`

Hoje `parser_worker` poe **um** dict no fim. GUI-05 exige stream. O menor
caminho e um callback opcional: quem nao passa `on_event` nao muda de
comportamento, e os testes existentes continuam valendo.

- [x] **Step 1: Escrever o teste que falha**

```python
# tests/test_parser_events.py
import unittest
from unittest.mock import patch
from multiprocessing import Queue

from engines import parser


class TestParserEvents(unittest.TestCase):
    def test_parse_document_without_callback_keeps_old_contract(self):
        with patch.object(parser, "check_docling", return_value=False):
            res = parser.parse_document("C:/docs/a.pdf")
        self.assertIn("success", res)

    def test_parse_document_emits_start_log_when_callback_given(self):
        events = []
        with patch.object(parser, "check_docling", return_value=False):
            parser.parse_document("C:/docs/a.pdf", on_event=events.append)
        self.assertTrue(any(e["type"] == "log" for e in events))

    def test_worker_puts_tagged_result_on_queue(self):
        q = Queue()
        with patch.object(parser, "check_docling", return_value=False):
            parser.parser_worker("C:/docs/a.pdf", q)
        seen = []
        while not q.empty():
            seen.append(q.get_nowait())
        self.assertTrue(all("type" in m for m in seen))
        self.assertEqual(seen[-1]["type"], "result")

    def test_worker_crash_still_emits_a_result(self):
        q = Queue()
        with patch.object(parser, "parse_document", side_effect=RuntimeError("boom")):
            parser.parser_worker("C:/docs/a.pdf", q)
        seen = []
        while not q.empty():
            seen.append(q.get_nowait())
        self.assertEqual(seen[-1]["type"], "result")
        self.assertFalse(seen[-1]["success"])
        self.assertIn("boom", seen[-1]["error"])


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_parser_events -v`
Expected: FAIL — `parse_document() got an unexpected keyword argument 'on_event'`

- [x] **Step 3: Implementar o callback e o protocolo**

Assinatura de `parse_document` (linha 210):

```python
def parse_document(file_path, on_event=None):
    def emit(**event):
        if on_event is not None:
            on_event(event)

    emit(type="log", level="info", message=f"Iniciando {os.path.basename(file_path)}")
    ...
```

No loop de chunks (linha 358), emitir progresso real por chunk:

```python
for start in range(1, total_pages + 1, chunk_size):
    end = min(start + chunk_size - 1, total_pages)
    emit(type="progress", current=end, total=total_pages)
    emit(type="log", level="info", message=f"Paginas {start}-{end} de {total_pages}")
    chunk_res = converter.convert(file_path, page_range=(start, end))
```

Cada `warnings_list.append(...)` existente ganha ao lado:

```python
emit(type="log", level="warn", message=warning)
```

`parser_worker` (linha 440) vira:

```python
def parser_worker(file_path, queue):
    """Roda a extracao e transmite log, progresso e resultado pela fila."""
    try:
        res = parse_document(file_path, on_event=queue.put)
    except Exception as e:
        res = {"success": False, "error": f"Worker crashed: {str(e)}",
               "device_used": "unknown"}
    queue.put({"type": "result", **res})
```

`queue.put` serve direto de `on_event`: os eventos ja sao dicts de primitivos,
picklaveis. `{"type": "result"}` e o unico terminador.

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_parser_events -v`
Expected: 4 tests, OK

- [x] **Step 5: Rodar a suite inteira — o contrato antigo nao pode quebrar**

Run: `python -m unittest discover -s tests`
Expected: todos os testes anteriores continuam passando (`on_event` e opcional)

- [x] **Step 6: Commit**

```bash
git add engines/parser.py tests/test_parser_events.py
git commit -m "feat(parser): stream tagged log/progress events from the worker"
```

---

### Task 4: Console de log com cor por nivel e scroll-lock

**Files:**
- Create: `log_console.py`
- Test: `tests/test_log_console.py`

**Interfaces:**
- Produces: `LogConsole(QPlainTextEdit)` com `append_event(event)`, `is_scroll_locked() -> bool`

- [x] **Step 1: Escrever o teste que falha**

```python
# tests/test_log_console.py
import os
import unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from log_console import LogConsole

_app = QApplication.instance() or QApplication([])


class TestLogConsole(unittest.TestCase):
    def setUp(self):
        self.console = LogConsole()

    def test_is_read_only(self):
        self.assertTrue(self.console.isReadOnly())

    def test_append_event_writes_the_message(self):
        self.console.append_event({"type": "log", "level": "info", "message": "ola"})
        self.assertIn("ola", self.console.toPlainText())

    def test_error_level_uses_the_error_color(self):
        self.console.append_event({"type": "log", "level": "error", "message": "falhou"})
        self.assertIn(LogConsole.COLORS["error"], self.console.toHtml())

    def test_non_log_events_are_ignored(self):
        self.console.append_event({"type": "progress", "current": 1, "total": 10})
        self.assertEqual(self.console.toPlainText(), "")

    def test_unknown_level_falls_back_to_info(self):
        self.console.append_event({"type": "log", "level": "bizarro", "message": "x"})
        self.assertIn(LogConsole.COLORS["info"], self.console.toHtml())

    def test_scroll_locked_while_at_the_bottom(self):
        self.assertTrue(self.console.is_scroll_locked())


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_log_console -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'log_console'`

- [x] **Step 3: Implementar**

```python
# log_console.py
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
        message = html.escape(str(event.get("message", "")))
        self.appendHtml(f'<span style="color:{color}">{message}</span>')
        if was_locked:
            bar = self.verticalScrollBar()
            bar.setValue(bar.maximum())
```

`html.escape` nao e detalhe: o nome do arquivo e a mensagem de erro do Docling
entram aqui e um `<` solto comeria a linha inteira do log.

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_log_console -v`
Expected: 6 tests, OK

- [x] **Step 5: Commit**

```bash
git add log_console.py tests/test_log_console.py
git commit -m "feat(logs): read-only console with level colors and scroll lock"
```

---

### Task 5: Orquestrador do processo isolado

**Files:**
- Create: `pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `engines.parser.parser_worker`
- Produces: `ExtractionRunner(QObject)` com sinais `event_received = pyqtSignal(dict)`, `finished = pyqtSignal(dict)`, e metodos `start(file_path)`, `cancel()`, `is_running() -> bool`

- [x] **Step 1: Escrever o teste que falha**

O teste nao sobe Docling: injeta um worker falso. O que se testa e a
drenagem da fila e o roteamento dos sinais, que e o codigo novo.

```python
# tests/test_pipeline.py
import os
import unittest
from multiprocessing import Queue
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from pipeline import ExtractionRunner

_app = QApplication.instance() or QApplication([])


class TestExtractionRunner(unittest.TestCase):
    def setUp(self):
        self.runner = ExtractionRunner()
        self.events = []
        self.done = []
        self.runner.event_received.connect(self.events.append)
        self.runner.finished.connect(self.done.append)

    def test_drain_routes_log_events(self):
        q = Queue()
        q.put({"type": "log", "level": "info", "message": "oi"})
        self.runner._queue = q
        self.runner._drain()
        self.assertEqual(len(self.events), 1)

    def test_drain_on_empty_queue_is_a_no_op(self):
        self.runner._queue = Queue()
        self.runner._drain()          # nao pode levantar queue.Empty
        self.assertEqual(self.events, [])

    def test_result_event_emits_finished(self):
        q = Queue()
        q.put({"type": "result", "success": True, "text": "# doc"})
        self.runner._queue = q
        self.runner._drain()
        self.assertEqual(len(self.done), 1)
        self.assertTrue(self.done[0]["success"])

    def test_runner_stops_after_result(self):
        q = Queue()
        q.put({"type": "result", "success": True})
        self.runner._queue = q
        self.runner._drain()
        self.assertFalse(self.runner.is_running())

    def test_cancel_without_a_process_is_safe(self):
        self.runner.cancel()
        self.assertFalse(self.runner.is_running())


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_pipeline -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'pipeline'`

- [x] **Step 3: Implementar**

```python
# pipeline.py
import queue as queue_mod
from multiprocessing import Process, Queue

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from engines.parser import parser_worker

POLL_INTERVAL_MS = 100


class ExtractionRunner(QObject):
    """Roda a extracao num processo isolado e drena a fila sem bloquear a GUI.

    Sem QThread de proposito: um QTimer na thread principal lendo get_nowait()
    entrega o mesmo resultado, nao toca widget fora da thread certa e nao tem
    join() para travar o event loop.
    """

    event_received = pyqtSignal(dict)
    finished = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._process = None
        self._queue = None
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._drain)

    def is_running(self):
        return self._process is not None and self._process.is_alive()

    def start(self, file_path):
        if self.is_running():
            raise RuntimeError("Ja existe uma extracao em andamento")
        self._queue = Queue()
        self._process = Process(target=parser_worker,
                                args=(file_path, self._queue), daemon=True)
        self._process.start()
        self._timer.start()

    def cancel(self):
        """Mata o processo e libera a VRAM. Seguro se nada estiver rodando."""
        self._timer.stop()
        if self._process is not None and self._process.is_alive():
            self._process.terminate()
        self._process = None
        self._queue = None

    def _drain(self):
        """Esvazia o que chegou. Fila vazia e o caso normal, nao erro."""
        if self._queue is None:
            return
        while True:
            try:
                event = self._queue.get_nowait()
            except queue_mod.Empty:
                return
            if event.get("type") == "result":
                self._timer.stop()
                self._process = None
                self.finished.emit(event)
                return
            self.event_received.emit(event)
```

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_pipeline -v`
Expected: 5 tests, OK

- [x] **Step 5: Commit**

```bash
git add pipeline.py tests/test_pipeline.py
git commit -m "feat(pipeline): isolated worker process drained by a QTimer"
```

---

### Task 6: Montar a fila, o console e o progresso no painel direito

**Files:**
- Modify: `main.py`
- Test: `tests/test_main_window.py`

**Interfaces:**
- Consumes: `QueueTable`, `LogConsole`, `ExtractionRunner`
- Produces: `MainWindow.queue_table`, `MainWindow.log_console`, `MainWindow.progress_bar`, `MainWindow.runner`

- [x] **Step 1: Escrever o teste que falha**

```python
# tests/test_main_window.py
import os
import unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from main import MainWindow

_app = QApplication.instance() or QApplication([])


class TestMainWindow(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()

    def test_right_panel_holds_queue_console_and_progress(self):
        self.assertIsNotNone(self.window.queue_table)
        self.assertIsNotNone(self.window.log_console)
        self.assertIsNotNone(self.window.progress_bar)

    def test_placeholder_label_is_gone(self):
        self.assertNotIn("Drop files to start extraction",
                         self.window.right_panel.findChildren(type(self.window.log_console)).__str__())

    def test_log_events_reach_the_console(self):
        self.window.runner.event_received.emit(
            {"type": "log", "level": "info", "message": "chegou"})
        self.assertIn("chegou", self.window.log_console.toPlainText())

    def test_progress_events_move_the_bar(self):
        self.window.runner.event_received.emit(
            {"type": "progress", "current": 20, "total": 40})
        self.assertEqual(self.window.progress_bar.value(), 50)

    def test_dropping_files_marks_them_queued(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Queued")


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_main_window -v`
Expected: FAIL com `AttributeError: 'MainWindow' object has no attribute 'queue_table'`

- [x] **Step 3: Implementar**

Substituir `MainWindow._build_right_panel` (o `QLabel` placeholder da Fase 4):

```python
    def _build_right_panel(self):
        self.right_panel = QWidget()
        layout = QVBoxLayout(self.right_panel)

        self.queue_table = QueueTable()
        self.log_console = LogConsole()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)

        layout.addWidget(self.queue_table, 2)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.log_console, 3)

        self.runner = ExtractionRunner(self)
        self.runner.event_received.connect(self._on_event)
        self.runner.finished.connect(self._on_finished)
        return self.right_panel

    def _on_event(self, event):
        if event["type"] == "progress" and event["total"]:
            self.progress_bar.setValue(
                int(event["current"] / event["total"] * 100))
        else:
            self.log_console.append_event(event)

    def _on_finished(self, result):
        level = "info" if result.get("success") else "error"
        message = ("Extracao concluida" if result.get("success")
                   else result.get("error", "Falhou"))
        self.log_console.append_event(
            {"type": "log", "level": level, "message": message})
```

Imports novos no topo de `main.py`:

```python
from PyQt6.QtWidgets import QProgressBar
from queue_table import QueueTable
from log_console import LogConsole
from pipeline import ExtractionRunner
```

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_main_window -v`
Expected: 5 tests, OK

- [x] **Step 5: Rodar a suite inteira**

Run: `python -m unittest discover -s tests`
Expected: tudo verde, incluindo os 14 testes que ja existiam

- [x] **Step 6: Conferir a janela de verdade**

Run: `python main.py`, arrastar dois PDFs para a tabela
Expected: duas linhas "Queued"; arrastar um `.txt` nao cria linha

- [x] **Step 7: Commit**

```bash
git add main.py tests/test_main_window.py
git commit -m "feat(ui): wire queue, log console and progress into the right panel"
```

---

## Verification Criteria

1. Arrastar `.pdf`/`.docx`/`.pptx` cria linhas "Queued"; `.txt`/`.png` sao ignorados.
2. Durante a extracao a janela continua arrastavel e clicavel (event loop vivo).
3. O console recebe linhas ao longo do processamento, nao so no fim.
4. A barra de progresso avanca por chunk em PDF com mais de 20 paginas.
5. `cancel()` mata o processo e a VRAM e liberada.
6. `python -m unittest discover -s tests` → tudo verde, headless.
7. Screenshot do painel direito povoado, via `QWidget.grab()`.

## Must Haves

1. Fila drag-and-drop em `QTableWidget` com coluna de status. (GUI-02)
2. Extracao em `multiprocessing.Process` isolado, GUI responsiva. (CORE-10)
3. Log em tempo real, read-only, colorido por nivel, com scroll-lock. (GUI-05)
4. Zero `join()` ou `get(block=True)` na thread da GUI.
5. `queue.Empty` tratado como "nada novo", nunca como erro.

---

## Desvios da execucao

**1. `QPlainTextEdit` nao tem `toHtml()`.** O teste de cor do console chamava
`console.toHtml()`, que so existe em `QTextEdit`. Corrigido para
`console.document().toHtml()` — o `QPlainTextEdit` fica, que e o que GUI-05
pede e o que aguenta log longo via `maximumBlockCount`.

**2. `QProgressBar` nasce em -1, nao em 0.** O teste de `total=0` assertava
contra um valor que o widget nunca recebeu. `setValue(0)` explicito no
`_build_right_panel` deixa a barra deterministica.

**3. Task 7 nao estava no plano: nada disparava o runner.** As Tasks 1-6
entregavam fila, worker, console e fiacao — mas sem nenhum gatilho, entao
CORE-10 nao se demonstrava e a feature ficava inerte. Acrescentado
`btn_process` + `process_queue()` + `_start_next()`, com avanco automatico da
fila e a regra de que um arquivo que falha nao interrompe os seguintes.

**4. Reescrito `test_placeholder_label_is_gone`.** No plano ele fazia
`findChildren(...).__str__()`, que passaria com qualquer coisa. Agora le
`lbl.text()` de cada `QLabel` do painel.

## Evidencia

- 61 testes, `OK`, headless.
- Testes provados quebrando o codigo de proposito: remover `_start_next()` do
  `_on_finished` derruba 2 testes; restaurado, verdes.
- `QDropEvent` real: `.txt` e `.png` filtrados, `.pdf`/`.pptx`/`.docx` aceitos.
- Screenshot conferido: fila avancando Done -> Failed -> Running, log colorido
  por nivel, `<parcial>` escapado como texto literal.

## Pendente

`ExtractionRunner.cancel()` existe e tem teste, mas nao ha botao de cancelar na
UI. Fica para o plano de styling ou um plano proprio, se o Eduardo quiser.
