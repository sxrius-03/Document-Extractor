# Codebase Concerns & Technical Debt Analysis

This document provides a comprehensive evaluation of the potential risks, architectural constraints, installation complexities, and technical debt present in the **Document-Extractor** codebase. It outlines critical issues related to resource management, system robustness, dependency installation, and core software design.

---

## 1. Executive Summary

While the **Document-Extractor** application incorporates solid defensive patterns—such as isolating document parsing into a separate process to mitigate crashes and employing chunked page extraction for large documents—it exhibits significant architectural and operational risks:
- **Out of Memory (OOM) Vulnerabilities:** Processing is highly resource-intensive due to the heavy AI models inside IBM's Docling and EasyOCR. The current chunking safety margins are only applied to PDFs and are not dynamic based on available system resources.
- **Process Cancellation & GPU Driver Cleanliness:** Forceful process termination on Windows can leave GPU resources locked or cause memory leaks within CUDA driver contexts.
- **Extreme Dependency Footprint & Installation Barriers:** Rigid CUDA dependencies (`+cu128`) and external binaries (Tesseract) restrict ease-of-use and cross-platform installation.
- **Architectural Divergence (Diverged Code Paths):** The standalone batch conversion scripts (`engines/extract_*.py`) have highly sophisticated feature sets (sub/superscript classification, inline image OCR, PyMuPDF fallback) that have *not* been integrated into the web server interface (`engines/parser.py`).
- **State Store Leaks:** The in-memory task state dictionary (`TASKS`) lacks eviction, guaranteeing a gradual memory leak in long-running instances.

---

## 2. Out Of Memory (OOM) Risks

