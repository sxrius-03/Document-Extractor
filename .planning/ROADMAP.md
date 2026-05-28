# Roadmap: Document Extractor

## Overview

This roadmap lays out the path to unifiying the image/figure cropping capabilities of the command-line utility into the web application, while ensuring robust Windows path configurations and a comprehensive automated testing framework.

## Phases

- [x] **Phase 1: Config Path Selector & Testing Setup** - Implement multi-threaded Tkinter folder picker and restore the test suite.
- [x] **Phase 2: Unified Image/Figure Cropping & OCR Integration** - Refactor CLI extraction to shared utilities and integrate with Flask.

## Phase Details

### Phase 1: Config Path Selector & Testing Setup
**Goal**: Implement a robust Windows-compatible multi-threaded Tkinter folder picker within Flask, and restore/build the automated testing suite for config/UI interactions.
**Mode**: mvp
**Depends on**: Nothing
**Requirements**: CONF-01, CONF-02, CONF-03, TEST-01, TEST-02
**Success Criteria** (what must be TRUE):
  1. User can click a directory button in the web config panel and natively pick a local path using the Windows folder dialog.
  2. Flask server does not hang or freeze during native folder dialog operations.
  3. Chosen directory paths are validated for write accessibility and persisted to `config.json`.
  4. Automated config unit tests are restored and run successfully without external deep learning library dependecy errors.
**Plans**: 2 plans

Plans:
- [x] 01-01: Safe topmost Tkinter directory selection integration inside Flask thread pool.
- [x] 01-02: Restoration of PyTorch/Docling mocks and config automated tests suite.

### Phase 2: Unified Image/Figure Cropping & OCR Integration
**Goal**: Refactor the CLI extraction logic into a shared module and integrate it into the web parser (`engines/parser.py`) so that document conversions automatically crop, save, and OCR figures to the configured `img_path`.
**Mode**: mvp
**Depends on**: Phase 1
**Requirements**: IMG-01, IMG-02, IMG-03, IMG-04, TEST-03
**Success Criteria** (what must be TRUE):
  1. Document parser extracts and crops figures from uploaded or local files with high-fidelity.
  2. Cropped images are saved automatically under the customized `[img_path]/[doc_name]_extracted/` directory.
  3. Output Markdown references the correct local paths of these cropped images.
  4. Automated tests verify image extraction boundaries and file-saving operations.
**Plans**: 2 plans

Plans:
- [ ] 02-01: Refactor CLI `extract_pdf.py` extraction logic into shared helper functions.
- [ ] 02-02: Integrate shared extraction logic into `engines/parser.py` web pipeline and UI display.

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Config Path Selector & Testing Setup | 2/2 | Completed | 2026-05-28 |
| 2. Unified Image/Figure Cropping & OCR Integration | 0/2 | Not started | - |
