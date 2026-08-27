# Document Extractor


A desktop application that converts PDF, Word (`.docx`), PowerPoint (`.pptx`), Excel (`.xlsx`) and Samsung Notes (`.sdocx`, `.spd`) files into clean Markdown. Built with **PyQt6** and powered by IBM Docling for high-fidelity layout analysis.

## Features

- **Multi-format support** — PDF, DOCX, PPTX, XLSX
- **Whole folders in, same tree out** — drop a folder (or pass one to the CLI) and every supported file inside it, subfolders included, is converted into a mirrored output tree
- **Formulas as LaTeX** — equations come out as `$$...$$` instead of being dropped
- **LaTeX accents repaired** — PDFs that store accents as separate glyphs ("fun¸ c˜ oes") are recomposed into real words ("funções")
- **Hardware-accelerated extraction** — CUDA GPU or CPU (auto-detected)
- **OCR pipeline** — EasyOCR + Tesseract fallback for inline formulas and scanned text
- **Chunked PDF processing** — handles large documents (>20 pages) without OOM errors
- **Image extraction** — crops and saves embedded figures; embeds OCR text into Markdown
- **Configurable output** — user-defined Markdown and image output directories
- **Simulation mode** — functional without Docling installed (useful for UI development)

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python main.py
```

## Requirements

- Python 3.10+
- PyQt6
- Docling (`pip install docling`) — optional; simulation mode activates when absent
- CUDA-enabled PyTorch (optional, for GPU acceleration):
  ```bash
  pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
  ```
- Tesseract OCR (optional, for image-level text extraction):
  - Windows: install to `C:\Program Files\Tesseract-OCR\tesseract.exe`

## Project Structure

```
Document-Extractor/
├── main.py               # PyQt6 desktop entry point
├── config.json           # User configuration (device, output paths)
├── requirements.txt      # Pinned Python dependencies
├── engines/
│   ├── parser.py         # Core extraction logic, hardware detection, config I/O
│   ├── utils.py          # OCR utilities, image extraction, Markdown cleaning
│   ├── extract_docx.py   # Word document extractor
│   ├── extract_pdf.py    # PDF-specific extraction helpers
│   ├── extract_pptx.py   # PowerPoint extractor
│   └── extract_pdf.py    # Shared PDF helpers
├── tests/
│   ├── test_config.py    # Configuration load/save tests
│   ├── test_parser.py    # Parser unit tests
│   └── test_extraction_utils.py  # Utility function tests
└── docs/                 # Project documentation
```

## Configuration

Runtime behavior is controlled via `config.json`:

| Key | Values | Default | Description |
|-----|--------|---------|-------------|
| `device` | `"auto"`, `"gpu"`, `"cpu"` | `"auto"` | Hardware acceleration target |
| `md_path` | directory path | file's directory | Output directory for `.md` files |
| `img_path` | directory path | `md_path/_imagens` | Output directory for extracted images |
| `num_threads` | integer | `4` | Docling pipeline thread count |

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — system design and component relationships
- [Getting Started](docs/GETTING-STARTED.md) — installation and first run
- [Development](docs/DEVELOPMENT.md) — developer setup and contribution guide
- [Testing](docs/TESTING.md) — running and writing tests
- [Configuration](docs/CONFIGURATION.md) — full configuration reference
