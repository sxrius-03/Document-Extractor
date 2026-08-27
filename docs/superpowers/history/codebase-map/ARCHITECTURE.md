# Document Extractor — Architecture Documentation

This document describes the core architectural patterns, data flow, concurrency models, task lifecycle, and hardware routing strategies implemented in the Document Extractor system.

---

## 1. System Overview

The **Document Extractor** is designed as a local-desktop assistant. It runs as a self-hosted Flask web server on `127.0.0.1:5000` and serves a dynamic Single Page Application (SPA) frontend. 

By combining a lightweight web server with desktop-native capabilities (e.g., direct OS file dialogs via Tkinter), the application bypasses the standard browser sandbox restrictions, allowing users to select and process files directly from their local drives and configure dedicated storage locations.

```mermaid
graph TD
    Browser[Web Browser - HTML5/JS SPA] <-->|HTTP / REST API| Flask[Flask Web Server (app.py)]
    Flask -->|Tkinter Dialogs| OS[Operating System Filesystem]
    Flask -->|Thread Spawning| Threads[Background Worker Threads]
    Threads -->|Process Isolation| Subprocess[Isolated Parser Process (parser_worker)]
    Subprocess -->|IBM Docling Engine| PDF_Parser[High-Fidelity PDF/Docx/Pptx Parser]
    Subprocess -->|PyTorch/CUDA| GPU[Hardware Acceleration Layer]
```

---

## 2. Core Architectural Patterns

The system's design centers on robustness, local accessibility, and efficient hardware utilization through three primary patterns:

### A. Desktop-Native API Hybrid Integration
Unlike standard web applications that restrict file interactions to standard `<input type="file">` uploads (which duplicate files to server temporary folders), this server utilizes Python's native GUI bindings (`tkinter.filedialog`).
* **Endpoints:** `/api/select-input-files` and `/api/select-folder`.
* **Behavior:** When triggered, the backend creates a headless, topmost Tkinter window (`Tk.withdraw()`, `root.attributes('-topmost', True)`) to present native OS selection boxes, returning absolute local paths to the web interface.

### B. Hybrid Concurrency Model (Multi-threaded + Multi-processed)
Layout analysis and table parsing are CPU and memory-intensive operations. Running these tasks synchronously would block the single-threaded Flask development server, and running them in threads could lock the Global Interpreter Lock (GIL) or cause server-wide crashes in case of memory overflow.

To solve this, the system implements a **three-tier concurrency model**:
1. **Request Thread (Flask):** Handles incoming HTTP requests and queries in-memory states instantly without blocks.
2. **Background Thread (Daemon Thread):** For each extraction request, the server spawns a daemon thread (`threading.Thread`). This thread acts as a dedicated monitor that coordinates the life of the worker, handles progression, polls results, and writes final outputs to disk.
3. **Isolated Child Process (Multiprocessing):** The background thread spawns a separate `multiprocessing.Process` specifically to execute the memory-heavy AI parsing model (`parser_worker`). This ensures that if the neural network library hits an unrecoverable C++ error (`std::bad_alloc` or CUDA out-of-memory), only the child process dies—leaving the Flask server and other running processes fully intact.

---

## 3. Data Flow & Task Lifecycle

The lifecycle of an extraction task is managed statefully using an in-memory dictionary `TASKS` in `app.py`. 

```mermaid
sequenceDiagram
    autonumber
    participant SPA as Browser JS (main.js)
    participant Flask as Flask Server (app.py)
    participant Thread as Daemon Thread (async_parse_task)
    participant Process as Isolated Process (parser_worker)
    
    SPA->>Flask: POST /api/process-local-file (file_path)
    Flask->>Flask: Generate UUID (task_id) & Init TASKS[task_id]
    Flask->>Thread: Start Thread(async_parse_task)
    Flask-->>SPA: Return 200 OK (task_id, filename)
    
    rect rgb(20, 20, 30)
        Note over Thread, Process: Background Concurrency Loop
        Thread->>Thread: Set progress=15 (Uploading & Caching)
        Thread->>Thread: Set progress=35 (Initializing pipelines)
        Thread->>Thread: Set progress=65 (Sending to Docling Engine)
        Thread->>Process: Spawn Process(target=parser_worker, args=(file_path, q))
        Process->>Process: Resolve Hardware Device & Import Docling
        Process->>Process: Execute high-fidelity layout extraction
        
        loop Status Polling
            SPA->>Flask: GET /api/status/<task_id>
            Flask-->>SPA: Return JSON (status, progress, logs)
        end
        
        Process->>Thread: Send Result Dict via IPC Queue (q)
        Process->>Process: Exit successfully
        Thread->>Thread: Read from Queue
    end
    
    Thread->>Thread: Save extracted Markdown to target disk path
    Thread->>Thread: Set progress=100, status=completed
    SPA->>Flask: GET /api/status/<task_id> (Success state fetched)
    Flask-->>SPA: Return JSON (status=completed, result, saved_path)
```

