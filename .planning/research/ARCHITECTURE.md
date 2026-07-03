# Architecture Research

**Domain:** Desktop Refactoring (PyQt6 / IBM Docling Document Parsing)
**Researched:** 2026-07-03
**Confidence:** HIGH

## Standard Architecture

### System Overview

The PyQt6 Document Extractor employs a multi-process, multi-threaded architectural pattern designed to isolate the GUI's event loop from the heavy deep learning inference pipelines of IBM Docling. 

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          GUI THREAD (Main Process)                          │
│                                                                             │
│      ┌─────────────────────────┐               ┌─────────────────────────┐  │
│      │      MainWindow         │◄──────────────┤       ConsoleWidget     │  │
│      │   (QSplitter Left)      │               │    (QSplitter Right)    │  │
│      └────────────┬────────────┘               └────────────▲────────────┘  │
│                   │                                         │               │
│                   │ spawns / controls                       │ emits signals │
│         ┌─────────▼─────────────────────────────────────────┴─────────┐     │
│         │                  ProcessorThread (QThread)                  │     │
│         │  - Daemon monitoring IPC queue                              │     │
│         │  - Translates Queue states to PyQt signals                  │     │
│         └─────────┬─────────────────────────────────────────▲─────────┘     │
└───────────────────┼─────────────────────────────────────────┼───────────────┘
                    │                                         │
                    │ multiprocessing.Process                 │ multiprocessing.Queue
                    ▼                                         │
┌─────────────────────────────────────────────────────────────┴───────────────┐
│                        ISOLATED WORKER PROCESS                              │
│                                                                             │
│         ┌─────────────────────────────────────────────────────────────┐     │
│         │                     Docling Parser Worker                   │     │
│         │  - PyTorch CUDA/CPU model loading & pipeline execution      │     │
│         │  - EasyOCR & Tesseract OCR sub-engines                      │     │
│         │  - Chunked PDF memory page isolation                        │     │
│         └─────────────────────────────────────────────────────────────┘     │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| **MainWindow** | Top-level window hosting the split-pane widget layout, stylesheet bindings, global shortcuts, and window close handlers. | `QMainWindow` subclass |
| **SidebarWidget** (Left) | Houses user inputs for configurations (device settings, paths, thread settings, OCR selection) and the Drag-and-Drop document queue. | `QWidget` subclass containing custom configuration forms and a drop-aware `QListWidget` |
| **ConsoleWidget** (Right) | Visualizes the real-time processing status of the active job, progress bar progression, and raw log stdout forwarding. | `QWidget` holding a `QProgressBar` and a read-only `QPlainTextEdit` console |
| **ProcessorThread** | Intermediary thread that starts and monitors the isolated extraction process. It polls the IPC queue without blocking the main event loop. | `QThread` subclass using `pyqtSignal` definitions |
| **Parser Worker** | The isolated execution context that imports heavy deep learning libraries (Docling, PyTorch) and processes documents. | `multiprocessing.Process` running a target module worker function |
| **ConfigStore** | Manages JSON reading/writing for settings persistence (`config.json`), and provides directory verification logic. | Clean Python class with custom validation (e.g. read/write permission probing) |

---

## Recommended Project Structure

To maintain a clean separation of concerns between GUI components, hardware concurrency management, and document extraction engines:

```
src/
├── engines/             # Core document processing and OCR engines (GUI-free)
│   ├── parser.py        # IBM Docling converter integration and GPU probes
│   ├── utils.py         # Image cropping, OCR, and cleaning helpers
│   ├── extract_pdf.py   # PDF layout and page extraction details
│   ├── extract_docx.py  # DOCX parsing methods
│   └── extract_pptx.py  # PPTX parsing methods
├── ui/                  # PyQt6 UI Presentation Layer
│   ├── __init__.py
│   ├── main_window.py   # Main window layout using QSplitter
│   ├── sidebar.py       # Configuration controls & Drag-and-Drop Queue panel
│   ├── console.py       # Progress panel and log console widget
│   ├── stylesheet.qss   # Modern dark/light styles based on the Impeccable system
│   └── widgets/         # Customized, reusable PyQt6 widgets
│       ├── drag_drop_list.py # Custom QListWidget with file drop logic
│       └── config_panel.py   # Hardware and OCR configuration forms
├── workers/             # Concurrency and Thread-to-Process bridge layer
│   ├── __init__.py
│   └── processor.py     # QThread monitor managing multiprocessing.Process
├── tests/               # Automated validation suite
│   ├── test_gui.py      # PyQt6 interface tests using pytest-qt
│   ├── test_parser.py   # Extraction engine unit tests
│   └── test_config.py   # Configuration and permission checks
├── main.py              # Main application entry point (initializes QApplication)
├── config.json          # Persistent settings file
└── requirements.txt     # Updated project requirements
```

