# Development Guide — Document Extractor

<!-- GSD-DOCS:generated -->

This document covers the developer workflow: project layout, environment setup, adding new engines, and the conventions used throughout the codebase.

---

## Environment Setup

```bash
# Clone and create a virtual environment
git clone <your-repo-url>
cd Document-Extractor
python -m venv .venv
.venv\Scripts\activate  # Windows

# Install all dependencies
pip install -r requirements.txt
```

To work on the GUI without installing heavy ML packages (Docling, PyTorch), the app runs in **simulation mode** — extraction returns a mock Markdown string. This lets you develop and test the PyQt6 interface independently.

---

## Running the App

```bash
python main.py
```

The application uses Qt's **Fusion** style (`app.setStyle("Fusion")`), applied at startup in `main.py`.

---

## Project Layout

```
Document-Extractor/
├── main.py               # Entry point — QApplication + MainWindow
├── config.json           # Runtime config (device, paths, threads)
├── requirements.txt      # Pinned dependencies
├── run.bat               # Windows shortcut launcher
├── engines/
│   ├── parser.py         # Core: config I/O, hardware detection, extraction dispatch
│   ├── utils.py          # OCR engines, image extraction, Markdown cleanup
│   ├── extract_docx.py   # Word (.docx) format handler
│   ├── extract_pptx.py   # PowerPoint (.pptx) format handler
│   └── extract_pdf.py    # PDF-specific helpers
├── tests/
│   ├── test_config.py           # Config read/write tests
│   ├── test_parser.py           # parse_document() unit tests
│   └── test_extraction_utils.py # OCR and utility function tests
└── docs/                 # Project documentation
```

---

## Key Modules

### `engines/parser.py`

The central orchestrator. Responsibilities:
- `load_config()` / `save_config()` — read and write `config.json`
- `get_hardware_status()` — probe CUDA via isolated subprocess, fallback to `nvidia-smi` / WMIC
- `parse_document(file_path)` — main extraction pipeline (returns a result dict)
- `parser_worker(file_path, queue)` — `multiprocessing` target for off-thread extraction

### `engines/utils.py`

OCR and image utilities:
- `extract_images_with_ocr()` — extracts figures from Docling documents, runs OCR
- `inject_ocr_into_markdown()` — substitutes `<!-- image -->` placeholders
- `_inject_inline_fitz_ocr()` — PyMuPDF pass for glyphs missed by Docling
- `clean_markdown()` — removes control characters, collapses blank lines
- `sanitize_filename()` — safe filenames for OS compatibility

### `main.py`

Minimal Qt shell launcher. Current `MainWindow` is a placeholder (Phase 3). Phases 4–6 will add the split-pane layout, settings panel, and QSS theme.

---

## Adding a New Format Engine

1. Create `engines/extract_<format>.py`.
2. Implement a `extract(file_path: str, config: dict) -> dict` function returning:
   ```python
   {"success": bool, "text": str, "device_used": str, "warning": str | None, "warnings": list}
   ```
3. Register the new format in `parse_document()` in `engines/parser.py` by adding an `elif` branch based on the file extension.
4. Add tests under `tests/test_<format>.py`.

---

## Configuration

Config keys are read from `config.json` via `load_config()`. See [Configuration](CONFIGURATION.md) for the full reference.

Do **not** hardcode paths or device strings directly in engine code — always read from the config dict.

---

## Code Style

- Python 3.10+ type hints on new public functions
- Docstrings on all public functions
- No `print()` statements in engine code — use `logging.getLogger("document_extractor.<module>")`
- Constants in ALL_CAPS at module top
- No global mutable state outside `_CUDA_STATUS_CACHE` and `_easyocr_readers` (both intentional caches)

---

## Git Workflow

This project uses **isolated per-project Git** (`git init` in project root, not the parent `Programação/` directory).

```bash
# Check status
git status

# Conventional commits
git commit -m "feat(engines): add XLSX extraction engine"
git commit -m "fix(parser): handle zero-page PDF gracefully"
git commit -m "docs: update ARCHITECTURE for Phase 4"
```

**Commit message prefixes:** `feat`, `fix`, `chore`, `docs`, `test`, `refactor`

---

## Updating Dependencies

The `requirements.txt` is fully pinned. To add a dependency:

1. Install it in the virtual environment.
2. Pin the exact version: `pip show <package> | grep Version`
3. Add the pinned line to `requirements.txt` in alphabetical order.
4. Commit with `chore(deps): add <package>==x.y.z`.