Document extraction using deep learning layout models (such as Docling's Table Structure model and layout parsers) is a major vector for sudden OOM crashes.

### 2.1 Fixed-Chunking Page Limitations
- **PDF-Only Protection:** In `engines/parser.py`, chunked conversion (20 pages at a time) is applied exclusively to PDF documents. Other formats, such as Word (`.docx`) or PowerPoint (`.pptx`), are converted in a single pass. While text-heavy DOCX files have small footprints, slides containing hundreds of high-resolution images or vector artwork can trigger `std::bad_alloc` or system OOM errors.
- **Arbitrary Batch Size:** The batch limit of `20` pages is hardcoded. On consumer hardware (e.g., standard laptops with 8GB shared system memory or 4GB VRAM GPUs), loading layout models, OCR engines, and converting 20 pages of high-resolution scanned PDFs concurrently can easily exceed physical memory limits, especially if table structure extraction is running on multiple threads.

### 2.2 Lack of Dynamic Resource Monitoring
- The system does not check current system memory or VRAM before initiating a task.
- If many documents are queued sequentially or concurrently, intermediate cached structures and memory fragmentation can lead to process crashes.

---

## 3. Process-Level Cancellation Edge Cases

The web server isolates the parsing engine within a separate operating system process using Python's `multiprocessing` library. While this protects the Flask daemon from segmentation faults, it introduces complex cancellation edge cases.

```python
# app.py: Forceful termination of parsing process
if TASKS[task_id].get("cancel_requested"):
    TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Cancel requested! Terminating process...")
    process.terminate()
    process.join()
```

### 3.1 GPU VRAM and System Memory Leakage
- **CUDA Context Retention:** Forcefully killing a process with `process.terminate()` while it has active CUDA allocations can cause the host GPU driver to retain VRAM allocations. On Windows operating systems under standard WDDM driver modes, the driver might fail to reclaim the VRAM until the *parent* process (the Flask server) is stopped.
- **CUDA Hangs:** Abrupt termination of PyTorch during kernel execution can occasionally lead to subsequent PyTorch commands in new processes hanging or raising device driver communication errors.

### 3.2 Inter-Process Communication (IPC) Deadlock Risk
- The child process communicates results back using a `multiprocessing.Queue` (`q = multiprocessing.Queue()`).
- If the child process is terminated exactly while putting data into the queue, the underlying queue buffer or lock can become corrupted or permanently locked. This will block subsequent attempts to write or read from queue channels or cause the background thread to lock indefinitely.

### 3.3 Orphaned Processes and Resource Abandonment
- If the Flask web server crashes, restarts during development, or is force-killed by the user, the active child parser process (`parser_worker`) becomes an orphan.
- Because `multiprocessing.Process` does not guarantee automatic cascading termination when the parent exits under error conditions, these orphan processes can continue to execute, consuming 100% CPU/GPU resources indefinitely.

---

## 4. Dependency Complexity & Cross-Platform Installation

The software relies on a massive neural network and data science stack. The strictness of these dependencies represents a primary barrier to deployment.

### 4.1 PyTorch with CUDA Wheel Resolution
- The `requirements.txt` hardcodes PyTorch packages compiled specifically for NVIDIA CUDA 12.8:
  ```txt
  torch==2.11.0+cu128
  torchaudio==2.11.0+cu128
  torchvision==0.26.0+cu128
  ```
- **Installation Failures:** Running `pip install -r requirements.txt` on a standard system without specifying `--index-url https://download.pytorch.org/whl/cu128` will result in installation failures, as standard PyPI servers do not serve these cu128-specific wheels.
- **Hardware Incompatibilities:** Modern CUDA 12.8 wheels require recent NVIDIA graphics drivers. Older NVIDIA graphics cards (e.g. GTX series) or newer Blackwell cards with mismatched drivers will crash with errors such as `no kernel image is available for execution on the device`.

### 4.2 Hardcoded Binaries and Path Dependencies
- Standalone extraction scripts like `engines/extract_pdf.py` rely on PyTesseract, which expects a Tesseract OCR binary to be installed on the host system.
- **Hardcoded Path:** The script hardcodes the Windows executable path:
  ```python
  TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
  ```
- This directly breaks cross-platform execution (Linux, macOS) and will fail on any Windows environment where Tesseract is installed in a different location or not installed at all.

### 4.3 Network Dependency for Weight Downloads
- First-run execution of both Docling (via `huggingface_hub`) and EasyOCR requires downloading pre-trained neural weights (~100MB to ~500MB). In offline or low-bandwidth environments, this triggers long timeouts, rendering the application inoperable.

---

## 5. Technical Debt & Code Divergence

### 5.1 Severely Diverged Codebases (CLI vs Web Server)
There is a massive feature parity gap between the CLI scripts (`engines/extract_*.py`) and the unified server parser (`engines/parser.py`).

| Feature / Extraction Logic | Standalone CLI (`extract_pdf.py`) | Web Server Engine (`parser.py`) |
| :--- | :---: | :---: |
| **Simulated Mock Fallback** | ❌ None (Crashes if Docling missing) | ✅ Yes (Returns mock Markdown template) |
| **Fase 3 Tesseract OCR Fallback** | ✅ Yes (Runs if character encoding broke) | ❌ None (Fails or exports garbled characters) |
| **EasyOCR Sub/Superscript Detection**| ✅ Yes (Uses bounding boxes for layout mapping)| ❌ None (Ignores subscripts/superscripts) |
| **PyMuPDF Inline Glyphs OCR** | ✅ Yes (Uses PyMuPDF smask extraction) | ❌ None (Ignores undetected inline images) |
| **Theme & Category Detection** | ✅ Yes (Applies heuristic classification) | ❌ None (Saves raw text without categorization) |

#### Consequences:
- **Redundant Code:** High maintenance overhead. Improvements in OCR quality or cleaning regexes must be applied to both the standalone tools and the web server engine.
- **Subpar Web Quality:** Users utilizing the web interface get vastly inferior extraction quality compared to those running raw CLI scripts, as advanced math parsing is missing from the Flask endpoint.

### 5.2 Threading Safety of Tkinter Integration
- The Flask routes `/api/select-input-files` and `/api/select-folder` launch Tkinter GUI dialogs:
  ```python
  import tkinter as tk
  from tkinter import filedialog
  root = tk.Tk()
  root.withdraw()
  # ...
  ```
- **GUI on Non-Main Thread:** Flask handles incoming requests in spawned worker threads. Opening a Tkinter window on non-main threads is highly unstable on Windows, often causing the thread to block, freeze the UI window behind active processes, or crash with shell system errors.
- **Headless Failures:** If the app is run inside a headless server, Docker container, or via SSH, these GUI imports will instantly raise exceptions (`no display name and no $DISPLAY environment variable`), rendering the REST API unusable.

### 5.3 Memory Leak in the Flask Task Store
- The server tracks active task history using a global dictionary:
  ```python
  TASKS = {}
  ```
- Every document processed adds a large record containing task status, progress numbers, error traces, and long string lists of execution logs.
- **No Eviction Policy:** There is no mechanism to expire, prune, or delete task histories. In-memory data grows indefinitely, presenting a classic memory leak that will eventually crash the server.

---

## 6. Recommended Action Plan

1. **Unify Engine Architectures:**
   Refactor `engines/parser.py` to inherit the high-fidelity features from `extract_pdf.py` (EasyOCR spatial subscript alignment, PyMuPDF smask, and Tesseract encoding checks). Build a single consolidated `DocumentExtractor` class instead of running separate code paths for CLI and Web.
2. **Implement Dynamic Chunk Size & CPU Fallbacks:**
   Modify the batching mechanism in `parser.py` to dynamically query available system RAM and VRAM (using `psutil` and `torch.cuda`). Scale the page chunk size (e.g., from 5 pages to 50 pages) based on available overhead, and trigger a graceful fallback to CPU mode if VRAM is fully constrained.
3. **Upgrade Cancellation & Lifecycle Controls:**
   Implement strict process management:
   - Wrap worker processes in an active manager that catches parent termination signals to avoid orphan processes.
   - Clean up partially written files in a `finally` block when cancellation or crashing is detected.
4. **Transition from In-Memory State to Cached SQLite:**
   Replace the global `TASKS` dictionary with a lightweight local SQLite database (or an eviction cache using `cachetools`) to prevent memory leaks and allow task status persistence across server restarts.
5. **Decouple Tkinter from REST Endpoints:**
   Replace Tkinter dialog endpoints with HTML5 standard `<input type="file">` file uploads or implement a directory browser within the HTML/JS frontend to make the API completely server-compatible and head-free.
