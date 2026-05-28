# Phase 2: Unified Image/Figure Cropping & OCR Integration - Context

**Gathered:** 2026-05-28
**Status:** Ready for planning

<domain>
## Phase Boundary

Refactor the CLI extraction logic (cropping, OCR, image saving) from `engines/extract_pdf.py` into a unified, reusable helper module (`engines/utils.py`) and integrate it into the main web parser pipeline (`engines/parser.py`) so that document conversions automatically crop, save, and OCR figures to the configured `img_path` and render corresponding Markdown image links.

</domain>

<decisions>
## Implementation Decisions

### Markdown Image References
- **D-01:** Portable Relative Path — Calculate relative to the saved Markdown file location (e.g. `_imagens/doc_extracted/p1_fig1.png` if the image directory is adjacent to the Markdown file's output directory).

### OCR Device & Performance Policy
- **D-02:** Dynamic Fallback — Try GPU first for EasyOCR, falling back to CPU upon any VRAM allocation errors. This balances processing speed with execution reliability. Pytesseract runs on CPU (native Tesseract process).

### OCR Dependency Fallback
- **D-03:** Silent Graceful Fallback — Skip OCR, save cropped image files, insert standard markdown links, and write warnings to logs if Tesseract or EasyOCR cannot be loaded or run.

### Figure Thresholds Management
- **D-04:** Shared Constants — Keep them as well-documented constants in `engines/utils.py` for clean codebase architecture (e.g. minimum pixels to save = 80px, min to OCR = 8px).

### Claude's Discretion
- Exact naming format patterns for files if needed, internal exception mapping, and optimization strategies for downscaling/upscaling during OCR.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements & Scope
- `.planning/REQUIREMENTS.md` — Scoped requirements `IMG-01` to `IMG-04` and `TEST-03`.
- `.planning/ROADMAP.md` — General Phase 2 goals and dependencies.

### Core Source Components
- `engines/extract_pdf.py` — Original CLI execution engine containing layout analysis, PIL image extraction, EasyOCR sub/superscript baseline tracking, and PyMuPDF-based inline math block injections.
- `engines/parser.py` — Web engine interface utilizing lazy imports and subprocesses for CUDA safety.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `extract_images_with_ocr` and `inject_ocr_into_markdown` from `engines/extract_pdf.py` will be extracted and adapted in `engines/utils.py`.
- `_ocr_image`, `_ocr_inline_easyocr`, and `_ocr_inline_tesseract` for advanced baseline sub/superscript tracking.

### Established Patterns
- Multiprocessing-isolated worker queue in `engines/parser.py` ensuring safety against segmentation faults or deep learning engine crashes.

### Integration Points
- `engines/parser.py`'s `parse_document` function which will invoke the newly extracted cropping and OCR utilities.
- Configuration settings load/save interface connecting `config.json`'s `img_path` parameter to the figure save pipeline.

</code_context>

<specifics>
## Specific Ideas

- Keep figure images stored inside directories like `[img_path]/[doc_name]_extracted/` to prevent cluttering the root path directory.
- Allow clean logging via Python's standard `logging` library to track warning details about missing EasyOCR/Tesseract binaries without raising blocking exceptions.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 02-unified-image-figure-cropping-ocr-integration*
*Context gathered: 2026-05-28*
