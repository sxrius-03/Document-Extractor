# Codebase Conventions

This document outlines the code style guidelines, naming conventions, Flask routing patterns, error handling design, and configuration structure for the `Document-Extractor` application. Developers should strictly adhere to these conventions to maintain codebase consistency, readability, and reliability.

---

## 1. Code Styling & Formatting

### 1.1 Python (Backend)
- **Standard**: Follows **PEP 8** specifications.
- **Indentation**: 4 spaces per indentation level.
- **Line Length**: Max 120 characters to accommodate modern high-resolution displays while maintaining readable diffs.
- **Imports**:
  - Grouped in the standard order:
    1. Standard library imports (e.g., `os`, `json`, `uuid`, `threading`, `time`, `multiprocessing`).
    2. Third-party library imports (e.g., `flask`, `werkzeug`).
    3. Local application/library-specific imports (e.g., `from engines.parser import ...`).
  - **Lazy Imports**: Imports for components that trigger heavy UI windows or OS bindings (e.g., `tkinter`, `filedialog`) must be placed lazily inside the specific routes/functions to avoid blocking non-GUI workers or hanging headless sessions.

### 1.2 JavaScript (Frontend)
- **Standard**: ES6+ (Modern ECMAScript).
- **Indentation**: 2 spaces.
- **Structure**: Single entry point `static/js/main.js` wrapping functionality inside a `DOMContentLoaded` event listener to avoid polluting the global namespace.
- **Asynchronous Operations**: Strictly uses `async/await` syntax for HTTP communications (`fetch`), avoiding raw promise chains (`.then()`).

---

## 2. Naming Conventions

### 2.1 Backend (Python)
- **File & Directory Names**: Use lowercase `snake_case` (e.g., `app.py`, `engines/parser.py`).
- **Function & Method Names**: Use lowercase `snake_case` (e.g., `load_config()`, `async_parse_task()`, `get_hardware_status()`).
- **Variable Names**: Use lowercase `snake_case` (e.g., `file_path`, `task_id`, `resolved_device`).
- **Global Constants**: Use uppercase `SNAKE_CASE` (e.g., `CONFIG_PATH`, `TASKS`).
- **Private/Helper Functions**: Prefix with a single underscore (e.g., `_probe_cuda_subprocess()`).

### 2.2 Frontend (JavaScript / HTML / CSS)
- **DOM Element Bindings**: Use `camelCase` for variable names matching their HTML `kebab-case` IDs where possible (e.g., `const openConfigBtn = document.getElementById("open-config-btn")`).
- **Function Names**: Use `camelCase` (e.g., `selectFolder()`, `updateDiagnosticsUI()`, `showToast()`).
- **State Variables**: Use `camelCase` (e.g., `currentConfig`, `hardwareDiagnostics`, `activeExtractionId`).
- **HTML IDs & CSS Classes**: Use lowercase `kebab-case` (e.g., `drop-zone`, `config-modal-overlay`, `btn-start-conversion`).

---

## 3. Flask Routing Patterns

The backend follows a strict REST-like JSON API architecture. All routes serving data or system APIs are prefixed with `/api/`.

### 3.1 Route Design Rules
1. **API Prefix**: All programmatic endpoints must start with `/api/` (e.g., `/api/config`, `/api/process-local-file`).
2. **HTTP Verb Selection**:
   - `GET` for requesting data, settings, status, or triggering safe file selectors (e.g., `/api/status/<task_id>`).
   - `POST` for actions, task creations, config changes, and resource mutations (e.g., `/api/process-local-file`, `/api/cancel/<task_id>`).
3. **Response Envelope**: Every API endpoint must return a JSON payload enclosed in a standardized response envelope:
   - **Success**: `{"success": true, ...}`
   - **Failure**: `{"success": false, "error": "Descriptive error message"}`
4. **HTTP Status Codes**:
   - `200 OK`: Successful retrieval or execution of actions.
   - `400 Bad Request`: Missing parameters, invalid payload, or invalid file path.
   - `404 Not Found`: Task session or resource does not exist.
   - `500 Internal Server Error`: Server/system crashes or write failures (e.g., unable to save `config.json`).

---

## 4. Error Handling Design

Error handling in `Document-Extractor` is built defensively to protect the web server from blocking, freezing, or crashing due to complex AI/GPU operations.

