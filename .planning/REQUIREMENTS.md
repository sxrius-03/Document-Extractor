# Requirements: Document Extractor

**Defined:** 2026-05-27
**Core Value:** Enable users to reliably extract high-fidelity Markdown structure and cropped figures/images from local documents using their system's full computing power (CPU/GPU) without crashing the application.

## v1 Requirements

### Configuration & Path Selection

- [ ] **CONF-01**: User can launch a native Windows directory selector (Tkinter topmost) from the web configuration panel to configure `md_path` and `img_path`.
- [ ] **CONF-02**: Directory selection operates asynchronously in a dedicated backend thread to prevent blocking or freezing the Flask server.
- [ ] **CONF-03**: Selected directory paths are automatically validated for write accessibility and persisted to `config.json`.

### Image & Figure Extraction

- [ ] **IMG-01**: Extract image cropping and OCR methods from CLI `engines/extract_pdf.py` into a unified `engines/utils.py` module.
- [ ] **IMG-02**: Web parser (`engines/parser.py`) converts documents and automatically crops and saves all embedded figures to the custom `img_path`.
- [ ] **IMG-03**: Embedded figures are saved in a subfolder structure matching the source document name (`[img_path]/[document_name]_extracted/[filename]`).
- [ ] **IMG-04**: Generate unique filenames for cropped figures based on page numbers and incremental indices (`p{page}_fig{index}.png`).

### Testing & Verification

- [ ] **TEST-01**: Restore `tests/test_config.py` with mock patches for lazy-loaded helper functions (`check_docling` and `check_torch`).
- [ ] **TEST-02**: Build automated unit tests validating Tkinter topmost selector execution under multi-threaded Flask requests.
- [ ] **TEST-03**: Build automated tests validating image cropping, scaling boundaries, and file-saving operations.

## v2 Requirements

### Output Customization

- **OUT-01**: User can customize figure crop resolution (DPI scaling) and output format (JPEG vs PNG).
- **OUT-02**: Drag-and-drop web folder picker with server-side validation.

## Out of Scope

| Feature | Reason |
|---------|--------|
| HTML5 Browser Directory Picker | Limited file system access on local files; native Tkinter dialog is superior for local desktop applications. |
| In-UI text field path editing | Prone to typos; native selector-only restriction chosen by user in the design interview. |
| Remote Cloud Storage | Strictly a local desktop privacy-centric extraction utility. |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| CONF-01 | Phase 1 | Pending |
| CONF-02 | Phase 1 | Pending |
| CONF-03 | Phase 1 | Pending |
| TEST-01 | Phase 1 | Pending |
| TEST-02 | Phase 1 | Pending |
| IMG-01 | Phase 2 | Pending |
| IMG-02 | Phase 2 | Pending |
| IMG-03 | Phase 2 | Pending |
| IMG-04 | Phase 2 | Pending |
| TEST-03 | Phase 2 | Pending |

**Coverage:**
- v1 requirements: 10 total
- Mapped to phases: 10
- Unmapped: 0 ✓

---
*Requirements defined: 2026-05-27*
*Last updated: 2026-05-27 after initial definition*
