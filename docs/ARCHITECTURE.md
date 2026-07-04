# Architecture — Document Extractor

<!-- GSD-DOCS:generated -->

## Overview

Document Extractor is a PyQt6 desktop application that converts Office and PDF documents into structured Markdown. The core extraction engine runs in an isolated process to prevent blocking the Qt event loop.

---

## Component Map

```
main.py (Qt entry point)
│
└── MainWindow (QMainWindow)
    ├── [Phase 4] Split-pane layout (QSplitter)
    │   ├── Left  — file queue / drag-and-drop panel
    │   └── Right — live log console + output preview
    ├── [Phase 4] Settings panel (QDialog / QStackedWidget)
    └── [Phase 5] Worker bridge (QThread / multiprocessing.Queue)
            │
            └── engines/
                ├── parser.py       ← core orchestrator
                │   ├── load_config() / save_config()   ← R/W config.json
                │   ├── get_hardware_status()           ← CUDA probe + WMIC fallback
                │   ├── parse_document()                ← main extraction pipeline
                │   └── parser_worker()                 ← multiprocessing target
                ├── utils.py        ← OCR + image utilities
                │   ├── extract_images_with_ocr()
                │   ├── inject_ocr_into_markdown()
                │   ├── _inject_inline_fitz_ocr()       ← PyMuPDF glyph recovery
                │   └── clean_markdown()
                ├── extract_docx.py ← Word extraction
                ├── extract_pptx.py ← PowerPoint extraction
                └── extract_pdf.py  ← PDF-specific helpers
```

---

## Data Flow

```
User selects file(s)
        │
        ▼
load_config()  ← reads config.json
get_hardware_status()  ← probes CUDA via isolated subprocess (180s timeout)
        │
        ├─ device = "auto" → cuda if available, else cpu
        ├─ device = "gpu"  → cuda (fallback cpu + warning)
        └─ device = "cpu"  → cpu
        │
        ▼
parse_document(file_path)
        │
        ├─ Docling NOT installed → simulation mode (mock Markdown returned)
        │
        └─ Docling available:
               │
               ├─ PDF > 20 pages → chunked conversion (20 pages/chunk, gc.collect per chunk)
               ├─ PDF ≤ 20 pages → single converter.convert()
               └─ DOCX/PPTX/XLSX → converter.convert() with ImageRefMode.EMBEDDED
               │
               ▼
        extract_images_with_ocr()
               ├─ Large figures (≥80×80 px) → saved to img_subdir, referenced in md
               └─ Inline glyphs (<80px) → EasyOCR → Tesseract PSM 7 fallback
               │
               ▼
        inject_ocr_into_markdown()   ← substitutes <!-- image --> markers
        _inject_inline_fitz_ocr()   ← PyMuPDF pass for missed glyphs
        clean_markdown()             ← strip control chars, collapse blank lines
               │
               ▼
        Result dict: { success, text, device_used, warning, warnings }
```

---

## Hardware Detection

CUDA status is probed in a **subprocess** (`_probe_cuda_subprocess`) with a 180-second timeout. This prevents GPU driver hangs (e.g., NVIDIA Blackwell + incompatible PyTorch build) from freezing the application. Physical GPU name and VRAM are discovered via `nvidia-smi` or `wmic` as a fallback.

---

## Configuration

`config.json` is stored at the project root. It is read at extraction time and written via `save_config()` in `engines/parser.py`.

| Key | Type | Description |
|-----|------|-------------|
| `device` | string | `"auto"` / `"gpu"` / `"cpu"` |
| `md_path` | string | Absolute path for Markdown output |
| `img_path` | string | Absolute path for image output (defaults to `md_path/_imagens`) |
| `num_threads` | integer | Docling pipeline thread count |

---

## Milestones

| Milestone | Scope | Status |
|-----------|-------|--------|
| v1.0 | Flask web server proof of concept | Complete |
| v2.0 | PyQt6 desktop application | In progress |

**Active phases (v2.0):**

| Phase | Name | Status |
|-------|------|--------|
| 03 | Web cleanup & PyQt6 base setup | ✅ Complete |
| 04 | Split-pane layout & settings panel | Planned |
| 05 | Drag-and-drop queue + QThread worker | Planned |
| 06 | SaaS-style QSS theme | Planned |
| 07 | GUI headless testing | Planned |

---

## Key Design Decisions

- **Subprocess CUDA probe** — prevents GPU driver hangs from freezing the Qt event loop
- **Chunked PDF** — 20-page sliding window avoids `std::bad_alloc` on large scanned PDFs
- **Dual OCR** — EasyOCR handles sub/superscripts; Tesseract PSM 6/7 is the fallback
- **Simulation mode** — app is functional without Docling installed
- **Fusion style** — Qt Fusion theme applied at `QApplication` level for consistent cross-platform look
