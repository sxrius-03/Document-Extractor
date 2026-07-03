# Feature Research

**Domain:** Desktop transition (PyQt6 refactoring)
**Researched:** 2026-07-03
**Confidence:** HIGH

## Feature Landscape

### Table Stakes (Users Expect These)

Features users assume exist. Missing these = product feels incomplete.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Drag-and-Drop Batch File Queue** | Users expect to drag documents (PDF, DOCX, PPTX) directly from Windows Explorer into the UI. | MEDIUM | Subclass `QTableWidget` or `QListWidget`. Enable drops (`setAcceptDrops(True)`), override `dragEnterEvent` and `dropEvent`, parse `QMimeData` URLs to filter extensions. |
| **Real-Time Log Console Widget** | Docling layout parsing and PyTorch execution are slow. Users need immediate visual logging feedback. | MEDIUM | Implement a read-only `QPlainTextEdit` styled as a terminal. Use `QThread` to read from an IPC queue and stream logs. |
| **Dynamic Progress Bars & Statuses** | Users need to monitor both individual file conversion progress and aggregate batch conversion progress. | MEDIUM | Embed `QProgressBar` cell widgets in the queue table for active files. Keep a global progress bar for overall batch status. |
| **Configuration Setting Panels** | Setting the output paths and CPU/GPU preferences should be done in a GUI rather than manually editing text files. | LOW | Implement `QFormLayout` inside a `QScrollArea`. Use native `QFileDialog.getExistingDirectory()` for path fields. |

### Differentiators (Competitive Advantage)

Features that set the product apart. Not required, but valuable.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Multiprocessing Out-of-Process Isolation** | Prevents C-level PyTorch segfaults or CUDA OOM issues from freezing or crashing the GUI event loop. | HIGH | Execute heavy Docling processes via Python `multiprocessing.Process` controlled by a queue-reading monitor `QThread`. |
| **Dynamic Hardware Diagnoser Feedback** | Instantly probes CUDA, reports GPU models, and shows dynamic guides and copy-paste pip commands if CUDA is inactive. | MEDIUM | Expose `get_hardware_status()` outputs directly in the UI. Render dynamic status badges and inline troubleshooting panels. |
| **Granular OCR Configurator** | Lets users change Tesseract path, toggle image OCR, and select extraction language in the GUI without altering config files. | LOW | Add toggle checkboxes, language dropdowns, and file path pickers to the configuration panel, synced to `config.json`. |

### Anti-Features (Commonly Requested, Often Problematic)

Features that seem good but create problems.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| **Parallel Batch Execution** | Users want to run multiple Docling extractions concurrently to speed up the process. | Will easily crash system with PyTorch CUDA Out-Of-Memory (OOM) errors, since Docling models use high VRAM/RAM. | Implement a strictly sequential queue (concurrency limit = 1 or 2 max) that processes documents one-by-one safely. |
| **Direct Text Input for Paths** | Faster direct keyboard input for setting folders. | Prone to typos, path syntax errors, and write permission locks. | Keep text fields read-only and force selection via native `QFileDialog` with atomic write-probes. |

---

## Feature Dependencies

```
[Drag-and-Drop Queue] ──adds files to──> [Batch Queue Manager]
                                                 │
                                                 ▼
[Config Panel Settings] ───────────────> [Isolated Worker Process]
                                                 │
                                                 ▼
                                         [IPC Message Queue]
                                                 │
                                         ┌───────┴───────┐
                                         ▼               ▼
                              [Real-Time Console] [Individual Progress]
```

### Dependency Notes

- **Drag-and-Drop Queue adds files to Batch Queue Manager:** Dropped files must populate the queue model so the app can track overall state and sizes.
- **Config Panel Settings configure the Isolated Worker Process:** Device configurations (CPU/GPU), threads, output paths, and OCR parameters must be loaded before spawning the subprocess.
- **Isolated Worker Process writes to IPC Message Queue:** Subprocess-isolated Docling conversion runs in a different memory space; progress and logs must be piped back to the main thread through a `multiprocessing.Queue` or pipe.
- **Real-Time Console and Individual Progress read from IPC Message Queue:** The GUI thread reads from the queue asynchronously and updates both the console widget and corresponding progress bars.
- **Parallel Document Jobs conflict with Isolated Worker Process:** Spawning multiple Docling tasks concurrently triggers PyTorch VRAM overflows, violating memory safety constraints. Sequential execution is enforced.

