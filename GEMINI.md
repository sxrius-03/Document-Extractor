# Document Extractor Project Guide

## Project

Document Extractor is a native **PyQt6 desktop** tool for local document layout analysis and OCR extraction, parsing documents (primarily PDFs) with IBM's Docling engine. It features hardware-accelerated processing, task cancellation, a split-pane desktop UI, and granular extraction logs, catering to users who need high-fidelity Markdown conversions of complex local documents.

> Ate a Fase 3 isto era um app web Flask. O Flask foi removido; a descricao "web-based" que vivia aqui estava desatualizada.

Dois fluxos de saída: **Markdown** (documento → `.md`, como sempre) e **PDF → DOCX**
(PDF ou imagem → `.docx` editável). O fluxo DOCX tem dois motores: **layout**
(`pdf2docx`, PDF com texto) e **OCR** (Docling, escaneado ou imagem).

### Core Value
Enable users to reliably extract high-fidelity Markdown structure and cropped figures/images from local documents using their system's full computing power (CPU/GPU) without crashing the application.

## Technology Stack

- **Core Language**: Python 3.12 (with Windows UTF-8 reconfigurations and pywin32 bindings).
- **UI**: PyQt6 (v6.11) desktop, Fusion style, split-pane `QSplitter` layout.
- **Extraction Engines**: IBM Docling Engine (v2.95.0, docling-core, docling-ibm-models, docling-parse) for core document structure, PyPDFium2 (v5.8.0) for page queries, and python-docx, python-pptx, openpyxl, xlsxwriter for Office formats.
- **Hardware Acceleration**: PyTorch (v2.11.0+cu128) compiled with NVIDIA CUDA 12.8, HF Accelerate (v1.13.0), Safetensors, and Transformers.
- **OCR Support**: pytesseract (full-page Portuguese `por` fallback) and EasyOCR (specialized for inline sub/superscripts).
- **Geometry & Math**: NumPy, Pandas, SciPy, Shapely, PyClipper, Rtree, and NetworkX.
- **Process Architecture**: Multiprocessing Process isolation (safety for segmentation faults & OOMs), thread monitoring, and Filelock synchronization.

## Conventions

- **Code Style**: PEP 8 compliance for Python; ES6 standards for modern JS frontend.
- **Naming Conventions**: snake_case for Python functions and variables; camelCase for JS DOM bindings.
- **Standard Language**: The standard language for rules, files, and planning documents is Portuguese (`pt-BR`).
- **Contrato do worker**: eventos tagueados na fila do multiprocessing (`{"type": "log"|"progress"|"result"}`); `result` e o unico terminador. O evento `{"type": "engine", "engine": "layout"|"ocr"}` e informativo.
- **Defensive Error Handling**: Run deep learning models in an isolated `multiprocessing.Process`. Capture queue timeouts and exit codes safely to handle memory leaks or segmentation faults without restarting the web server.
- **Exception Translation**: Dynamic exception translation for Blackwell GPU cu128 PyTorch errors to guide users towards CPU acceleration setup.

## Architecture

- **Three-Tier Concurrency Model**:
  1. *Tier 1 (Qt main thread)*: Event loop, widgets, dialogos nativos. Nunca bloqueia.
  2. *Tier 2 (polling nao-bloqueante)*: `QTimer` drenando a fila do worker com `get_nowait()`, roteando log/progresso/resultado para a UI.
  3. *Tier 3 (Isolated Multiprocessing Process)*: Runs heavy IBM Docling models (`parser_worker` process), isolating GUI memory from deep learning C++ crashes.
- **Cancellation Workflow**: UI signals cancellation -> Background thread terminates the active parsing process and joins the queue immediately to free VRAM.
- **Chunked Parsing**: Chunk-by-chunk page conversion for large PDFs (> 20 pages) with garbage collection and PyTorch CUDA cache clearing between chunks.
- **Isolated CUDA Diagnostics**: Subprocess probe (`_probe_cuda_subprocess`) with 180s timeout prevents Blackwell CUDA driver hangs from blocking the Flask initialization.

## Project Skills

| Skill | Description | Path |
| --- | --- | --- |
| ui-ux-pro-max | UI/UX design intelligence. 50 styles, 21 palettes, 50 font pairings, 20 charts, 9 stacks. | `.agent/skills/ui-ux-pro-max/SKILL.md` |

## Fluxo de trabalho (superpowers)

Este projeto **saiu do GSD** em 27-08-2026. Nao existe mais `.planning/`, nem
maquina de estado, nem comando `/gsd-*`. Planejamento vive em documentos:

| Onde | O que |
| --- | --- |
| `docs/superpowers/specs/` | Design docs. A spec vigente e `2026-08-27-desktop-transition-design.md` — requisitos, decisoes e armadilhas. |
| `docs/superpowers/plans/` | Planos executaveis, um por entrega, em `YYYY-MM-DD-<nome>.md`. Progresso sao os checkboxes dentro do proprio plano. |
| `docs/superpowers/history/` | Arquivo morto do GSD: CONTEXT/SUMMARY das fases 3 e 4, mapa de codebase, pesquisa e os antigos ROADMAP/STATE/PROJECT/REQUIREMENTS. Referencia, nao fonte de verdade. |

**Antes de escrever codigo:**
- Trabalho novo e nao-trivial → `superpowers:brainstorming` para chegar na spec, depois `superpowers:writing-plans` para o plano.
- Plano ja escrito → `superpowers:subagent-driven-development` ou `superpowers:executing-plans`.
- Bug → `superpowers:systematic-debugging` antes de propor correcao.
- Toda feature/bugfix → `superpowers:test-driven-development`: o teste que falha vem primeiro.
- Antes de declarar pronto → `superpowers:verification-before-completion`. Evidencia antes de afirmacao.

**Fica valendo:** um plano so esta completo quando cada task carrega o proprio
ciclo de teste. Nao existe mais "fase de testes no fim" — ela foi dissolvida
na migracao (ver D-6 da spec).
