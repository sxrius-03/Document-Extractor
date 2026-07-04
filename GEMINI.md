# Document Extractor Project Guide

<!-- GSD:project-start source:PROJECT.md -->
## Project

Document Extractor is a web-based local document layout analysis and OCR extraction tool designed to parse documents (primarily PDFs) using IBM's Docling engine. It features hardware-accelerated processing, task cancellation capabilities, an interactive web UI, and granular extraction logs, catering to users who need high-fidelity Markdown conversions of complex local documents.

### Core Value
Enable users to reliably extract high-fidelity Markdown structure and cropped figures/images from local documents using their system's full computing power (CPU/GPU) without crashing the application.
<!-- GSD:project-end -->

<!-- GSD:stack-start source:STACK.md -->
## Technology Stack

- **Core Language**: Python 3.12 (with Windows UTF-8 reconfigurations and pywin32 bindings).
- **Web Server**: Flask (v3.1.3), Werkzeug (v3.1.8), Jinja2 (v3.1.6), and Blinker (v1.9.0) on 127.0.0.1:5000.
- **Extraction Engines**: IBM Docling Engine (v2.95.0, docling-core, docling-ibm-models, docling-parse) for core document structure, PyPDFium2 (v5.8.0) for page queries, and python-docx, python-pptx, openpyxl, xlsxwriter for Office formats.
- **Hardware Acceleration**: PyTorch (v2.11.0+cu128) compiled with NVIDIA CUDA 12.8, HF Accelerate (v1.13.0), Safetensors, and Transformers.
- **OCR Support**: pytesseract (full-page Portuguese `por` fallback) and EasyOCR (specialized for inline sub/superscripts).
- **Geometry & Math**: NumPy, Pandas, SciPy, Shapely, PyClipper, Rtree, and NetworkX.
- **Process Architecture**: Multiprocessing Process isolation (safety for segmentation faults & OOMs), thread monitoring, and Filelock synchronization.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

- **Code Style**: PEP 8 compliance for Python; ES6 standards for modern JS frontend.
- **Naming Conventions**: snake_case for Python functions and variables; camelCase for JS DOM bindings.
- **Standard Language**: The standard language for rules, files, and planning documents is Portuguese (`pt-BR`).
- **REST API Routing**: All endpoints use the `/api/` prefix and return standard `{"success": true/false}` JSON envelopes.
- **Defensive Error Handling**: Run deep learning models in an isolated `multiprocessing.Process`. Capture queue timeouts and exit codes safely to handle memory leaks or segmentation faults without restarting the web server.
- **Exception Translation**: Dynamic exception translation for Blackwell GPU cu128 PyTorch errors to guide users towards CPU acceleration setup.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

- **Three-Tier Concurrency Model**:
  1. *Tier 1 (Flask Routing)*: Serves synchronous REST endpoints and UI components on `127.0.0.1:5000`.
  2. *Tier 2 (Background Daemon Thread)*: Monitored asynchronous execution per task for progress simulator updates, state changes in `TASKS`, and saving output files.
  3. *Tier 3 (Isolated Multiprocessing Process)*: Runs heavy IBM Docling models (`parser_worker` process), isolating web server memory from deep learning C++ crashes.
- **Cancellation Workflow**: UI signals cancellation -> Background thread terminates the active parsing process and joins the queue immediately to free VRAM.
- **Chunked Parsing**: Chunk-by-chunk page conversion for large PDFs (> 20 pages) with garbage collection and PyTorch CUDA cache clearing between chunks.
- **Isolated CUDA Diagnostics**: Subprocess probe (`_probe_cuda_subprocess`) with 180s timeout prevents Blackwell CUDA driver hangs from blocking the Flask initialization.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

| Skill | Description | Path |
| --- | --- | --- |
| ui-ux-pro-max | UI/UX design intelligence. 50 styles, 21 palettes, 50 font pairings, 20 charts, 9 stacks. | `.agent/skills/ui-ux-pro-max/SKILL.md` |
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` — do not edit manually.
<!-- GSD:profile-end -->
