# Roadmap: Document Extractor

## Overview

This roadmap tracks the evolution of the Document Extractor. Having unified image extraction and OCR capabilities in the web prototype (Milestone 1), we are now refactoring the entire utility into a native PyQt6 desktop application to achieve thread safety, eliminate local web server overhead, and deliver a professional visual design.

## Milestones

- ✅ **v1.0 MVP (Web Prototype)** - Phases 1-2 (Shipped 2026-05-28)
- 🚧 **v2.0 Desktop Transition** - Phases 3-7 (In progress)

## Phases

<details>
<summary>✅ v1.0 MVP Web Prototype (Phases 1-2) - SHIPPED 2026-05-28</summary>

### Phase 1: Config Path Selector & Testing Setup
**Goal**: Implement a robust Windows-compatible multi-threaded Tkinter folder picker within Flask, and restore/build the automated testing suite for config/UI interactions.
**Depends on**: Nothing
**Requirements**: CONF-01, CONF-02, CONF-03, TEST-01, TEST-02
**Success Criteria**:
  1. User can click a directory button in the web config panel and natively pick a local path using the Windows folder dialog.
  2. Flask server does not hang or freeze during native folder dialog operations.
  3. Chosen directory paths are validated for write accessibility and persisted to `config.json`.
  4. Automated config unit tests are restored and run successfully without external deep learning library dependency errors.
**Plans**: 2 plans

Plans:
- [x] 01-01: Safe topmost Tkinter directory selection integration inside Flask thread pool.
- [x] 01-02: Restoration of PyTorch/Docling mocks and config automated tests suite.

### Phase 2: Unified Image/Figure Cropping & OCR Integration
**Goal**: Refactor the CLI extraction logic into a shared module and integrate it into the web parser (`engines/parser.py`) so that document conversions automatically crop, save, and OCR figures to the configured `img_path`.
**Depends on**: Phase 1
**Requirements**: IMG-01, IMG-02, IMG-03, IMG-04, TEST-03
**Success Criteria**:
  1. Document parser extracts and crops figures from uploaded or local files with high-fidelity.
  2. Cropped images are saved automatically under the customized `[img_path]/[doc_name]_extracted/` directory.
  3. Output Markdown references the correct local paths of these cropped images.
  4. Automated tests verify image extraction boundaries and file-saving operations.
**Plans**: 2 plans

Plans:
- [x] 02-01: Refactor CLI `extract_pdf.py` extraction logic into shared helper functions.
- [x] 02-02: Integrate shared extraction logic into `engines/parser.py` web pipeline and UI display.

</details>

### 🚧 v2.0 Desktop Transition (In Progress)

**Milestone Goal:** Refactor the codebase from a Flask web application to a native PyQt6 desktop application with a split-pane layout, drag-and-drop batch queue, real-time log monitoring, and professional SaaS-style aesthetics.

#### Phase 3: Web Cleanup & PyQt6 Base Setup
**Goal**: Remove Flask server, routing, templates, and static directories, clean up requirements, and establish a single desktop entry point with a base PyQt6 window launcher.
**Depends on**: Phase 2
**Requirements**: CORE-09
**Success Criteria** (what must be TRUE):
  1. No Flask, Werkzeug, or HTML template assets remain in the codebase.
  2. Running `python app.py` or `python main.py` opens a clean, blank PyQt6 desktop window.
**Plans**: 1 plan

Plans:
- [x] 03-01: Remove Flask web assets and initialize PyQt6 base main window.

#### Phase 4: Split-Pane UI & Settings Panel
**Goal**: Build the main horizontal layout Split-Pane interface, scrollable configuration panel, and thread-safe native folder selection dialogs.
**Depends on**: Phase 3
**Requirements**: GUI-01, GUI-03, GUI-04
**Success Criteria** (what must be TRUE):
  1. MainWindow displays a `QSplitter` dividing the Left Panel (config/queue) and Right Panel (status/logs).
  2. Configuration options for device (CPU/GPU), threads, paths, and OCR settings are fully configurable via GUI widgets.
  3. Clicking folder selector buttons launches a native Windows `QFileDialog` on the main GUI thread.
**Plans**: 2 plans

Plans:
- [x] 04-01: Create split-pane layout and settings widget controls.
- [x] 04-02: Implement native QFileDialog, path validations, and config persistence.

#### Phase 5: Drag-and-Drop Queue & Processing Pipeline
**Goal**: Implement drag-and-drop document queueing (`QTableWidget`) and thread-safe queue updates linked to the isolated multiprocessing document parser.
**Depends on**: Phase 4
**Requirements**: GUI-02, GUI-05, CORE-10
**Success Criteria** (what must be TRUE):
  1. Multiple files can be dragged and dropped into the queue table and show a "Queued" status.
  2. Document parsing runs in a separate `multiprocessing.Process` to keep the UI fully responsive.
  3. A QThread daemon polls progress and safely logs output to a scroll-locked, colored `QPlainTextEdit` console widget.
  4. Global and individual progress bars update in real-time.
**Plans**: 2 plans

Plans:
- [ ] 05-01: Build subclassed Drag-and-Drop QTableWidget queue list.
- [ ] 05-02: Integrate isolated multiprocessing worker and QThread signal update monitor.

#### Phase 6: Design System & Styling (Impeccable)
**Goal**: Apply a premium, cohesive QSS stylesheet guided by the `impeccable` design system (clean SaaS industrial theme, Outfit/Inter typography, and subtle micro-animations).
**Depends on**: Phase 5
**Requirements**: DES-01
**Success Criteria** (what must be TRUE):
  1. Colors, margins, and borders follow a structured SaaS palette (light/neutral/ink).
  2. Hover effects on table rows, buttons, and select fields are smooth and distinct.
**Plans**: 1 plan

Plans:
- [ ] 06-01: Design and apply unified QSS styles and fonts.

#### Phase 7: Testing & Validation
**Goal**: Implement headless unit and integration tests covering the PyQt6 main window, dialogs, and progress monitoring threads.
**Depends on**: Phase 6
**Requirements**: TEST-04
**Success Criteria** (what must be TRUE):
  1. Tests run headlessly using `pytest-qt` or standard unittest mocks.
  2. Full queue flow and configuration settings are programmatically verified.
**Plans**: 1 plan

Plans:
- [ ] 07-01: Create unit and integration test suite for PyQt6 app.

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Config Path Selector & Testing Setup | v1.0 | 2/2 | Complete | 2026-05-28 |
| 2. Unified Image/Figure Cropping & OCR | v1.0 | 2/2 | Complete | 2026-05-28 |
| 3. Web Cleanup & PyQt6 Base Setup | v2.0 | 1/1 | Complete   | 2026-07-04 |
| 4. Split-Pane UI & Settings Panel | v2.0 | 0/2 | Not started | - |
| 5. Drag-and-Drop Queue & Pipeline | v2.0 | 0/2 | Not started | - |
| 6. Design System & Styling (Impeccable) | v2.0 | 0/1 | Not started | - |
| 7. Testing & Validation | v2.0 | 0/1 | Not started | - |
