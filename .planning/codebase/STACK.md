# Technology Stack (STACK.md)

This document provides a highly detailed specification of the technology stack, frameworks, tools, engines, and hardware acceleration mechanisms employed in the **Document Extractor** application.

---

## 1. Core Language and Runtime Environment

*   **Programming Language:** Python 3.x (compiled/run with UTF-8 encoding support).
*   **Operating System Bindings:** Windows-optimized runtime configurations.
    *   To handle standard output encoding constraints in Windows consoles, the codebase dynamically reconfigures console output streams:
        ```python
        import sys
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        ```
    *   Integrates Windows-specific APIs using `pywin32` (build 311) to manage native sub-allocations and system-level operations.

---

## 2. Web Application Framework

The user-facing controls and background task management are driven by a lightweight, local web server architecture.

*   **Flask (v3.1.3):** Serves as the primary web server hosting API endpoints and managing local client interactions. Flask runs bound to the local loopback interface (`127.0.0.1:5000`).
*   **Werkzeug (v3.1.8):** Provides the WSGI utility library, route matching, and secure file handling helpers (e.g., `secure_filename`).
*   **Jinja2 (v3.1.6):** Templating engine utilized to serve the single-page application dashboard index (`templates/index.html`).
*   **Blinker (v1.9.0):** Provides fast, template-level custom signaling support within the Flask application lifecycle.

---

## 3. Core Document Extraction & Layout Engines

The application implements a multi-tiered document conversion strategy to process text, layouts, images, and tables.

### A. IBM Docling Engine (v2.95.0)
The absolute cornerstone of the document extraction pipeline. Docling parses complex, unstructured documents (PDF, Word, PowerPoint) into structured layouts.
*   **Docling Core (v2.77.0) & Docling Slim (v2.95.0):** Underpinning models and schemas representing layout parsing, coordinate geometry, and structural hierarchies.
*   **Docling IBM Models (v3.13.2) & Docling Parse (v5.11.0):** Deep learning and algorithmic pipelines designed to perform document layout analysis, table structural layout classification, and document element zoning.

### B. Supplementary Document Parsers
*   **PyPDFium2 (v5.8.0):** High-speed PDF processing utility wrapping PDFium. Used for pre-extraction metadata checks (e.g., page count checks) to determine chunked execution paths.
*   **python-docx (v1.2.0):** Raw text and structure extraction engine for Microsoft Word documents (`.docx`, `.doc`).
*   **python-pptx (v1.0.2):** Text and slide layout parsing engine for Microsoft PowerPoint presentations (`.pptx`, `.ppt`).
*   **openpyxl (v3.1.5) & xlsxwriter (v3.2.9):** Excel table manipulation and extraction libraries supporting spreadsheet formatting.

---

## 4. Machine Learning & Hardware Acceleration

To perform high-fidelity visual layout parsing and OCR, the application depends on deep neural networks accelerated by GPU processing.

*   **PyTorch (v2.11.0+cu128):** The foundational tensor computation and deep learning framework. The stable build is explicitly compiled with **CUDA 12.8** support for optimal acceleration on modern NVIDIA GPUs.
*   **Hugging Face Accelerate (v1.13.0):** Simplifies multi-threaded CPU/GPU coordination, memory distribution, and mixed-precision model inference inside Docling.
*   **Hugging Face Transformers (v5.9.0) & Tokenizers (v0.22.2):** Used to load pre-trained vision-language models for document zoning, layout analysis, and semantic understanding.
*   **Safetensors (v0.7.0):** Ensures safe and efficient zero-copy loading of deep learning weights directly from disk into CPU/GPU memory.

---

## 5. Optical Character Recognition (OCR) Engines

When electronic documents contain embedded text with corrupted encodings, or when processing scanned images, the app utilizes double-layered OCR systems.

*   **EasyOCR (v1.16+ transitively):** Integrated specifically for **inline extraction** of micro-images (e.g., chemical formulas like $\text{H}_2\text{O}$ or molecular ions like $\text{Ca}^{2+}$). EasyOCR is configured to run specialized geometry analysis on segmented sub-images.
*   **pytesseract (Tesseract OCR wrapper) & Tesseract-OCR CLI:** Utilized as a full-page document backup. When a document's character corruption ratio matches or exceeds the threshold (`OCR_BROKEN_THRESH = 0.05`), pytesseract translates the pages into structured text using Tesseract's Portuguese language pack (`por`).

