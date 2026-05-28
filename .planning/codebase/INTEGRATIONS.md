# Third-Party Integrations and System Operations (INTEGRATIONS.md)

This document provides a highly detailed specification of all external API integrations, third-party libraries, standard Python library modules, disk I/O configurations, and subprocess interfaces utilized within the **Document Extractor** application.

---

## 1. Third-Party Dependencies

The application relies on several specialized ecosystems. Below is the categorization of all major external dependencies:

### A. Document Conversion & OCR Engines
*   **docling (v2.95.0):** The core intelligence engine. Communicates with pre-trained PyTorch deep learning models to convert layout grids into logical Markdown structures.
*   **docling-core (v2.77.0) & docling-parse (v5.11.0):** Layout parser algorithms and document format validation schemas.
*   **pypdfium2 (v5.8.0):** Python bindings to PDFium for high-speed page-counting and page-range rendering.
*   **pytesseract (v0.3.13):** Interacts directly with the local Tesseract OCR engine binary (`C:\Program Files\Tesseract-OCR\tesseract.exe`) to execute full-page text extraction on scanned documents.
*   **easyocr (v1.16+ transitively):** Runs specialized machine learning characters recognition algorithms to resolve inline sub/superscripts and chemical/mathematical equations.
*   **pymupdf (fitz, v1.24+ transitively):** Leveraged within `_inject_inline_fitz_ocr` to perform direct extraction of raw vector graphic masks (`smask`) and locate surrounding word anchors to inject OCR-derived text back into the markdown.

### B. Machine Learning Infrastructure
*   **torch (v2.11.0+cu128), torchvision (v0.26.0+cu128), torchaudio (v2.11.0+cu128):** Multi-dimensional tensor structures, neural network layers, and GPU runtime models.
*   **accelerate (v1.13.0):** Hugging Face system that manages GPU/CPU load balance, dynamic model placement, and mixed-precision computation.
*   **transformers (v5.9.0):** Handles loading deep layout analysis and table segmentation neural networks.

### C. Scientific & Geometry Utilities
*   **numpy (v2.4.4) & pandas (v3.0.3):** Coordinates low-level coordinate mathematics, vector geometry, and table processing dataframes.
*   **shapely (v2.1.2) & pyclipper (v1.4.0):** Computes geometric bounding-box boundaries and spatial overlap queries.
*   **rtree (v1.4.1):** Generates 2D R-trees to speed up structural proximity analysis of document chunks.

### D. Utility & CLI Frameworks
*   **pydantic (v2.13.4) & pydantic-settings (v2.14.1):** Data models validation and environment settings parser.
*   **rich (v15.0.0):** Generates stylized logs and progress indications inside CLI versions (`extract_pdf.py`).
*   **colorlog (v6.10.1) & colorama (v0.4.6):** Generates ANSI color codes for terminal console logs.
*   **Faker (v40.19.1):** Library included for generating synthetic/mock layout test strings.

---

## 2. Standard Library Modules

The codebase leverages several standard library modules to orchestrate task operations:

*   **multiprocessing:** Creates dedicated worker processes (`multiprocessing.Process`) and inter-process communication layers (`multiprocessing.Queue`) to execute Docling document parsing in full isolation.
*   **threading:** Spawns asynchronous worker threads (`threading.Thread`) inside Flask to track the life-cycle of parsing processes without blocking the main web loop.
*   **queue (aliased as pyqueue):** Used to capture exceptions and manage task message queues inside workers.
*   **subprocess:** Executes external shell tasks, specifically the isolated CUDA check and Tesseract binary operations.
*   **os & sys:** Handles cross-platform path building, directory listing, and console UTF-8 stream adjustments.
*   **json & uuid:** Serializes configuration variables (`config.json`), and generates unique session IDs (UUIDv4) for background tasks.
*   **re:** Powers complex Regular Expression cleanups on the extracted Markdown text, removing page numbers, carriage returns, and control codes.
*   **gc:** Triggers explicit garbage collection (`gc.collect()`) after processing page chunks to force memory releases.
*   **time:** Generates timestamps for logger terminals.

