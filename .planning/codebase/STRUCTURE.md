# Document Extractor — Codebase Structure Map

This document outlines the detailed folder layout, file-level responsibilities, function definitions, interface endpoints, and runtime entrypoints of the Document Extractor.

---

## 1. Complete Directory Layout

Below is the directory tree of the Document Extractor workspace:

```text
Document-Extractor/
│
├── config.json                     # Persistent global pipeline configurations (JSON)
├── app.py                          # Flask web application entrypoint & task coordinator
├── requirements.txt                # System-wide python dependency manifest
│
├── engines/                        # Document parsing and layout extraction engines
│   ├── __init__.py                 # Package initializer
│   ├── parser.py                   # core parser library and multiprocessing worker
│   ├── extract_pdf.py              # specialized batch PDF extractor (Fase 1-3 OCR engine)
│   ├── extract_docx.py             # specialized batch Word (.docx/.doc) extractor
│   └── extract_pptx.py             # specialized batch PowerPoint (.pptx/.ppt) extractor
│
├── static/                         # Frontend asset directories
│   ├── css/
│   │   └── style.css               # Core styling definitions (custom theme & components)
│   └── js/
│       └── main.js                 # Frontend SPA state manager, poller, & API bridge
│
└── templates/                      # Flask HTML view templates
    └── index.html                  # Main application Dashboard UI
```

---

## 2. Key Component Deep Dive

### A. Core Server Coordination (`app.py`)
This file is the operational heart of the application, serving as the web API layer and background task manager.

* **Task Session Store (`TASKS`):** An in-memory database tracking the state of active and completed extraction pipelines. The task dictionary structure is:
  ```json
  {
    "status": "processing | completed | failed",
    "progress": 0,          // Integer percentage 0 to 100
    "message": "Status description string",
    "result": {
      "text": "",          // Empty string (text returned is saved directly to file to prevent bandwidth lag)
      "device_used": "cpu | cuda",
      "warning": "Optional pipeline warning details",
      "saved_path": "Absolute path to the created markdown file"
    },
    "cancel_requested": false,
    "logs": [ "list of timestamped execution trace strings" ]
  }
  ```
* **Desktop integration via Tkinter:** Endpoints `/api/select-input-files` and `/api/select-folder` bypass standard browser restrictions by initializing local Tkinter UI dialogs (`filedialog.askopenfilenames` / `filedialog.askdirectory`) in a separate, topmost foreground thread, returning local paths.
* **Key API Routing Interfaces:**
  * `GET /`: Serves the HTML5 dashboard (`index.html`).
  * `GET | POST /api/config`: Reads and writes config variables in `config.json`. Validates device selection, updates CPU thread preferences, and performs immediate hardware diagnostics (fresh probe on GET, cached results on POST to ensure rapid response).
  * `POST /api/process-local-file`: Initiates the pipeline by spinning a dedicated background thread (`async_parse_task`). Returns the `task_id` instantly.
  * `GET /api/status/<task_id>`: Returns the detailed task status dictionary (logs, progress, output file path) for real-time terminal rendering.
  * `POST /api/cancel/<task_id>`: Flags the task as cancelled.

---

### B. Core Parser Engine (`engines/parser.py`)
Encapsulates all interaction with PyTorch and the IBM Docling engine. It is loaded defensively and designed to run safely inside child processes.

* **Lazy Library Resolution (`check_docling` / `check_torch`):** Functions check module availability dynamically inside `try/except` blocks, setting `_DOCLING_AVAILABLE` and `_TORCH_AVAILABLE` global flags. This allows the system to boot smoothly and enter simulation mode even if heavy machine-learning libraries are missing.
* **Safe CUDA Subprocess Probing (`_probe_cuda_subprocess`):** Prevents hard interpreter hangs on Windows machines with driver mismatches (e.g. Blackwell GPUs). It launches a secondary python subprocess running `torch.cuda.is_available()`, device names, and VRAM query calls inside a timed executor (`timeout=180` seconds).
* **Chunked Large PDF Extraction:** To prevent `std::bad_alloc` or OOM crashes, `parse_document()` monitors page sizes using `pypdfium2`. If a PDF exceeds 20 pages, it splits the document into smaller 20-page chunks, converts them independently, executes `gc.collect()`, flushes the VRAM cache (`torch.cuda.empty_cache()`), and joins the final markdown strings.
* **Mock Engine Fallback:** If `docling` is unavailable, `parse_document()` generates high-fidelity mock Markdown text that visually details system hardware diagnostics and step-by-step terminal instructions to configure PyTorch and Docling.
* **Multiprocessing Worker (`parser_worker`):** Receives target paths, resolves extraction, and places final result dictionaries back into the multiprocessing IPC Queue (`multiprocessing.Queue`).

---

### C. Specialized Batch Extractors (`engines/extract_*.py`)
These are standalone engines designed for headless batch processing across massive document folders.