### Structure Rationale

- **`engines/`:** Must remain strictly decoupled from the UI. This ensures that the engine can be run independently via CLI, scripts, or unit tests without importing PyQt6.
- **`ui/`:** Groups all styling and layout widgets. Isolating layouts simplifies the application of UI/UX design variations (QSS stylesheets) and keeps individual component files readable.
- **`workers/`:** Houses the complex bridge logic between PyQt6's Qt-signal architecture and Python's native multiprocessing module. Isolating concurrency issues makes debugging locks and thread leaks significantly easier.

---

## Architectural Patterns

### Pattern 1: GUI-Worker Thread-Safe Bridging (`QThread` + `multiprocessing.Process` + `pyqtSignal`)

**What:** An architectural pattern that launches a heavy CPU/GPU processing engine inside a separate OS process, monitors it using a `QThread` daemon, and routes notifications back to the PyQt6 main thread via thread-safe signals.
**When to use:** Crucial when working with PyTorch and Docling models that can cause C++ level segmentation faults, driver lockups, or memory leaks (`std::bad_alloc`), preventing the main GUI from freezing or crashing.
**Trade-offs:** 
- *Pros:* Complete main-process safety; ability to kill/terminate processes cleanly; frees system VRAM/RAM instantly on completion or cancel.
- *Cons:* Slightly higher communication overhead (IPC queue serialization) and complex setup compared to simple threads.

**Example:**
```python
import sys
import multiprocessing
import queue as pyqueue
from PyQt6.QtCore import QThread, pyqtSignal

def extraction_worker_target(file_path, config, ipc_queue):
    """Executes inside an isolated child process. Cannot access GUI widgets."""
    try:
        ipc_queue.put({"type": "status", "val": 20, "msg": "Loading models..."})
        # Simulate docling loading and conversion
        from engines.parser import parse_document
        result = parse_document(file_path)
        ipc_queue.put({"type": "success", "result": result})
    except Exception as e:
        ipc_queue.put({"type": "error", "msg": str(e)})

class DocumentProcessorWorker(QThread):
    """Monitors the multiprocessing run from a separate thread."""
    progress_updated = pyqtSignal(int, str)
    task_completed = pyqtSignal(dict)
    task_failed = pyqtSignal(str)

    def __init__(self, file_path, config):
        super().__init__()
        self.file_path = file_path
        self.config = config
        self.ipc_queue = multiprocessing.Queue()
        self.process = None
        self._is_active = True

    def run(self):
        self.process = multiprocessing.Process(
            target=extraction_worker_target,
            args=(self.file_path, self.config, self.ipc_queue)
        )
        self.process.start()

        while self._is_active and self.process.is_alive():
            try:
                # Use a non-blocking timeout loop to remain responsive to cancel requests
                msg = self.ipc_queue.get(timeout=0.05)
                if msg["type"] == "status":
                    self.progress_updated.emit(msg["val"], msg["msg"])
                elif msg["type"] == "success":
                    self.task_completed.emit(msg["result"])
                    break
                elif msg["type"] == "error":
                    self.task_failed.emit(msg["msg"])
                    break
            except pyqueue.Empty:
                continue

        # Post-processing cleanup
        if self.process.is_alive():
            self.process.join()

    def cancel(self):
        """Called from the GUI Thread to terminate the child process safely."""
        self._is_active = False
        if self.process and self.process.is_alive():
            self.process.terminate()
            self.process.join()
```

### Pattern 2: Split-Pane `QSplitter` Layout with Resizable Panels

**What:** A layout configuration using standard Qt splitters to partition the workspace into interactive settings and status screens.
**When to use:** When users need direct control over settings (device/OCR) and file queues while needing a full visual window for logs and execution details.
**Trade-offs:**
- *Pros:* Offers flexible window management, allowing users to collapse or expand logs depending on current needs.
- *Cons:* Requires setting minimum widths (`setMinimumWidth`) to prevent panels from collapsing completely and rendering widgets invisible.

