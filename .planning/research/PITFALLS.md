# Pitfalls Research

**Domain:** Desktop Application Refactoring & Heavy Concurrency
**Researched:** 2026-07-03
**Confidence:** HIGH

## Critical Pitfalls

### Pitfall 1: Blocking the Qt Event Loop with Synchronous Concurrency Calls

**What goes wrong:**
The PyQt6 GUI thread freezes, stops responding to user interactions (clicks, window dragging, resizing), and the operating system displays the program as "(Not Responding)". The application may eventually lock up or be killed by the OS.

**Why it happens:**
PyQt6 operates on a single-threaded event loop. If any call on this thread takes more than ~50ms, it starves the loop. Developers often write simple sequential code (e.g., executing the docling layout/OCR extraction directly inside a button slot) or block the GUI thread while waiting for IPC (e.g., calling `process.join()` or `queue.get(block=True)` on the main thread).

**How to avoid:**
1. Offload all intensive deep learning pipelines and heavy file access to an isolated subprocess (`multiprocessing.Process`).
2. Run a background monitoring thread (`QThread` or python `threading.Thread`) that orchestrates the subprocess.
3. Never call blocking methods like `join()` or `get()` directly on the GUI thread.
4. Use a non-blocking loop (e.g., a periodic `QTimer` polling the queue, or having the background thread emit a Qt signal when the subprocess completes).

**Warning signs:**
- The mouse cursor changes to a spinning wheel when hovered over the GUI window.
- Custom logs and stdout show active progress in the terminal, but the GUI progress bar stays static until the very end.
- The operating system marks the window as "(Not Responding)".

**Phase to address:**
Phase 1: GUI Base & Core Concurrency (design of the runner architecture).

---

### Pitfall 2: pywin32 Dependency & Packaging Fragility on Windows

**What goes wrong:**
The desktop application crashes immediately upon execution with a traceback ending in `ImportError: DLL load failed` or `pywintypes.com_error`. This error is highly common when running in virtual environments or when compiling the application into a standalone executable (e.g., with PyInstaller).

**Why it happens:**
`pywin32` relies on Windows-specific C++ DLLs (like `pywintypesXX.dll` and `pythoncomXX.dll`). Virtual environment wrappers and code packagers frequently fail to copy these binary dependencies to the runtime destination, or fail to add them to the Windows Dynamic Link Library search path (`PATH`).

**How to avoid:**
1. Remove direct dependencies on `pywin32` entirely unless absolutely essential.
2. Use native Qt APIs (like `QFileDialog`, `QProcess`, `QDir`) to handle native file selection, execution, and pathing.
3. For file-system locking, use cross-platform libraries like `filelock`.
4. If low-level OS operations are required, utilize standard python `ctypes` or execute native Windows command-line helpers (e.g., `taskkill`, `wmic`) via `subprocess.run` to bypass compiled binary bindings.

**Warning signs:**
- The app runs fine inside the development IDE but fails instantly with import errors when executed inside a clean virtualenv or from a compiled PyInstaller directory.
- PyInstaller compilation output shows warnings regarding missing COM or Win32 DLL hooks.

**Phase to address:**
Phase 2: Configuration panel migration & Windows packaging setup.

---

### Pitfall 3: Serialization (Pickling) Failures with Qt Objects and Docling instances in Multiprocessing

**What goes wrong:**
Spawning the extraction process crashes immediately with `TypeError: cannot pickle 'PyQt6.QtCore.QObject' object` or `AttributeError: Can't pickle local object...`.

**Why it happens:**
On Windows, Python's `multiprocessing` default start method is `spawn`. This starts a fresh interpreter and serializes (pickles) all arguments passed to `Process(target=worker, args=(...))`.
1. **PyQt6 objects** are C++ wrappers and cannot be pickled. Passing a widget (like a progress bar or text logger) to a process fails.
2. **Docling converters & PyTorch models** contain open file descriptors, CUDA context handles, and internal thread locks, which are fundamentally unpickleable.

**How to avoid:**
1. **Never** pass PyQt6 GUI objects or references to the main window as arguments to a subprocess.
2. **Never** initialize the `DocumentConverter` or deep learning models in the main thread and pass them down.
3. Pass only primitive, pickleable datatypes (like file path strings, output directories, integers for threads, and device config strings) to the child process.
4. Instantiate the `DocumentConverter` and PyTorch model *locally* inside the subprocess worker function (`parser_worker`) *after* the process has spawned.

**Warning signs:**
- Application raises `pickle.PicklingError` or `TypeError: cannot serialize...` as soon as `process.start()` is called.

**Phase to address:**
Phase 1: GUI Base & Core Concurrency (worker signatures and spawn methods).

---

### Pitfall 4: VRAM/RAM Memory Accumulation (Leaks) in Persistent Desktop Runtimes

**What goes wrong:**
After running multiple document extractions in a single session, the desktop application crashes with `RuntimeError: CUDA out of memory` or `std::bad_alloc`.