#### 1. `engines/extract_pdf.py` (Advanced PDF pipeline)
An extremely robust extraction engine that provides full OCR coverage across scanned files or documents with corrupt text layers:
* **Encoding Corruption Diagnostic (`needs_ocr`):** Calculates a `"broken character ratio"` (`_broken_char_ratio`) in characters. If unrecognized symbols (``, `?`) exceed 5% of the text block, it falls back to a page-by-page OCR pass using **pytesseract** (`ocr_pdf_pytesseract`).
* **Subscript/Superscript Image-OCR (`_ocr_inline_easyocr`):** Captures small inline formula images, applies **EasyOCR**, and evaluates the vertical baseline position (`y_top`, `y_bot`) relative to standard bounds to map inline text segments into standard Unicode sub/superscript tables (`_SUB_SAFE` / `_SUP_SAFE`).
* **Mask Gliph OCR via PyMuPDF (`_inject_inline_fitz_ocr`):** Parses the PDF using PyMuPDF (fitz). It extracts small opacity masking channels (`smask`), runs OCR, and injects the extracted characters back into the markdown layout near matching anchor words.
* **Image OCR Mapping:** Extracts page-bound figures via Docling's `generate_picture_images`, performs Tesseract OCR blocks, and injects the results back into standard `<!-- image -->` placeholders using `inject_ocr_into_markdown`.

#### 2. `engines/extract_docx.py` (Word Extractor)
Parses Word files (`.docx` and `.doc`) by feeding them through Docling's converter, generating standardized markdown files containing fiches de référence (headers) and tables.

#### 3. `engines/extract_pptx.py` (PowerPoint Extractor)
Loads presentations (`.pptx` and `.ppt`) through Docling, converts slides to clean markdown tables and bullet hierarchies, and outputs files with structural metadata tags.

---

### D. SPA User Interface (`templates/index.html` & `static/css/style.css`)
Provides a sleek, responsive dark-themed dashboard.
* **Dashboard Layout:** Utilizes CSS variables and custom flex/grid configurations to map a three-panel interface: sidebar upload zone, extraction terminal output, and markdown result viewer.
* **Segmented Hardware Selector:** Visual selection UI for AUTO, CPU, and GPU modes.
* **System Architecture Diagnostics:** Live table indicating PyTorch loading states, active CUDA device details, and detailed CUDA traceback screens on boot/probe crashes.
* **Dynamic Terminal:** Real-time console that pipes backend task logs with green monospace typography and automatic scrolling.

---

### E. Frontend State Manager (`static/js/main.js`)
Coordinates the application logic on the browser side.

* **Client-Side State:**
  ```javascript
  let currentConfig = { device: "auto" };
  let hardwareDiagnostics = { ... };
  let recentExtractions = []; // Stores completed task metadata
  let activeExtractionId = null;
  let pendingFiles = []; // Array of files currently queued
  ```
* **Dynamic Resource Calculations (`updateMemoryCostHint`):** Calculates system memory requirements dynamically to inform the user before starting heavy conversion jobs:
  * **CPU Mode:** Multiplies thread sliders by `1.5 GB` RAM.
  * **GPU Mode:** Evaluates CUDA parameters and displays a static `~2.0 GB` VRAM prediction block (required for loaded layout AI models), mapping local GPU VRAM availability metrics.
* **Task Polling Loop (`pollStatus`):** Executes HTTP GET status requests every 1000ms. If a task finishes, it updates UI sidebar items, stops loading states, saves output file paths, and renders the success card. If it crashes, it outputs the stack traceback to the error console.
* **Safe Cancellation Handler (`cancelExtractionBtn`):** Sends a POST request to `/api/cancel/<task_id>`, transforming button UI states into loading triggers while waiting for the background multiprocessing worker to terminate.

---

## 3. Application Entrypoints

### A. Web Server Execution (GUI Mode)
To run the server locally, install dependencies from `requirements.txt` and launch `app.py`:
```bash
# In the project root directory
python app.py
```
* **Host:** `127.0.0.1` (localhost binding)
* **Port:** `5000`
* **Access URL:** [http://127.0.0.1:5000](http://127.0.0.1:5000)
* **Process Model:** Single-process Flask debug loop spawning concurrent daemon threads and isolated sub-processes.

### B. CLI Batch Extraction (Headless Mode)
To process folders containing hundreds of files directly from the command line, run the batch script files:
```bash
# Batch extract all PDFs inside 'engines/pdfs/' to 'engines/md_out/'
python engines/extract_pdf.py

# Batch extract all Word docs inside 'engines/docs/' to 'engines/md_out_docx/'
python engines/extract_docx.py

# Batch extract all PowerPoint slides inside 'engines/pptxs/' to 'engines/md_out_pptx/'
python engines/extract_pptx.py
```
