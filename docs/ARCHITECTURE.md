# Architecture — Document Extractor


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
                ├── utils.py        ← figure + text utilities
                │   ├── extract_figures()               ← crops and saves figures
                │   ├── inject_figures()                ← writes the Markdown links
                │   └── clean_markdown()                ← calls the repairs below
                ├── markdown_repairs.py  ← one function per defect class
                │   ├── repair_diacritics()             ← LaTeX accents → real letters
                │   ├── unescape_html_entities()        ← &gt; → >
                │   ├── normalize_math_glyphs()         ← font assembly pieces
                │   ├── trim_runaway_latex()            ← decoder repetition
                │   ├── join_spelled_out_words()        ← words the model spells out letter by letter
                │   ├── close_latex_delimiters()        ← unclosed brace, left, begin
                │   ├── drop_orphan_marks()             ← combining mark with no base
                │   └── restore_negations()             ← ≠ recovered from the PDF
                ├── formula_fallback.py  ← last resort for broken formulas
                │   ├── is_renderable()                 ← latex2mathml as the gate
                │   ├── collect_formulas()              ← latex + page + bbox
                │   └── crop_formula()                  ← the equation as printed
                ├── extract_docx.py ← Word extraction
                ├── extract_pptx.py ← PowerPoint extraction
                └── to_docx.py      ← fluxo PDF/imagem -> DOCX (sem Qt)
                    ├── route_for()             ← layout ou ocr, por arquivo
                    ├── convert_layout()        ← pdf2docx (PDF com texto)
                    ├── convert_with_docling()  ← VLM Granite Docling V2, blocos de 20 paginas
                    ├── append_docling()        ← Docling -> estilos do Word
                    └── convert_to_docx()       ← grava em temporario, troca no fim
```

`batch.py` (API e CLI, sem Qt) e `pipeline.py` (runner da GUI) escolhem o fluxo
com `flow` (`md` ou `docx`) e levam o mesmo contrato de eventos aos dois.

---

## Dois fluxos, dois motores

- **Fluxo Markdown** (`md`): documento → `.md`, com imagens recortadas em
  `imagens/`. É o fluxo original e não mudou de comportamento.
- **Fluxo PDF → DOCX** (`docx`): PDF ou imagem → `.docx` editável.
  - **Motor layout** (`pdf2docx`): PDF com texto em todas as páginas. Preserva
    posição e fonte.
  - **Motor VLM** (Granite Docling V2): imagem, ou PDF com alguma página sem texto. Monta o
    `.docx` com `python-docx` a partir do documento do pipeline VLM.

O motor é decidido por arquivo e sai no evento `engine` (`layout` ou `ocr`).
A GUI mostra esse valor na coluna Motor.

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
        extract_figures()
               ├─ Large figures (≥80×80 px) → saved to img_subdir, referenced in md
               └─ Anything smaller → dropped (no OCR: it only produced noise)
               │
               ▼
        inject_figures()             ← substitutes <!-- image --> markers
        clean_markdown()             ← control chars, blank lines, then repair_markdown()
        _restore_negations_from_pdf()← re-reads the PDF to place every ≠
        replace_unrenderable_formulas() ← whatever still fails validation
               └─ crops that region of the page and links the image instead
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
| `docx_path` | string | Absolute path for DOCX output (fluxo `docx`); vazio falha por arquivo |
| `img_path` | string | Absolute path for image output (defaults to `md_path/_imagens`) |
| `num_threads` | integer | Motor VLM: threads do accelerator no device CPU |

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
- **No crop OCR**: reading text off figure crops returned noise ("Jy", "fOr TG, 6)"); equations come from the VLM as LaTeX inside DocLang
- **Simulation mode** — app is functional without Docling installed
- **Fusion style** — Qt Fusion theme applied at `QApplication` level for consistent cross-platform look