```
+-------------------------------------------------------------+
|                     Flask Main Process                      |
|  +--------------------+             +--------------------+  |
|  |   load_config()    |             |   save_config()    |  |
|  | (Graceful Fallback)|             |  (Catches & Logs)  |  |
|  +--------------------+             +--------------------+  |
+-------------------------------------------------------------+
                               |
                               |  Launches Thread
                               v
+-------------------------------------------------------------+
|                   Async Thread (app.py)                     |
|  - Spawns isolated multiprocessing.Process (parser_worker)  |
|  - Listens on Queue with 1.0s timeout                       |
|  - Catches process exitcode != 0 (OOM / Segfault isolation) |
|  - Catches thread exceptions, updates TASKS state safely    |
+-------------------------------------------------------------+
                               |
                               |  Launches Subprocess
                               v
+-------------------------------------------------------------+
|                Isolated Process (parser.py)                 |
|  - Runs Docling Converter & PyTorch inference               |
|  - Probes CUDA via safe subprocess timeout (_probe_cuda)    |
|  - Catches runtime driver errors (e.g. Blackwell GPU)       |
|  - Returns formatted JSON payloads across Queue             |
+-------------------------------------------------------------+
```

### 4.1 System Fault Isolation (Process Level)
- **The Problem**: High-fidelity AI libraries (like IBM's `docling` or `PyTorch`) can cause segmentation faults, C++ allocation failures (`std::bad_alloc`), or Out-of-Memory (OOM) crashes on large/complex PDF documents. If run directly inside the Flask server thread, these crashes would terminate the entire web server.
- **The Solution**: 
  - All document conversion is offloaded to a temporary, isolated worker process using `multiprocessing.Process`.
  - Communicates results back via a `multiprocessing.Queue`.
  - The background thread monitors the process using a timed loop (`q.get(timeout=1.0)`).
  - If `process.exitcode` becomes non-zero without returning data, the thread intercepts the crash, updates the task state to `failed`, and logs a `"System crashed during extraction. Process crashed, likely due to OOM (Out Of Memory) or internal error."` message, ensuring Flask remains operational.

### 4.2 Thread & Task Safety
- Background operations (thread-level) wrap all logic inside a `try-except Exception` block.
- Any caught exception is converted to a string and appended to the in-memory `TASKS[task_id]["logs"]` and `TASKS[task_id]["error"]` keys, transitioning the user-facing status to `"failed"`.

### 4.3 CUDA & GPU Exception Translation
- PyTorch can throw cryptic runtime errors when there is a mismatch between GPU hardware architecture and compilation tools (e.g., Nvidia Blackwell GPU paired with cu128 stable build).
- The parsing engine explicitly intercepts `RuntimeError` and searches for: `"no kernel image is available for execution on the device"`.
- It dynamically translates this error into a user-friendly instruction in Portuguese, suggesting the user open the configuration pane and select the `CPU` option.

### 4.4 Graceful Configuration Fallbacks
- File system reads/writes are wrapped inside soft `try-except` blocks.
- If `config.json` is missing, permission-locked, or corrupted, the system silently catches the exception and returns default settings (`{"device": "auto"}`), preventing system start-up failures.

---

## 5. Configuration Format (`config.json`)

The system's configuration is managed through a JSON file stored at the project root (`config.json`). 

### 5.1 JSON Schema
```json
{
  "device": "gpu",
  "md_path": "C:/Users/oedua/Meu Drive/Ufmt/20261/Produção Agrícola/p1/mds",
  "img_path": "C:/Users/oedua/Meu Drive/Ufmt/20261/Produção Agrícola/p1/mds/img",
  "num_threads": 4
}
```

### 5.2 Key Definitions
- **`device`** (string): Defines hardware acceleration mode.
  - Options: `"auto"` (default, checks CUDA presence), `"cpu"` (runs CPU inference), `"gpu"` / `"cuda"` (forces GPU execution).
- **`md_path`** (string): Absolute directory path where output Markdown documents (`*_extracted.md`) will be written. If blank or invalid, outputs fallback to the input file's parent directory.
- **`img_path`** (string): Absolute directory path where extracted images will be stored (reserved for layout image rendering pipelines).
- **`num_threads`** (integer): Maximum number of parallel threads allocated for PDF layout analysis, OCR, and table extraction within the Docling engine. Defaults to `4`.
