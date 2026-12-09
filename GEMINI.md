# Document Extractor Project Guide

## Project

Document Extractor is a native **PyQt6 desktop** tool for local document layout analysis and OCR extraction, parsing documents (primarily PDFs) with IBM's Docling engine. It features hardware-accelerated processing, task cancellation, a split-pane desktop UI, and granular extraction logs, catering to users who need high-fidelity Markdown conversions of complex local documents.

> Until Phase 3 this was a Flask web app. Flask was removed; the "web-based" description that lived here was outdated.

Two output flows: **Markdown** (document → `.md`, as always) and **PDF → DOCX**
(PDF or image → editable `.docx`). The DOCX flow has two engines: **layout**
(`pdf2docx`, PDF with text) and **VLM** (Granite Docling V2, scanned or image).

### Core Value
Enable users to reliably extract high-fidelity Markdown structure and cropped figures/images from local documents using their system's full computing power (CPU/GPU) without crashing the application.

## Technology Stack

- **Core Language**: Python 3.12 (with Windows UTF-8 reconfigurations and pywin32 bindings).
- **UI**: PyQt6 (v6.11) desktop, Fusion style, split-pane `QSplitter` layout.
- **Extraction Engines**: Granite Docling V2 (VLM pipeline) (docling v2.157.0, docling-core v2.110.0, docling-ibm-models v4.0.5, docling-parse v7.29.0, transformers v5.27.0) for core document structure, PyPDFium2 (v5.8.0) for page queries, and python-docx, python-pptx, openpyxl, xlsxwriter for Office formats.
- **Hardware Acceleration**: PyTorch (v2.11.0+cu128) compiled with NVIDIA CUDA 12.8, HF Accelerate (v1.13.0), Safetensors, and Transformers.
- **Scan/Image Reading**: the Granite Docling V2 VLM pipeline reads scanned pages and images; there is no separate OCR engine.
- **Geometry & Math**: NumPy, Pandas, SciPy, Shapely, PyClipper, Rtree, and NetworkX.
- **Process Architecture**: Multiprocessing Process isolation (safety for segmentation faults & OOMs), thread monitoring, and Filelock synchronization.

## Conventions

- **Code Style**: PEP 8 compliance for Python; ES6 standards for modern JS frontend.
- **Naming Conventions**: snake_case for Python functions and variables; camelCase for JS DOM bindings.
- **Standard Language**: The standard language for rules, files, and planning documents is English.
- **Worker contract**: tagged events on the multiprocessing queue (`{"type": "log"|"progress"|"result"}`); `result` is the only terminator. The `{"type": "engine", "engine": "layout"|"ocr"}` event is informational.
- **Defensive Error Handling**: Run deep learning models in an isolated `multiprocessing.Process`. Capture queue timeouts and exit codes safely to handle memory leaks or segmentation faults without restarting the web server.
- **Exception Translation**: Dynamic exception translation for Blackwell GPU cu128 PyTorch errors to guide users towards CPU acceleration setup.

## Architecture

- **Three-Tier Concurrency Model**:
  1. *Tier 1 (Qt main thread)*: Event loop, widgets, native dialogs. Never blocks.
  2. *Tier 2 (non-blocking polling)*: `QTimer` draining the worker queue with `get_nowait()`, routing log/progress/result to the UI.
  3. *Tier 3 (Isolated Multiprocessing Process)*: Runs heavy IBM Docling models (`parser_worker` process), isolating GUI memory from deep learning C++ crashes.
- **Cancellation Workflow**: UI signals cancellation -> Background thread terminates the active parsing process and joins the queue immediately to free VRAM.
- **Chunked Parsing**: Chunk-by-chunk page conversion for large PDFs (> 20 pages) with garbage collection and PyTorch CUDA cache clearing between chunks.
- **Isolated CUDA Diagnostics**: Subprocess probe (`_probe_cuda_subprocess`) with 180s timeout prevents Blackwell CUDA driver hangs from blocking the Flask initialization.

## Project Skills

| Skill | Description | Path |
| --- | --- | --- |
| ui-ux-pro-max | UI/UX design intelligence. 50 styles, 21 palettes, 50 font pairings, 20 charts, 9 stacks. | `.agent/skills/ui-ux-pro-max/SKILL.md` |

## Workflow (superpowers)

This project **left GSD** on 27-08-2026. There is no more `.planning/`, no
state machine, no `/gsd-*` command. Planning lives in documents:

| Where | What |
| --- | --- |
| `docs/superpowers/specs/` | Design docs. The current spec is `2026-08-27-desktop-transition-design.md`: requirements, decisions and pitfalls. |
| `docs/superpowers/plans/` | Executable plans, one per delivery, in `YYYY-MM-DD-<nome>.md`. Progress is the checkboxes inside the plan itself. |
| `docs/superpowers/history/` | GSD dead archive: CONTEXT/SUMMARY of phases 3 and 4, codebase map, research and the old ROADMAP/STATE/PROJECT/REQUIREMENTS. Reference, not source of truth. |

**Before writing code:**
- New and non-trivial work → `superpowers:brainstorming` to reach the spec, then `superpowers:writing-plans` for the plan.
- Plan already written → `superpowers:subagent-driven-development` or `superpowers:executing-plans`.
- Bug → `superpowers:systematic-debugging` before proposing a fix.
- Every feature/bugfix → `superpowers:test-driven-development`: the failing test comes first.
- Before declaring done → `superpowers:verification-before-completion`. Evidence before assertion.

**Still standing:** a plan is only complete when each task carries its own
test cycle. There is no more "testing phase at the end": it was dissolved
in the migration (see D-6 of the spec).