**Example:**
```python
from PyQt6.QtWidgets import QSplitter, QFrame, QHBoxLayout
from PyQt6.QtCore import Qt

class MainWindow(QFrame):
    def __init__(self):
        super().__init__()
        layout = QHBoxLayout(self)
        
        # Create horizontal splitter
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        
        self.left_pane = SidebarWidget()  # Minimum width 400px
        self.right_pane = ConsoleWidget() # Minimum width 500px
        
        self.left_pane.setMinimumWidth(400)
        self.right_pane.setMinimumWidth(500)
        
        self.splitter.addWidget(self.left_pane)
        self.splitter.addWidget(self.right_pane)
        
        # Set initial pane size distribution (40% Left, 60% Right)
        self.splitter.setSizes([400, 600])
        
        layout.addWidget(self.splitter)
```

### Pattern 3: Native Dialog Folder Picking with Permission Probing

**What:** Integration of Qt's native dialog folder picker with immediate read/write validation.
**When to use:** When modifying configuration directories for outputs (`md_path` and `img_path`), replacing older subprocessed Tkinter windows.
**Trade-offs:**
- *Pros:* Native Look and Feel; runs natively on the GUI event loop without blocking locks; handles focus safely on Windows systems.
- *Cons:* Must be executed from the main GUI thread; direct call inside a worker thread will crash the app.

**Example:**
```python
import os
import uuid
from PyQt6.QtWidgets import QFileDialog, QMessageBox, QWidget

def verify_directory_permissions(dir_path: str) -> tuple[bool, str | None]:
    """Probes write access using a temporary write test."""
    if not os.path.isdir(dir_path):
        return False, "Directory does not exist."
    test_file = os.path.join(dir_path, f".write_test_{uuid.uuid4().hex}")
    try:
        with open(test_file, "w") as f:
            f.write("test")
        os.remove(test_file)
        return True, None
    except Exception as e:
        return False, f"Permission Denied: {str(e)}"

class ConfigPanelWidget(QWidget):
    def handle_directory_selection(self):
        initial_dir = self.output_path_input.text() or os.path.expanduser("~")
        selected_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Output Directory",
            initial_dir,
            QFileDialog.Option.ShowDirsOnly
        )
        if selected_dir:
            is_valid, error = verify_directory_permissions(selected_dir)
            if is_valid:
                self.output_path_input.setText(selected_dir)
            else:
                QMessageBox.critical(self, "Access Error", f"Cannot write to chosen directory: {error}")
```

---

## Data Flow

### Request Flow

```
 [User Drops File]
         │
         ▼
  [QueueListWidget] ──► [MainWindow (Start)] ──► [ProcessorThread] ──► [OS Subprocess]
         ▲                                                                   │
         │ (Qt Signals)                                                      │ (IPC Queue)
         └───────────── [ConsoleWidget (Logs)] ◄─────────────────────────────┘
```

### State Management

The application state (Active Queue, Completed Tasks, and Active Configuration) is stored in a structured class on the GUI Thread.

```
┌────────────────────────────────────────────────────────┐
│                     AppStateStore                      │
│  - queue: List[FilePath]                               │
│  - active_task_id: UUID                                │
│  - config: Dict (loaded from config.json)             │
└───────┬───────────────────▲────────────────────┬───────┘
        │                   │                    │
        ▼ (read)            │ (updates)          ▼ (binds)
 ┌──────────────┐    ┌──────┴───────┐    ┌──────────────┐
 │ Config Panel │    │ Worker Thread│    │ Queue List   │
 └──────────────┘    └──────────────┘    └──────────────┘
```

### Key Data Flows

1. **File Processing Queue Flow:**
   - User drags and drops PDF files into `QueueListWidget`.
   - The queue updates `AppStateStore` and displays files inside the queue panel.
   - User clicks "Start Extraction".
   - The UI grabs the first file in the list, transitions its UI state to "Processing", and instantiates `ProcessorThread`.
   - `ProcessorThread` launches the `multiprocessing.Process` with the configuration options (e.g., target hardware device, thread limit, OCR languages).
   - As progress logs flow through the IPC Queue, the `ProcessorThread` catches them and emits `progress_updated` and `log_received` signals to update the UI components.
   - On completion, `ProcessorThread` triggers `task_completed`. The GUI thread updates the file list status, writes the markdown result to disk, and immediately triggers the next item in the queue.

2. **Task Cancellation Flow:**
   - User clicks the "Cancel" button on the active progress bar widget.
   - MainWindow calls `worker_thread.cancel()`.
   - `ProcessorThread` receives the cancel request, calls `self.process.terminate()` to kill the isolated child process, and calls `self.process.join()` to release the lock.
   - The OS reclaims the allocated process memory and releases GPU VRAM.
   - `ProcessorThread` sends a `task_failed("Cancelled by User")` signal to clean up states on the GUI Thread, resetting UI controls for subsequent batch extractions.

