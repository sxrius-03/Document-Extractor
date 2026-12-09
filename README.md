# Document Extractor


A desktop application that converts PDF, Word (`.docx`), PowerPoint (`.pptx`) and Samsung Notes (`.sdocx`, `.spd`) files into clean Markdown, and PDFs and images into editable Word (`.docx`). Built with **PyQt6** and powered by IBM Docling for high-fidelity layout analysis.

## CLI / agentes (sem GUI)

```bash
python -m batch "C:/docs/*.pdf" --out C:/saida --json
python -m batch "C:/materiais/Calculo I" --out "C:/saida/Calculo I"
python -m batch "C:/materiais/aula.pdf" --to docx --out C:/saida-docx
```

Saída JSON no stdout, progresso NDJSON em `--progress`/`--progress-file`, códigos de saída `0/1/2`. Contrato completo em [Batch API](docs/BATCH-API.md).

## Features

- **Multi-format support** — PDF, DOCX, PPTX, Samsung Notes
- **Whole folders in, same tree out** — drop a folder, pick one with **Adicionar na Fila → Pasta…** (or pass one to the CLI), and every supported file inside it, subfolders included, is converted into a mirrored output tree
- **Two output flows** — Markdown, or editable DOCX from PDFs and images, selected at the top of the window; the DOCX keeps real Word heading styles, tables and embedded figures
- **Two engines in the DOCX flow** — `layout` (pdf2docx, PDF with selectable text, keeps the original position) and `VLM` (Granite Docling V2, scans and images), chosen per file
- **Formulas as LaTeX** — equations come out as `$$...$$` instead of being dropped
- **LaTeX accents repaired** — PDFs that store accents as separate glyphs ("fun¸ c˜ oes") are recomposed into real words ("funções")
- **Hardware-accelerated extraction** — CUDA GPU or CPU (auto-detected)
- **Chunked PDF processing** — handles large documents (>20 pages) without OOM errors
- **Image extraction** — crops and saves embedded figures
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
- Docling 2.x com presets granite_docling_v2 (`pip install docling "transformers>=5.23.0"`): optional; simulation mode activates when absent
- vLLM server (optional, much faster): `docker compose -f docker-compose.vllm.yml up -d`, then set `"vlm_engine": "api"` in `config.json`. Default engine stays in-process Transformers.
- CUDA-enabled PyTorch (optional, for GPU acceleration):
  ```bash
  pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
  ```

## Project Structure

```
Document-Extractor/
├── main.py               # PyQt6 desktop entry point
├── batch.py              # Headless CLI/API entry point
├── config_schema.py      # Shared config + format detection
├── config.json           # User configuration (device, output paths)
├── requirements.txt      # Pinned Python dependencies
├── engines/
│   ├── parser.py         # Core extraction logic, hardware detection, config I/O
│   ├── utils.py          # image extraction, Markdown cleaning
│   ├── extract_docx.py   # Word document extractor
│   ├── extract_pptx.py   # PowerPoint extractor
│   ├── to_docx.py        # PDF/image -> DOCX (layout e VLM)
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
| `docx_path` | directory path | empty (the run fails per file) | Output directory for `.docx` files (DOCX flow) |
| `img_path` | directory path | `md_path/_imagens` | Output directory for extracted images |
| `num_threads` | integer | `4` | Motor VLM: threads do accelerator no device CPU |

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — system design and component relationships
- [Batch API](docs/BATCH-API.md) — headless CLI/API for agents and scripts
- [Getting Started](docs/GETTING-STARTED.md) — installation and first run
- [Development](docs/DEVELOPMENT.md) — developer setup and contribution guide
- [Testing](docs/TESTING.md) — running and writing tests
- [Configuration](docs/CONFIGURATION.md) — full configuration reference