---

## 3. Local System & OS Operations

Since this application is designed as a local workflow assistant, it interacts directly with the local host operating system:

### A. Desktop GUI Selector Integration (Tkinter)
The application utilizes **Tkinter** to bypass traditional HTML file uploads, allowing the user to select original system files directly in their local directories.
*   **Endpoint `/api/select-input-files`:** Instantiates a native Windows File Open dialog:
    ```python
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    file_paths = filedialog.askopenfilenames(
        title="Select Documents",
        filetypes=[("Documents", "*.pdf *.docx *.pptx"), ("All Files", "*.*")]
    )
    root.destroy()
    ```
*   **Endpoint `/api/select-folder`:** Instantiates a native folder selection dialog (`filedialog.askdirectory()`) to choose target export directories.

### B. Disk Configuration Management (`config.json`)
The application persistent variables are saved directly in the project root within `config.json`.
*   **Read Lifecycle:** Standard load configurations read properties like `device` setting, export path mapping `md_path`, and parallel process thread allocation `num_threads`.
*   **Write Lifecycle:** Dynamically saved upon user adjustments via `/api/config` REST calls, utilizing robust try-except error catching to avoid thread deadlocks.

### C. File Output Routing
*   Converted documents are written directly to the target system folder configured in `config.json`.
*   Extracted document images are written to a structured directory hierarchy under `_imagens/<filename>/` within the target directory.
*   Text is saved using standard UTF-8 stream writer:
    ```python
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(extracted_text)
    ```

---

## 4. Subprocess Interfaces

Subprocess boundaries are strictly defined to isolate heavy execution blocks:

### A. Dynamic CUDA Hardware Checking
To prevent the web server thread from locking up due to PyTorch-to-driver incompatibilities, checking CUDA capabilities is executed inside a timed subprocess:
```python
result = subprocess.run(
    [sys.executable, "-c", probe_code],
    capture_output=True, text=True, timeout=180
)
```
*   **Execution Safety:** If the driver locks up, the parent process triggers a `TimeoutExpired` exception, records the failure logs, and safely forces the system into CPU fallback mode.

### B. Tesseract CLI Execution (pytesseract)
*   Calls Tesseract CLI by targeting the absolute path executable: `C:\Program Files\Tesseract-OCR\tesseract.exe`.
*   Passes command line parameters `--psm 1` (automatic layout analysis) for full-page scans, `--psm 6` (uniform single text block) for figures, or `--psm 7` (single line text) for equation extractions.
*   Maps standard environmental variables (`TESSDATA_PREFIX`) to local system directories (defaulting to the user profile `~/.tessdata`).

---

## 5. Frontend & UI Integrations

The web interface is an optimized single-page administrative dashboard.

*   **Lucide Icons:** Integrated via dynamic script compilation (`https://unpkg.com/lucide@latest`) to render visual indicator tags (`sliders`, `play`, `history`, `terminal`, `clipboard-check`).
*   **Vanilla JS Web Controller (`static/js/main.js`):**
    *   **Asynchronous REST Requests:** Integrates custom `fetch()` triggers to manage files selection, configuration saving, conversion startups, status polling, and cancellation.
    *   **Smart AJAX Status Polling:** Once a job starts, the frontend queries the task session state every 1 second, reading current terminal logs dynamically and appending them inside the real-time extraction terminal.
    *   **Dynamic VRAM/RAM Calculator:** Dynamically recalculates estimated system RAM or VRAM footprint on the client side based on slider settings (CPU estimated at `1.5 GB` per thread; GPU fixed at `2.0 GB` for models loading).
    *   **Smart Markdown Preview Parser:** A lightweight regular expression parser built directly inside client-side JS (`parseMarkdown(md)`) that matches layout lines, bold phrases, lists, headers, inline/block code, and custom GitHub-style blockquotes (`[!NOTE]`, `[!WARNING]`, `[!IMPORTANT]`) to preview layout results in the dashboard.