---

## 6. Spatial Geometry & Scientific Libraries

Advanced geometric sorting is needed to re-sequence text bounding boxes and layout fragments back into standard human reading order.

*   **NumPy (v2.4.4):** Conducts low-level matrix math on bounding-box coordinates and pixel arrays.
*   **Pandas (v3.0.3):** Organizes tabular structures parsed from complex PDF tables prior to rendering as Markdown grids.
*   **SciPy (v1.17.1):** Supports mathematical filtering and optimization in multi-dimensional space.
*   **Shapely (v2.1.2) & PyClipper (v1.4.0):** Geometric intersection, buffering, and polygon clipping systems used to group adjacent layout fragments.
*   **Rtree (v1.4.1):** A high-performance spatial index for fast 2D boundary collision queries during element sequencing.
*   **NetworkX (v3.6.1):** Assists in calculating structured layout tree hierarchies.

---

## 7. Syntax Parsing & AST Parsing

To support code blocks embedded within technical documents:
*   **Tree-Sitter (v0.25.2):** Provides high-speed incremental Abstract Syntax Tree (AST) parsing.
*   **Language-Specific Grammar Packs:** Bundles parser structures for multiple developer ecosystems to clean and identify nested scripts:
    *   `tree-sitter-c` (v0.24.2)
    *   `tree-sitter-python` (v0.25.0)
    *   `tree-sitter-javascript` (v0.25.0)
    *   `tree-sitter-typescript` (v0.23.2)

---

## 8. Concurrency, Process Isolation & Resource Safety

Due to the intensive RAM and VRAM footprint of deep learning pipelines, system resources are strictly isolated.

*   **Multiprocessing Engine (`multiprocessing`):** Document conversion runs in an isolated subprocess (`multiprocessing.Process`) utilizing a thread-safe `multiprocessing.Queue` to stream results. This prevents library crashes (like segmentation faults in PyTorch or Docling C++ binaries) from crashing the parent Flask server. It also allows immediate, clean process termination during user cancellations, freeing occupied VRAM/RAM instantly.
*   **Threading Backend (`threading.Thread`):** Spawns asynchronous worker threads in the Flask backend to monitor the isolated conversion processes without freezing the Flask main thread.
*   **Filelock (v3.29.0):** Process-safe file locking mechanism to guard parallel read/writes on critical files like `config.json`.
*   **Psutil (v7.2.2):** Used for monitoring system RAM and process structures.
*   **Mpire (v2.10.2) & Multiprocess (v0.70.19):** Advanced multiprocessing utilities providing multi-core data processing pools.

---

## 9. Performance & Resource Optimizations

The application implements three major optimization strategies to guarantee stability under high load:

1.  **Constrained Pipeline Batch Sizes:** To avoid GPU Out-Of-Memory (OOM) situations, the PDF pipeline settings in `engines/parser.py` are explicitly throttled:
    ```python
    pipeline_opts.layout_batch_size = 1
    pipeline_opts.table_batch_size = 1
    pipeline_opts.ocr_batch_size = 1
    ```
2.  **Chunked Document Processing for Large Files:** When a PDF document exceeds 20 pages, the engine bypasses monolithic document parsing. It leverages PyPDFium2 to count total pages, splits the document, and converts pages in sequential chunks of 20. It runs explicit garbage collection (`gc.collect()`) and PyTorch CUDA cache evacuation (`torch.cuda.empty_cache()`) after each chunk to prevent C++ level allocator memory allocation crashes (`std::bad_alloc`).
3.  **Dynamic CUDA Probing Subprocess:** Probing PyTorch CUDA capabilities directly in the main thread can hang the server if the active GPU driver is incompatible with the installed PyTorch build (e.g., Blackwell GPUs). The system runs this diagnostic in a separate subprocess with a strict 180-second timeout, falling back gracefully to CPU if a hang is detected.
