# Phase 2: Unified Image/Figure Cropping & OCR Integration - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-05-28
**Phase:** 02-unified-image-figure-cropping-ocr-integration
**Areas discussed:** Markdown link format, OCR device policy, OCR dependency fallback, Threshold management

---

## Markdown link format

| Option | Description | Selected |
|--------|-------------|----------|
| Portable Relative Path | Calculate relative to the saved Markdown file location (e.g. `_imagens/doc_extracted/p1_fig1.png` if subfolder is adjacent) | ✓ |
| Absolute Path | Use full absolute path (e.g. `C:/Users/../doc_extracted/p1_fig1.png`) so links work from anywhere on the system | |
| Configured Subfolder Prefix | Relative to a fixed base directory regardless of where Markdown is saved | |

**User's choice:** Portable Relative Path
**Notes:** Preferred to ensure that generated document packs remain highly portable when shared or migrated.

---

## OCR device policy

| Option | Description | Selected |
|--------|-------------|----------|
| CPU-Only Mode | Force CPU for all OCR tasks (pytesseract/EasyOCR) to conserve GPU VRAM for Docling models | |
| Shared Device | Match the configured Docling device (GPU if enabled in configuration) for maximum speed | |
| Dynamic Fallback | Try GPU first for EasyOCR, falling back to CPU upon any VRAM allocation errors | ✓ |

**User's choice:** Dynamic Fallback
**Notes:** Dynamically tries GPU first for performance, falling back seamlessly to CPU to guarantee reliability.

---

## OCR dependency fallback

| Option | Description | Selected |
|--------|-------------|----------|
| Silent Graceful Fallback | Skip OCR, save cropped image files, insert standard markdown links, and write warnings to logs | ✓ |
| UI Alert & Warning | Skip OCR, save images, but display a post-processing notification/banner in the Web UI detailing missing dependencies | |
| Hard Failure | Terminate the task and return a descriptive error to the user if Tesseract or EasyOCR cannot be loaded | |

**User's choice:** Silent Graceful Fallback
**Notes:** Prefers that processing succeeds even if advanced OCR features are not fully configured locally.

---

## Threshold management

| Option | Description | Selected |
|--------|-------------|----------|
| Shared Constants | Keep them as well-documented constants in `engines/utils.py` for clean architecture | ✓ |
| Configurable Settings | Expose them in `config.json` and add input fields in the configuration web panel for fine-grained control | |
| Auto-tuning | Programmatically adjust thresholds based on input format or file size | |

**User's choice:** Shared Constants
**Notes:** Keeps standard configurations simple and standardizes the processing pipeline layout.

---

## Claude's Discretion

Deferred all advanced tuning parameters (e.g., resizing scales, custom upscale multipliers, downscaling resolution optimization, and file formatting details) to implementation discretion.

## Deferred Ideas

None — discussion stayed within phase scope.