**Why it happens:**
Unlike a CLI script that exits immediately and releases resources, a desktop application remains running. Deep learning models (layout analyzer, table structuralist, OCR) consume huge blocks of RAM/VRAM. PyTorch caches GPU memory allocations, meaning `gc.collect()` will not release VRAM back to the operating system or the GPU driver.

**How to avoid:**
1. **Out-of-Process Isolation:** Run every heavy layout extraction task inside a short-lived, isolated `multiprocessing.Process`. When the process exits, the operating system forcefully reclaims all allocated GPU contexts, VRAM, and RAM.
2. **Garbage Collection Throttling:** For large documents processed page-by-page inside the worker, manually call `gc.collect()` and `torch.cuda.empty_cache()` at the end of each chunk.
3. **Explicit Cleanup:** Explicitly close document handles (like `PdfDocument` in PyPDFium2) and delete model references before process exit.

**Warning signs:**
- VRAM and system memory usage (monitored via Task Manager or `nvidia-smi`) rises with each document processed and never returns to baseline after the extraction finishes.

**Phase to address:**
Phase 3: Processing queue & multiprocessing log streaming.

---

### Pitfall 5: Non-Thread-Safe Direct GUI Updates from Background Processes

**What goes wrong:**
The application crashes randomly with Segmentation Faults (access violations), freezes, or outputs errors like `QObject::killTimer: Timers cannot be stopped from another thread`.

**Why it happens:**
Qt widgets are not thread-safe. Only the main GUI thread can safely modify GUI elements. Attempting to update a progress bar value (`progressBar.setValue(x)`) or append text to a log widget (`textEdit.append(log)`) directly from a background thread or process queue callback corrupts C++ memory.

**How to avoid:**
1. Restrict all widget writes to the main GUI thread.
2. Background workers must use Qt's signal/slot system (`pyqtSignal`).
3. Define custom signals in your worker thread class (e.g., `progress_changed = pyqtSignal(int)`).
4. Emit these signals from the worker (`self.progress_changed.emit(val)`).
5. Qt automatically marshals calls across threads safely via `Qt.ConnectionType.QueuedConnection` when connected to main thread slots.
6. For multiprocessing queues, run a dedicated `QThread` or `QTimer` that reads the queue and emits signals on the main thread.

**Warning signs:**
- Application crashes silently without any Python traceback (exits with code `-1073741819` / `0xC0000005` on Windows).
- Warnings print to stderr saying `QObject: Cannot create children for a parent that is in a different thread`.

**Phase to address:**
Phase 1: GUI Base & Core Concurrency (signal and thread interface).

---

## Technical Debt Patterns

Shortcuts that seem reasonable but create long-term problems.

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| **Storing task progress in global in-memory dicts** | Easy implementation; no database configuration or complex serialization. | State is lost on application restart; RAM leaks if task history grows indefinitely. | **Acceptable:** Standard for local single-user desktop applications. Ensure log buffers are capped at a max line size. |
| **Bypassing QThread and using native python Thread** | Simpler code structure; avoids writing custom Qt classes. | Bypasses Qt's event loop integration; harder to coordinate signals/slots safely without custom wrappers. | **Acceptable:** Only for simple background daemon tasks that do not update the UI directly (e.g., watching a local file folder). |
| **Synchronous page-by-page rendering in GUI** | Faster UI development when displaying cropped images. | Large PDFs freeze the GUI while rendering layout boxes or image previews. | **Never:** Image cropping and scale adjustments must be offloaded to worker processes. |
| **Loading Docling models at GUI startup** | Speeds up the first document conversion. | Initial application launch delay takes 10-20 seconds; locks resource if user just wants to edit configuration. | **Never:** Keep ML imports and models lazy-loaded inside the child processes. |

## Integration Gotchas

Common mistakes when connecting to external services.

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| **IBM Docling Converter** | Instantiating `DocumentConverter` in the parent process and sharing it with child workers. | Initialize the `DocumentConverter` *inside* the child worker function *after* the process spawns. |
| **Pytesseract (OCR)** | Calling the `pytesseract` library without validating that the Tesseract executable path exists in user configs. | Perform a check for `os.path.isfile(tesseract_cmd)` on startup and degrade to warning flags, informing user where to download the binary. |
| **PyTorch & CUDA** | Checking CUDA availability via `torch.cuda.is_available()` directly in the main thread during startup. | Execute the CUDA check inside a short-lived subprocess with a timeout (e.g., 3 seconds) to prevent GPU driver locks from freezing application initialization. |

## Performance Traps

Patterns that work at small scale but fail as usage grows.

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| **Spawning Processes without queues** | Missing intermediate logs; user sees no progress updates until extraction ends. | Redirect standard output or push status dictionaries through a `multiprocessing.Queue` at 5% progress intervals. | Breaks on documents > 10 pages or complex tables. |
| **Rapid log polling (<10ms)** | High CPU usage by the GUI thread; interface lag. | Throttle queue reading to a 100ms interval using a `QTimer` or sleep intervals in the monitoring thread. | Breaks when child process writes high-frequency debug logs. |
| **Loading massive PDFs into memory** | System RAM spikes and crashes with OOM/`std::bad_alloc`. | Segment large PDFs into 20-page chunks using PyPDFium2 and process chunks sequentially, cleaning memory between runs. | Breaks on PDFs > 20 pages when running on low-resource machines. |