---

## MVP Definition

### Launch With (v1)

Minimum viable product — what's needed to validate the desktop conversion.

- [ ] **Drag-and-Drop Queue Table (GUI-02)** — Drop `.pdf`, `.docx`, and `.pptx` files, and manage their queued states.
- [ ] **Sequential Batch Queue Manager (CORE-04)** — Run Docling tasks one-by-one in isolated subprocesses to avoid OOM crashes.
- [ ] **QFileDialog selectors (GUI-03)** — Clean, native Windows folder selection for `md_path` and `img_path`.
- [ ] **Real-time Console Log Widget (GUI-05)** — Performance-optimized `QPlainTextEdit` displaying stdout and warnings.
- [ ] **Basic Config Panel (GUI-01)** — Select hardware device (Auto/CPU/GPU) and set thread count.

### Add After Validation (v1.x)

Features to add once core desktop UI is stable.

- [ ] **Dynamic Hardware Diagnoser Dashboard (GUI-04)** — Real-time CUDA status indicators and direct CLI fix recommendations in settings.
- [ ] **OCR Configurator Panel (GUI-04)** — Tesseract executables path input, language select, and EasyOCR toggles.
- [ ] **Individual & Global Progress Bars (GUI-05)** — Dynamically updating queue cell progress bars and batch completion bar.

### Future Consideration (v2+)

Features to defer until product-market fit and core stability are established.

- [ ] **Advanced Extraction Settings (v2)** — Crop resolution DPI sliders, image export formats (JPEG vs PNG), table detection toggles.
- [ ] **Persisted Queue History (v2)** — Save past batch outputs, processing logs, and execution times to a local SQLite database.

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| **Drag-and-Drop Queue Table** | HIGH | MEDIUM | P1 |
| **Isolated Subprocess Worker** | HIGH | HIGH | P1 |
| **Real-time Console Log Widget** | HIGH | MEDIUM | P1 |
| **Basic Config Panel** | HIGH | LOW | P1 |
| **Dynamic Hardware Diagnoser** | MEDIUM | MEDIUM | P2 |
| **OCR Configurator Panel** | MEDIUM | LOW | P2 |
| **Individual & Global Progress Bars** | MEDIUM | MEDIUM | P2 |
| **Advanced Extraction Settings (DPI/JPG)** | LOW | MEDIUM | P3 |
| **Persisted Queue History** | LOW | HIGH | P3 |

**Priority key:**
- P1: Must have for launch
- P2: Should have, add when possible
- P3: Nice to have, future consideration

---

## Competitor Feature Analysis

| Feature | Adobe Acrobat Pro | Standard Docling CLI | Our PyQt6 Approach |
|---------|-------------------|----------------------|--------------------|
| **Batch Queue GUI** | Yes (in paid version) | No (requires custom bash looping script) | Yes, built-in drag-and-drop queue table |
| **Real-time Logs** | No (shows modal loader dialog) | Yes (standard stdout in terminal) | Yes, dedicated scrolling log console widget with level styling |
| **GPU / CPU Control** | No (mostly CPU/Cloud based) | Yes (via environment variables/code) | Yes, dynamic GUI combobox + PyTorch diagnostic warnings |
| **Isolated Out-of-Process Runner** | Yes (standard sandbox) | No (runs in main CLI process) | Yes, multiprocessing subprocess protecting the GUI against memory crashes |
| **Folder Selection & Write Check** | Yes (explorer window) | No (manual command line strings) | Yes, QFileDialog with instant write/delete tests |

---

## Technical Implementation Reference

### 1. Drag-and-Drop Batch Queue (QTableWidget)

