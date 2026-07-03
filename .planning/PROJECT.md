# Document Extractor

## What This Is

Document Extractor is a web-based local document layout analysis and OCR extraction tool designed to parse documents (primarily PDFs) using IBM's Docling engine. It features hardware-accelerated processing, task cancellation capabilities, an interactive web UI, and granular extraction logs, catering to users who need high-fidelity Markdown conversions of complex local documents.

## Core Value

Enable users to reliably extract high-fidelity Markdown structure and cropped figures/images from local documents using their system's full computing power (CPU/GPU) without crashing the application.

## Current Milestone: v2.0 Desktop Transition

**Goal:** Refactor the Document Extractor from a Flask web app into a native PyQt6 desktop application with a modern, high-utility UI.

**Target features:**
- Complete removal of the Flask server, web assets, and templates.
- Implementation of a split-pane PyQt6 desktop interface (Left: config & queue; Right: status & logs).
- Drag-and-drop batch queue processing.
- Full configuration controls (paths, CPU/GPU device, threads, OCR Tesseract settings).
- Real-time multiprocessing log streaming and progress bars.

## Requirements

### Validated

- ✓ **CORE-01**: Multi-threaded Flask server for REST API and web interface.
- ✓ **CORE-02**: Lazy-loaded hardware acceleration checks (device auto/CPU/GPU) for PyTorch and Docling.
- ✓ **CORE-03**: Subprocess-isolated CUDA capability probing to prevent GPU driver locks from hanging the main server thread.
- ✓ **CORE-04**: Isolated worker multiprocessing execution of heavy deep learning pipelines.
- ✓ **CORE-05**: Chunked PDF parsing (chunks of 20 pages) with garbage collection and PyTorch cache clearing to avoid `std::bad_alloc` OOM.
- ✓ **CORE-06**: Real-time task progress monitoring and in-memory log buffer streaming.
- ✓ **CORE-07**: Cancellation of running parsing operations via process termination and queue releasing.
- ✓ **CORE-08**: Desktop native directory selection in configuration panel and file paths via topmost Tkinter windows on Windows.
- ✓ **IMG-01**: Refactor image cropping and OCR logic from the CLI `engines/extract_pdf.py` script into a unified, reusable helper module or functions.
- ✓ **IMG-02**: Integrate image/figure cropping and saving into the main web application parser (`engines/parser.py`) to extract and save document figures to the configured `img_path`.
- ✓ **CONF-01**: Revise and robustly test the Tkinter native directory selection within Flask, handling multi-threaded concurrency safely without blocking the Flask server or freezing the Windows GUI thread.
- ✓ **TEST-01**: Restore and implement robust automated unit tests covering config loading/saving, multi-threaded Tkinter selector actions, and image extraction.

### Active

- [ ] **GUI-01**: Implement PyQt6 split-pane UI (Left: config + queue; Right: progress + console log).
- [ ] **GUI-02**: Implement file queue list with Drag & Drop support for document formats (PDF, DOCX, PPTX).
- [ ] **GUI-03**: Integrate native `QFileDialog` selectors for folder selection fields.
- [ ] **GUI-04**: Expose full OCR configurations (Tesseract executable path, OCR toggle, extraction language) in the settings panel.
- [ ] **GUI-05**: Implement real-time log redirection to the PyQt6 console widget and progress bar updates from the parser multiprocessing queue.
- [ ] **DES-01**: Apply modern QSS stylesheet guided by the `impeccable` design system.
- [ ] **CORE-09**: Remove Flask routing, web views, templates, static files, and set `app.py` (or `main.py`) as a clean PyQt6 entry point.
- [ ] **TEST-04**: Adapt and expand the test suite to cover PyQt6 GUI components and native configs.

### Out of Scope

- **HTML5 Directory Input** — Defer to native Tkinter dialogs per explicit user choice in /grill-me.
- **Path Verification Text Field (Direct input)** — Defer to native seletor only per explicit user choice.
- **Database Task Storage** — In-memory dictionary is sufficient for local desktop execution.
- **Flask routing / Web Server** — Deprecated and removed in favor of native PyQt6 desktop app.
- **Tkinter topmost wrappers** — Replaced by native Qt dialogs (`QFileDialog`) which are thread-safe and integrated natively into PyQt6.

## Context

- **Technical Environment**: Windows desktop system, running local Python 3.12/3.14, PyTorch with CUDA 12.8, IBM Docling, PyMuPDF, EasyOCR, and Tesseract CLI.
- **Prior Exploration**: Codebase was mapped successfully using 4 parallel agents, generating comprehensive logs on stack, conventions, and architectural concerns (specifically OOM safety and Tkinter thread locks).
- **Concurrency**: Combines PyQt6 main thread (GUI), Python threading (progress monitor daemon), and PyTorch/Docling child processes (`multiprocessing.Process`).

## Constraints

- **Platform**: Windows-first — Direct OS paths, path encodings (UTF-8/Unicode), and Qt window handling require Windows compatibility.
- **Hardware**: High VRAM consumption by layout/table models; memory limits necessitate out-of-process isolation.
- **Python Threading**: Heavy processing (PyTorch/Docling) must be run in separate processes to prevent locking the Qt GUI event loop.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Focus on Tkinter Native Selector | User explicitly selected native system dialog over web-native HTML5 inputs in the design interview. | — Replaced by QFileDialog |
| Refactor and Unify Extraction Logic | Avoid code duplication by extracting CLI-based crop/OCR logic into shared functions used by both CLI and Web engines. | — Completed |
| YOLO Workflow Mode | Auto-approve and focus on rapid execution as approved by the user during project initialization. | — Completed |
| PyQt6 Desktop Refactor | Migrate completely from Flask web interface to native PyQt6 desktop app for improved system performance, simpler packaging, and native feel. | — Approved |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-07-03 after Milestone v2.0 transition*