---

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| **1 - 10 Documents** | Monolithic processing queue on a single local process. The default worker structure handles this seamlessly. |
| **10 - 100 Documents** | Sequenced batch queues. Each document runs in a fresh `multiprocessing.Process` wrapper. Memory garbage collection (`gc.collect`) and PyTorch CUDA cache flushing (`torch.cuda.empty_cache`) are executed between documents to avoid memory fragmentation. |
| **100+ Documents** | Auto-split large files using chunked parsing (groups of 20 pages max). Large text extracts are buffered to temporary files on disk instead of memory arrays to prevent heap exhaustion (`std::bad_alloc`). |

### Scaling Priorities

1. **First Bottleneck (CUDA VRAM Fragmentation):** Continuous execution of Docling models inside a single thread will cause memory leaks. By forcing the parser to run in an isolated process that is fully torn down after each document run, we guarantee 100% reclamation of GPU and RAM allocations.
2. **Second Bottleneck (Large PDF Processing):** Loading large PDFs (>20 pages) with high image density triggers PyTorch out-of-memory allocations. The architecture splits documents into 20-page chunks, extracting layout data chunk-by-chunk, and assembling the final markdown document sequentially.

---

## Anti-Patterns

### Anti-Pattern 1: Running Model Inference on QThreads

* **What people do:** Spawning a standard `QThread` and importing Docling/PyTorch inside the thread run method.
* **Why it's wrong:** While `QThread` separates the execution context, it runs in the same OS process. Python's GIL blocks the execution loop. Furthermore, C++ exceptions, CUDA driver lockups, or Out Of Memory (OOM) situations in PyTorch will immediately crash the entire desktop window.
* **Do this instead:** Keep Model inference and model loading inside a separate `multiprocessing.Process`. Use `QThread` solely as a monitor daemon to listen to IPC sockets/queues and route progress messages.

### Anti-Pattern 2: Mixing GUI Codes inside Processing Workers

* **What people do:** Passing UI widget references (like `QProgressBar` or `QPlainTextEdit`) into the worker thread or background process to modify them directly.
* **Why it's wrong:** Qt UI widgets are not thread-safe. Attempting to edit UI widgets from non-GUI threads triggers Windows Access Violations or instant SEGFAULTs.
* **Do this instead:** Use `pyqtSignal` events to marshal log text and progress integers across thread boundaries.

### Anti-Pattern 3: Blocking Event Loop with Native Dialogs

* **What people do:** Spawning blocking Tkinter topmost files/directory selection loops inside PyQt thread loops or running background dialogs.
* **Why it's wrong:** Causes execution locks, mismatched OS window handles, and makes dialog panels open behind the desktop application.
* **Do this instead:** Execute Qt's native `QFileDialog` directly on the main GUI thread, where it is designed to run synchronously without blocking or locking the event loop.

---

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| **IBM Docling Core** | Heavy subprocess parser | Requires lazy imports and separate process boundaries. |
| **NVIDIA CUDA Driver** | PyTorch dynamic library bindings | Requires CUDA checks in a subprocess (`_probe_cuda_subprocess`) to avoid system locks on incompatible setups. |
| **Tesseract OCR CLI** | Subprocess invocation | Must verify installation directory configurations before starting extractions. |
| **EasyOCR Reader** | Lazy initialized model | Initialized and cached in the child process memory space using CPU/GPU settings passed by the parent configuration. |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| **GUI Thread ↔ ProcessorThread** | Qt Signals (`pyqtSignal`) | Signals send simple types (ints, strings, dictionaries) to ensure safe cross-thread serialization. |
| **ProcessorThread ↔ Worker Process** | `multiprocessing.Queue` | Used to communicate log lines, progress indicators, and final dictionary payloads. |

---

## Sources

- **PyQt6 Concurrency Guidelines:** [Official PyQt6 Signal & Thread Documentation](https://www.riverbankcomputing.com/static/Docs/PyQt6/)
- **Python Multiprocessing Documentation:** [Python Process Isolation and IPC Queue Guidelines](https://docs.python.org/3/library/multiprocessing.html)
- **Docling Engine Memory Optimizations:** IBM Docling repository and PyTorch hardware-acceleration issue boards.

---
*Architecture research for: PyQt6 Desktop Refactoring*
*Researched: 2026-07-03*