## Security Mistakes

Domain-specific security issues beyond general web security.

| Mistake | Risk | Prevention |
|---------|------|------------|
| **Command injection via filenames** | If calling Tesseract CLI or other subprocesses using `shell=True` with raw filenames, special chars could trigger arbitrary OS commands. | Never use `shell=True` when invoking processes; pass arguments as an array of strings: `subprocess.Popen(["tesseract", file_path, ...])`. |
| **Path Traversal on extraction output** | A document named `../../my_system_file.pdf` could overwrite system files if path concatenation is naive. | Run `os.path.basename` on incoming documents and sanitize output filenames before writing markdown to disk. |
| **Arbitrary Directory Write** | User provides an output folder that is protected (e.g., `C:\Windows`), causing permission crashes. | Probe write privileges prior to starting parsing tasks by writing and deleting a temporary test file. |

## UX Pitfalls

Common user experience mistakes in this domain.

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| **Lack of real-time logs** | User has no visibility into what step is executing (OCR, layout parsing, table conversion) and assumes app is frozen. | Stream stdout/stderr from the worker subprocess into a real-time console logger widget. |
| **Lack of cancellation option** | User queues a large file by accident and must terminate the program through Task Manager to stop it. | Provide a "Cancel" button that actively calls `process.terminate()` on the active worker process. |
| **Ambiguous GPU setup errors** | GPU fails to initialize and the application crashes silently, leaving user confused. | Catch layout exceptions; translate Blackwell GPU cu128 PyTorch errors into clear actionable alerts (e.g., instructions to run CPU mode or update PyTorch build). |

## "Looks Done But Isn't" Checklist

Things that appear complete but are missing critical pieces.

- [ ] **Cancellation Handler:** Often missing process state cleanup — verify that calling Cancel successfully terminates the child process, empties the queue, and releases any active filelocks.
- [ ] **Path Configuration:** Often missing folder accessibility validation — verify that destination paths are writable before starting batch jobs.
- [ ] **Drag & Drop:** Often missing file type checks — verify that dropped items are valid file formats (e.g. PDF, DOCX, PPTX) and ignore unsupported extensions gracefully.
- [ ] **Device Diagnostics:** Often missing driver verification — verify that PyTorch is actually communicating with the GPU before starting CUDA extraction, falling back to CPU if drivers are unresponsive.

## Recovery Strategies

When pitfalls occur despite prevention, how to recover.

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| **Worker Subprocess Freeze** | LOW | Maintain a watchdog timer in the thread monitor. If the queue receives no heartbeat or progress update for 180s, terminate the subprocess and mark task as failed. |
| **PyTorch CUDA Out of Memory** | MEDIUM | Capture the exit code of the crashed subprocess. If it is non-zero (suggesting OOM), reset the application's processing state, flag the task as failed, and prompt the user to switch to CPU acceleration. |
| **UI Event Loop Lockup** | LOW | Use a global exception hook (`sys.excepthook`) to capture unhandled PyQt6 errors, format the error in a crash dialog, and safely exit or restart the application. |

## Pitfall-to-Phase Mapping

How roadmap phases should address these pitfalls.

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| **Blocking Qt Event Loop** | Phase 1: GUI base & thread/process architecture | Run a heavy PDF extraction and confirm the GUI window can be resized, dragged, and interactive buttons clicked during extraction. |
| **Serialization Pickling Failure** | Phase 1: GUI base & thread/process architecture | Launch a mock conversion unit test verifying that the multiprocessing worker initializes without raising pickling errors. |
| **Non-Thread-Safe UI Updates** | Phase 1: GUI base & thread/process architecture | Verify the codebase has zero direct calls from worker threads/processes to UI widgets; check that all updates use Qt signals. |
| **VRAM/RAM Leaks** | Phase 3: Processing queue & logs | Monitor memory usage under Task Manager across 5 successive extractions of the same 15-page document. Memory must return to base level. |
| **pywin32 Packaging Failures** | Phase 4: Integration & test suite | Build the desktop executable using PyInstaller and launch it on a clean Windows machine without python or pywin32 system-installed. |

## Sources

- [PyQt6 Official Threading Documentation](https://doc.qt.io/qtforpython-6/threads.html)
- [Python Multiprocessing Programming Guidelines](https://docs.python.org/3/library/multiprocessing.html#programming-guidelines)
- [PyTorch CUDA Memory Management Reference](https://pytorch.org/docs/stable/notes/cuda.html#cuda-memory-management)
- [IBM Docling Github Issues: Memory Leaks and OOMs](https://github.com/DS4SD/docling)
- [PyInstaller Hook Guide for pywin32](https://pyinstaller.org/en/stable/hooks.html)

---
*Pitfalls research for: Document Extractor PyQt6 desktop refactoring*
*Researched: 2026-07-03*