```python
from PyQt6.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView
from PyQt6.QtCore import Qt, QUrl

class DocumentQueueTable(QTableWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(5)
        self.setHorizontalHeaderLabels(["File Name", "Size", "Status", "Progress", "Actions"])
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setAcceptDrops(True)
        
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            
    def dragMoveEvent(self, event):
        event.acceptProposedAction()
        
    def dropEvent(self, event):
        for url in event.mimeData().urls():
            file_path = url.toLocalFile()
            if file_path.lower().endswith(('.pdf', '.docx', '.pptx')):
                self.add_file_to_queue(file_path)

    def add_file_to_queue(self, file_path):
        # Implementation for adding file information and row elements
        pass
```

### 2. Isolated Worker Subprocess & QThread Monitor

```python
import multiprocessing
from PyQt6.QtCore import QThread, pyqtSignal

def worker_wrapper(file_path, config, ipc_queue):
    # Runs inside a subprocess to guarantee main GUI process safety
    try:
        from engines.parser import parse_document
        
        # Inject standard output redirection if necessary or pass queue
        # For simplicity, parse_document is called:
        result = parse_document(file_path)
        ipc_queue.put({"type": "result", "success": True, "data": result})
    except Exception as e:
        ipc_queue.put({"type": "result", "success": False, "error": str(e)})

class ConversionMonitorThread(QThread):
    progress_signal = pyqtSignal(int, str)
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, dict)

    def __init__(self, file_path, config):
        super().__init__()
        self.file_path = file_path
        self.config = config
        self.ipc_queue = multiprocessing.Queue()
        self.process = None
        self._is_cancelled = False

    def run(self):
        self.process = multiprocessing.Process(
            target=worker_wrapper, 
            args=(self.file_path, self.config, self.ipc_queue)
        )
        self.process.start()

        while self.process.is_alive():
            if self._is_cancelled:
                self.process.terminate()
                self.process.join()
                self.finished_signal.emit(False, {"error": "Cancelled by user"})
                return
            
            try:
                msg = self.ipc_queue.get(timeout=0.1)
                if msg["type"] == "progress":
                    self.progress_signal.emit(msg["value"], msg["message"])
                elif msg["type"] == "log":
                    self.log_signal.emit(msg["text"])
                elif msg["type"] == "result":
                    self.finished_signal.emit(msg["success"], msg)
            except Exception: # queue empty
                pass
        
        self.process.join()

    def cancel(self):
        self._is_cancelled = True
```

### 3. Real-Time Console with Autoscroll Lock

```python
from PyQt6.QtWidgets import QPlainTextEdit
from PyQt6.QtGui import QTextCursor

class RealTimeConsole(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setStyleSheet("background-color: #1e1e1e; color: #d4d4d4; font-family: Consolas, monospace;")
        
    def append_log(self, text, level="INFO"):
        scrollbar = self.verticalScrollBar()
        # Lock scroll to bottom if the user hasn't scrolled up
        was_at_bottom = scrollbar.value() == scrollbar.maximum()
        
        color = "#d4d4d4" # default info color
        if level == "WARNING":
            color = "#ffaa00"
        elif level == "ERROR":
            color = "#ff5555"
            
        html = f"<span style='color: {color};'>{text}</span>"
        self.appendHtml(html)
        
        if was_at_bottom:
            scrollbar.setValue(scrollbar.maximum())
```

---

## Sources

- **PyQt6 Documentation:** [PyQt6 Official Reference Guide](https://www.riverbankcomputing.com/static/Docs/PyQt6/)
- **IBM Docling Core Library:** [IBM Docling Repository](https://github.com/DS4SD/docling)
- **PyTorch Windows Installation Standards:** [PyTorch CUDA Windows Guides](https://pytorch.org/get-started/locally/)
- **QSS Stylesheets & Modern Qt UI Design:** [PyQt6 QSS Styling Sheets Reference](https://doc.qt.io/qt-6/stylesheet-examples.html)

---
*Feature research for: Document Extractor PyQt6 desktop refactoring*
*Researched: 2026-07-03*