### Step-by-Step Data Flow Description:
1. **Initialization:** The user submits one or more local file paths. `/api/process-local-file` generates a UUID `task_id`, registers an initial task dictionary in `TASKS` with a `"processing"` status, and kicks off `async_parse_task` in a background daemon thread.
2. **Phase Transition & Simulated Progress:** The daemon thread executes sequentially. To prevent a poor user experience during model loading, the thread advances progress through artificial checkpoints (`15%`, `35%`, `65%`) with small delays (`time.sleep(0.4)`) and registers detailed, timestamped execution logs.
3. **Process Spawning:** The daemon thread instantiates a `multiprocessing.Process` targetting `parser_worker` and passes the absolute file path and a `multiprocessing.Queue` instance.
4. **Isolated Extraction:** The child process executes the extraction. It determines whether Docling is installed. If installed, it parses the document with hardware acceleration (leveraging CUDA if available). If Docling is missing, it dynamically falls back to a **Simulated Lite Engine** that builds a highly realistic mock markdown outline containing hardware diagnostics and environment setup instructions.
5. **IPC Queue Communication:** The child process puts the output dictionary (`{"success": True, "text": ..., "device_used": ..., "warning": ...}`) or error information into the shared `multiprocessing.Queue` `q`.
6. **Thread Monitoring & Saving:** The thread polls the queue using `q.get(timeout=1.0)` inside a `while process.is_alive():` loop. Once the worker finishes, the thread reads the output, loads `config.json` to verify the output folder preference, writes the `.md` file directly to the local disk, and transitions the task state in `TASKS` to `"completed"`.

---

## 4. Lifecycle Transitions, Error Handling, and Cancellation

The task state transitions are meticulously protected against crashes, hangs, and resource leaks.

### State Transitions Diagram
```
    [INIT]
      │
      ▼
┌───────────┐
│processing │◄────────────────────────┐
└─────┬─────┘                         │
      │                               │
      ├──────────────┬──────────────┐ │ (User presses Cancel)
      ▼              ▼              ▼ │
┌───────────┐  ┌───────────┐  ┌───────────┐
│ completed │  │  failed   │  │ cancelling│
└───────────┘  │  (Crash)  │  └─────┬─────┘
               └───────────┘        │
                                    ▼
                              ┌───────────┐
                              │  failed   │
                              │(Cancelled)│
                              └───────────┘
```

### A. Dynamic Cancellation Mechanism
When the user clicks the "Cancelar" button in the interface, a POST request is sent to `/api/cancel/<task_id>`. 
1. The server flags `TASKS[task_id]["cancel_requested"] = True`.
2. Inside the monitoring loop in `async_parse_task`, the background thread detects this flag during its next iteration.
3. The thread immediately writes cancellation logs, calls `process.terminate()` on the active child process, and waits for cleanup with `process.join()`.
4. This forcefully kills the neural network pipeline process, immediately reclaiming CPU, RAM, and VRAM memory spaces, and transitions the task to `"failed"` with the error `"Cancelled by user"`.

### B. Process Crash and OOM Handling
Large document parsing (especially multi-page PDFs with high DPI page renders) can easily hit Out-Of-Memory (OOM) ceilings, causing Python processes to exit unexpectedly with fatal signals.
* **Exit Code Evaluation:** If the child process dies, the queue remains empty and `process.is_alive()` becomes `False`. The background thread detects this, logs the crash along with the process's exit code (`process.exitcode`), and sets the task status to `"failed"` with a clear warning: *"System crashed during extraction. Process crashed, likely due to OOM (Out Of Memory) or internal error."*
* **Chunked Extraction Defense:** To actively prevent OOM crashes, `engines/parser.py` implements a chunked page-processing pipeline for large PDFs. If a document exceeds 20 pages, it reads the pages in smaller batches (20-page chunks) using `converter.convert(file_path, page_range=(start, end))`, forcing Python's garbage collection (`gc.collect()`) and clearing PyTorch's CUDA cache (`torch.cuda.empty_cache()`) between each step.

---

## 5. Hardware Diagnostics and Dynamic Device Routing

Because the application needs to run on varying configurations—ranging from CPU-only laptops to high-performance GPU workstations—it relies on an isolated, safe hardware probing mechanism.

### A. Isolated Subprocess Probing (CUDA Driver Protection)
Directly calling `import torch; torch.cuda.is_available()` inside the main Flask process can be extremely dangerous. On Windows systems running newer GPU architectures (such as NVIDIA Blackwell) with outdated drivers or incompatible PyTorch builds, initializing CUDA can trigger a **hard hang** at the OS level, locking up the entire web server.

To avoid this, `engines/parser.py` implements `_probe_cuda_subprocess(timeout=180)`:
1. It spawns a brief python subprocess using `subprocess.run([sys.executable, "-c", probe_code], capture_output=True, timeout=timeout)`.
2. The probe code runs `torch.cuda.is_available()`, retrieves the device name, total VRAM, and free VRAM, and writes the JSON-serialized results back to standard output.
3. If the subprocess hangs due to driver/PyTorch mismatch, the parent thread catches the `subprocess.TimeoutExpired` exception, safely marks CUDA as unavailable, and logs a descriptive configuration suggestion (e.g., advising a night-build installation of PyTorch).

### B. Cache Optimization
Since hardware probing incurs subprocess overhead (~1–2 seconds), the application uses an in-memory cache (`_CUDA_STATUS_CACHE`). 
* **`POST /api/config`** uses the cache (`use_cache=True`) to ensure immediate configuration updates.
* **`GET /api/config`** triggers a fresh probe, serving as a live system diagnostic check.

### C. Dynamic Resolution Rules
The physical device choice is resolved at the start of `parse_document()` according to these strict rules:

| User Selection (`config.json`) | System CUDA Available | Resolved Runtime Device | Warning / Behavior |
| :--- | :--- | :--- | :--- |
| **`cpu`** | True / False | **`CPU`** | Standard multi-threaded execution. |
| **`gpu`** | True | **`CUDA`** | High-speed GPU-accelerated parsing. |
| **`gpu`** | False | **`CPU`** | **Warning Triggered:** Fell back to CPU (CUDA missing). |
| **`auto`** | True | **`CUDA`** | Silent optimization: utilizes GPU automatically. |
| **`auto`** | False | **`CPU`** | Silent optimization: utilizes CPU threads automatically. |
