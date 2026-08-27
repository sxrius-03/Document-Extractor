# Stack Research

**Domain:** Desktop Document Parser & Layout Extractor
**Researched:** 2026-07-03
**Confidence:** HIGH

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| **Python** | 3.12 / 3.14 | Runtime Environment | High-level language with massive library support for Deep Learning, OCR, and GUI development on Windows. |
| **PyQt6** | 6.11.0 | Desktop GUI Framework | Standard industry choice for robust desktop apps; offers high performance, modern widgets, hardware-accelerated rendering, and native OS looks (Fusion Style). |
| **IBM Docling Engine** | 2.95.0 | Layout & Structure Parsing | State-of-the-art layout analysis engine that converts complex PDFs, tables, and files into rich Markdown structures. |
| **PyTorch** | 2.11.0+cu128 | Deep Learning Backend | PyTorch provides the mathematical and tensor execution backend for Docling and EasyOCR, with CUDA 12.8 support for hardware acceleration. |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| **python-docx** | 1.2.0 | Word Processing | Used to parse and extract text/tables from `.docx` files. |
| **python-pptx** | 1.0.2 | PowerPoint Processing | Used to parse and extract text/layouts from `.pptx` presentations. |
| **openpyxl** | 3.1.5 | Excel Reader/Writer | Used to parse and format tabular data from `.xlsx` files. |
| **xlsxwriter** | 3.2.9 | High-Performance Excel Writer | Used to export extracted tables with styling directly to `.xlsx`. |
| **pytesseract** | 0.3.13 | Fallback OCR | Wrapper for Tesseract CLI, used for full-page Portuguese (`por`) fallback extraction on low-resolution scanned documents. |
| **easyocr** | 1.7.2 | Inline OCR | High-accuracy inline OCR, optimal for recognizing math subscripts, superscripts, and small font bounds. |
| **pypdfium2** | 5.8.0 | PDF Render & Queries | High-performance PDF library used to retrieve page counts, page sizes, and render PDF pages for thumbnail previews. |
| **accelerate** | 1.13.0 | Hardware Orchestration | Hugging Face library used for managing model weight loading and hardware distribution. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| **PyInstaller** | Executable Packaging | Packages the PyQt6 application and dependencies into a single, standalone Windows `.exe`. Configure `.spec` file to include Qt DLLs and PyTorch runtime components. |
| **pytest-qt** | GUI Unit Testing | Simulates GUI events (clicks, drags, keyboard input) and handles event loop execution safely during test runs. |
| **black / flake8** | Code Quality | Linters and formatters to maintain PEP 8 compliance for clean desktop code. |

## Installation

```bash
# Core
pip install PyQt6==6.11.0 docling==2.95.0 torch==2.11.0+cu128 torchvision==0.26.0+cu128 --extra-index-url https://download.pytorch.org/whl/cu128

# Supporting
pip install python-docx==1.2.0 python-pptx==1.0.2 openpyxl==3.1.5 xlsxwriter==3.2.9 pytesseract==0.3.13 easyocr==1.7.2 pypdfium2==5.8.0

# Dev dependencies
pip install pytest pytest-qt pyinstaller
```

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| **PyQt6** | **PySide6** | PySide6 is developed by the official Qt Project and features LGPL licensing, making it preferable if strict commercial closed-source distribution rules are required without commercial licenses. |
| **PyQt6** | **Tauri / Electron** | Best if the UI requires HTML5/CSS3 custom web designs. However, for a PyTorch/Docling project, using a web wrapper requires spinning up a separate Python sidecar process for model execution, creating massive memory overhead and complex IPC serialization. |
| **EasyOCR** | **Tesseract OCR (Only)** | If system RAM is extremely constrained and GPU acceleration is unavailable, using only Tesseract OCR is faster and uses virtually zero VRAM compared to EasyOCR's deep learning models. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| **Flask (3.1.3), Werkzeug, Jinja2, blinker, itsdangerous** | These web-server dependencies bloat the project size, expose open local network ports, and add unnecessary server lifecycle complexity to a local desktop application. | Native PyQt6 client application structure. |
| **pyqt6-tools** | The `pyqt6-tools` package is outdated and suffers from severe dependency resolution conflicts on Python 3.10+. | Standalone Qt Designer or programmatic Python layouts. |
| **websockets** | Web socket connections were used for real-time progress streaming to the web client. PyQt6 applications run locally and do not need network sockets for communication. | Native Qt signals (`pyqtSignal`) and multiprocessing queues. |
| **Tkinter topmost wrappers** | Previously used to display native directory pickers without blocking the Flask thread; unsafe and causes thread collision issues in Qt. | Native `QFileDialog` widgets within PyQt6. |

## Stack Patterns by Variant

**If NVIDIA GPU is available:**
- Use PyTorch with CUDA acceleration (`device='cuda'`)
- Because layout analysis, deep learning OCR (EasyOCR), and table reconstruction run 10x-50x faster, avoiding thread hangs during processing.

**If only CPU is available:**
- Use PyTorch in CPU mode (`device='cpu'`)
- Because it allows the application to run on lower-spec hardware without dedicated GPU resources, although execution time will increase.

**If Drag & Drop is needed:**
- Use native Qt event overrides (`setAcceptDrops(True)`, `dragEnterEvent`, and `dropEvent`)
- Because PyQt6 handles Drag & Drop natively via MIME data formats (`text/uri-list`) and does not require any external packages.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| `PyQt6==6.11.0` | `Python@3.12` / `Python@3.14` | Stable UI runtime on Windows 10/11. |
| `torch==2.11.0+cu128` | `CUDA@12.8` | Supports hardware acceleration on Nvidia Blackwell and Ada Lovelace architectures. |
| `easyocr==1.7.2` | `torch==2.11.0+cu128` | Requires compatible Torch version to share CUDA device configurations. |
| `pytesseract==0.3.13` | `Tesseract OCR (System CLI)` | System must have `tesseract.exe` installed locally and added to System PATH (or explicitly defined in configuration). |

## Sources

- [PROJECT.md](file:///D:/Programação/Projetos/Programas/Document-Extractor/.planning/PROJECT.md) — Document Extractor context and requirements.
- [PyPI](https://pypi.org) — Verified latest packages for PyQt6 (6.11.0), EasyOCR (1.7.2), and pytesseract (0.3.13).
- [PyQt6 Documentation](https://www.riverbankcomputing.com/static/Docs/PyQt6/) — Verified native Drag and Drop APIs (`QMimeData`, `QDrag`).
- [PyTorch Wheels](https://download.pytorch.org/whl/cu128) — Verified PyTorch CUDA 12.8 package strings.

---
*Stack research for: Desktop Document Parser & Layout Extractor*
*Researched: 2026-07-03*
