# Requirements: Document Extractor

**Defined:** 2026-07-03
**Core Value:** Enable users to reliably extract high-fidelity Markdown structure and cropped figures/images from local documents using their system's full computing power (CPU/GPU) without crashing the application.

## v1 Requirements (Completed - Milestone 1)

### Configuration & Path Selection
- [x] **CONF-01**: User can launch a native Windows directory selector (Tkinter topmost) from the web configuration panel to configure `md_path` and `img_path`.
- [x] **CONF-02**: Directory selection operates asynchronously in a dedicated backend thread to prevent blocking or freezing the Flask server.
- [x] **CONF-03**: Selected directory paths are automatically validated for write accessibility and persisted to `config.json`.

### Image & Figure Extraction
- [x] **IMG-01**: Extract image cropping and OCR methods from CLI `engines/extract_pdf.py` into a unified `engines/utils.py` module.
- [x] **IMG-02**: Web parser (`engines/parser.py`) converts documents and automatically crops and saves all embedded figures to the custom `img_path`.
- [x] **IMG-03**: Embedded figures are saved in a subfolder structure matching the source document name (`[img_path]/[document_name]_extracted/[filename]`).
- [x] **IMG-04**: Generate unique filenames for cropped figures based on page numbers and incremental indices (`p{page}_fig{index}.png`).

### Testing & Verification
- [x] **TEST-01**: Restore `tests/test_config.py` with mock patches for lazy-loaded helper functions (`check_docling` and `check_torch`).
- [x] **TEST-02**: Build automated unit tests validating Tkinter topmost selector execution under multi-threaded Flask requests.
- [x] **TEST-03**: Build automated tests validating image cropping, scaling boundaries, and file-saving operations.

## v2 Requirements (Active - Milestone 2.0 Desktop Transition)

### PyQt6 Desktop Layout & Core (GUI)
- [x] **GUI-01**: Interface uses a split-pane layout (`QSplitter`) where the left panel manages parameters and the file queue, and the right panel displays progress and console logs.
- [ ] **GUI-02**: File queue supports drag-and-drop of multiple documents (`.pdf`, `.docx`, `.pptx`) and manages them in a `QTableWidget` batch queue.
- [x] **GUI-03**: Folder selection fields for `md_path` and `img_path` utilize thread-safe native `QFileDialog.getExistingDirectory(...)` selections on the main thread.
- [x] **GUI-04**: Settings panel exposes Device (CPU/GPU/Auto), thread counts, and OCR settings (Enable OCR, Tesseract exe path, and extraction language).
- [ ] **GUI-05**: Console logs stream in real-time to a read-only `QPlainTextEdit` widget with HTML level-based color highlighting and scroll-locking.

### Core App Integration (CORE)
- [x] **CORE-09**: Remove Flask routing, web views, templates, static assets, and establish a single desktop entry point (`main.py` or `app.py`).
- [ ] **CORE-10**: Deep learning extraction is run in an isolated `multiprocessing.Process` monitored by a `QThread` polling loop to ensure thread safety and keep the GUI responsive.

### Testing & Verification (TEST)
- [ ] **TEST-04**: Implement automated unit/integration tests covering PyQt6 main window interface, QFileDialog mocks, Drag & Drop table events, and QThread monitor updates.

## Out of Scope

| Feature | Reason |
|---------|--------|
| In-UI Markdown/Image Preview | Deferred to keep UI lightweight and avoid WebEngine dependencies. |
| In-UI text field path editing | Prone to typos; native selector-only restriction chosen by user in the design interview. |
| Remote Cloud Storage | Strictly a local desktop privacy-centric extraction utility. |
| Flask routing / Web Server | Replaced completely by PyQt6 desktop application. |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| GUI-01 | Phase 4 | Complete |
| GUI-02 | Phase 5 | Pending |
| GUI-03 | Phase 4 | Complete |
| GUI-04 | Phase 4 | Complete |
| GUI-05 | Phase 5 | Pending |
| CORE-09 | Phase 3 | Complete |
| CORE-10 | Phase 5 | Pending |
| TEST-04 | Phase 7 | Pending |

**Coverage:**
- Active requirements: 8 total
- Mapped to phases: 8
- Unmapped: 0 ✓

---
*Requirements defined: 2026-07-03*
*Last updated: 2026-07-03 after Milestone v2.0 transition*
