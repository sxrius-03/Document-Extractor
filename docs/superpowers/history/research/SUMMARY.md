# Project Research Summary

**Project:** Document Extractor
**Domain:** Document Analysis & OCR Desktop App
**Researched:** 2026-07-03
**Confidence:** HIGH

## Executive Summary

This research establishes the blueprint for refactoring the Document Extractor from a Flask-based web service into a native PyQt6 desktop application. The primary objectives are to eliminate local web server dependencies, implement a high-fidelity batch processing queue, and provide native configuration interfaces.

The recommended approach uses a Split-Pane desktop design. The left panel houses all configurations and the drag-and-drop document queue, while the right panel provides simplified progress indicators and log consoles. To prevent application crashes and event-loop freezing, document extraction must run in an isolated child process via Python's `multiprocessing`, communicating progress to the main thread through a QThread-monitored thread-safe Qt Signal queue.

Key risks include blocking the Qt event loop with synchronous parsing calls, multiprocessing serialization errors with PyQt objects, and memory/VRAM accumulation in a persistent desktop process. These are mitigated by running isolated processes, initializing Docling inside the child process, and performing explicit garbage collection and CUDA cache clearing.

## Key Findings

### Recommended Stack

Refactoring removes all web dependencies, reducing package weight and local server overhead. Core extraction remains in Python, supplemented by PyQt6 for the native GUI.

**Core technologies:**
- **PyQt6 (>=6.1)**: GUI framework — provides native Windows widgets, thread-safe signal/slot architecture, and native Drag & Drop.
- **multiprocessing**: Process execution — isolates IBM Docling/PyTorch from the GUI thread to prevent segmentation faults from crashing the app.
- **IBM Docling & PyTorch (CUDA 12.8)**: Extraction engines — performs document layout analysis and parsing using GPU acceleration.

### Expected Features

**Must have (table stakes):**
- **Drag-and-Drop Batch Queue**: Subclassed `QTableWidget` to accept file drops and list processing status.
- **Process Status & Bars**: Embedded `QProgressBar` in the queue and global progress bar at the bottom.
- **Real-Time Log Console**: Scroll-locked `QPlainTextEdit` with level-based color highlights for live execution monitoring.
- **Output Folder Button**: Quick link to open the designated output folder directly in Windows Explorer.

**Should have (competitive):**
- **Dynamic Configuration Probing**: Immediate folder write-access verification and GPU/CUDA hardware detection on settings change.

**Defer (v2+):**
- **In-App Markdown/Image Preview**: Post-extraction visualization (deferred to keep UI lightweight and avoid WebEngine dependency).

### Architecture Approach

A horizontal `QSplitter` divides the interface into a settings/queue panel (Left) and a progress/log terminal (Right). 

**Major components:**
1. **MainWindow (PyQt6)**: Orchestrates the panels, manages UI states, and handles application initialization.
2. **ParserWorker (multiprocessing.Process)**: Dedicated child process that runs the heavy deep learning models and writes results to disk.
3. **QueueMonitorThread (QThread)**: Daemon thread on the GUI side that polls the multiprocessing queue and updates widgets via Qt Signals.

### Critical Pitfalls

1. **GUI Event Loop Freeze** — Avoid any synchronous heavy parsing or blocking `process.join()` on the main thread; run parsing in isolated subprocesses and poll progress asynchronously.
2. **Qt Widget Pickling Error** — Do not pass PyQt6 UI elements or active Docling/PyTorch converter instances to the child process; pass only primitive paths/configurations and initialize the models inside the child process.
3. **Persistent Memory/VRAM Leak** — Flashing CUDA cache and calling `gc.collect()` after each document/chunk conversion is necessary to avoid OOM crashes over long batch queues.

## Implications for Roadmap

Based on research, suggested phase structure:

### Phase 3: Web Cleanup & PyQt6 Base Setup
- **Rationale:** We must first clear web dependencies to ensure the virtual environment and requirements are clean before building the PyQt6 desktop app.
- **Delivers:** Cleaned repository, updated `requirements.txt`, and basic `main.py` entrypoint launching a blank PyQt6 window.
- **Addresses:** CORE-09
- **Avoids:** pywin32 and packaging bloat.

### Phase 4: Split-Pane UI & Settings Panel
- **Rationale:** Establishing the main window layout and config controls first enables verifying native selectors and dynamic config saving.
- **Delivers:** Split-pane interface with scrollable config panel on the left, QFileDialog integrations, and config persistence.
- **Addresses:** GUI-01, GUI-03, GUI-04

### Phase 5: Drag-and-Drop Queue & Processing Pipeline
- **Rationale:** Implementing the batch queue and linking it to the multiprocessing worker via QThread/Queue completes the core functionality.
- **Delivers:** Drag-and-drop table, QProgressBar widgets, multiprocessing communication bridge, and task cancellation.
- **Addresses:** GUI-02, GUI-05

### Phase 6: Design System & Styling (Impeccable)
- **Rationale:** Styling the interface with a unified QSS stylesheet after the widgets are fully functional ensures visual quality without interrupting core logic.
- **Delivers:** Polished SaaS-style light theme QSS, modern typography, and hover indicators.
- **Addresses:** DES-01

### Phase 7: Testing & Validation
- **Rationale:** Having the full app built allows writing integration tests for PyQt6 and verifying queue/processing flows headlessly.
- **Delivers:** Restored test suite covering native picker operations and GUI process communication.
- **Addresses:** TEST-04

### Phase Ordering Rationale
- Removing web assets first prevents code pollution.
- Layout and configuration are built before the queue to ensure paths and devices are ready.
- Core pipeline (queue + multiprocessing worker) is implemented and verified before applying styling, keeping design work isolated from backend logic.
- Testing is finalized last once the complete PyQt6 component tree and worker queues are fully stable.

### Research Flags
- **Phase 5 (Multiprocessing & QThread Queue)**: High risk of pickle errors when starting the process; require mock testing early.
- **Phase 6 (QSS Styling)**: PyQt6 custom widget selectors need careful inheritance matching.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Standard PyQt6 libraries, verified deprecation of pyqt6-tools. |
| Features | HIGH | Table stakes features map directly to native Qt widgets. |
| Architecture | HIGH | Multiprocessing queue monitor QThread is a well-tested asynchronous pattern. |
| Pitfalls | HIGH | Specific Windows paths and pickle errors are well-documented. |

**Overall confidence:** HIGH

### Gaps to Address
- **Dynamic easyocr downloading**: Ensure EasyOCR's first-time model download doesn't hang the multiprocessing worker. Should probe or pre-download models.

## Sources

### Primary (HIGH confidence)
- PyQt6 Official Documentation
- Python Multiprocessing Documentation
- IBM Docling Repository and Examples

---
*Research completed: 2026-07-03*
*Ready for roadmap: yes*
