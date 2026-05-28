# Phase 2 Technical Research: Unified Image/Figure Cropping & OCR Integration

This document outlines the detailed architectural research, refactoring design, web engine integration, silent degradation strategy, and unit testing plan for Phase 2 of the **Document Extractor** project.

---

## 1. Architectural Overview & Context

Phase 2 focuses on bridging the gap between the original command-line interface (CLI) engine (`engines/extract_pdf.py`) and the multiprocessing-isolated web server parser (`engines/parser.py`). 

By extracting image cropping, scaling, and OCR logic into a unified utility library (`engines/utils.py`), we ensure that both the CLI and web parser leverage the same robust extraction pipeline. This pipeline automatically crops document figures, performs advanced optical character recognition (OCR) on regular and subscript/superscript inline formulas, and structures them as portable relative links in the final Markdown document.

### Data Flow Diagram

```mermaid
graph TD
    A[Start: parse_document] --> B[Load config.json: md_path, img_path]
    B --> C{Docling Installed?}
    C -->|No| D[Simulation Fallback Mode]
    C -->|Yes| E[Determine Target Device: CPU vs CUDA]
    E --> F[Run Docling layout parsing in parser_worker subprocess]
    F --> G{Is PDF > 20 pages?}
    G -->|Yes| H[Chunked extraction: Page-by-page garbage collection]
    G -->|No| I[Full conversion]
    H --> J[Extract Figures via PIL & crop images]
    I --> J
    J --> K{OCR Tools Available?}
    K -->|No| L[Skip OCR, Save Cropped Figures, Insert MD Links]
    K -->|Yes| M[Apply OCR to Figures Tesseract PSM 6]
    M --> N[Apply Sub/Superscript tracking EasyOCR to Inline Formulas]
    N --> O{EasyOCR VRAM Error?}
    O -->|Yes| P[Dynamic Fallback to CPU EasyOCR]
    O -->|No| Q[Finish OCR]
    P --> Q
    L --> R[Calculate Relative Paths & Inject MD References]
    Q --> R
    R --> S[Write final Markdown & crop files to disk]
    S --> T[End: Return task results to Flask daemon thread]
```

---

## 2. Refactoring `engines/extract_pdf.py` into `engines/utils.py`

To ensure clean decoupling and high code reusability, all cropping, clean-up, and OCR-related functions currently residing in `engines/extract_pdf.py` will be moved to a newly created file: `engines/utils.py`.

### 2.1 Required Imports
The new module will utilize lazy imports where applicable to speed up execution, but standard imports will include:
```python
import os
import re
import sys
import logging
from PIL import Image as PILImage

# Initialize logging for the engine utilities
logger = logging.getLogger("document_extractor.engines.utils")
```

### 2.2 Shared Constants & Thresholds (D-04)
To avoid magic numbers and maintain high architectural clarity, the following parameters are explicitly documented and declared as module-level constants in `engines/utils.py`:
```python
# Image parameters
_MIME_TO_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/tiff": "tif"}
_MIN_PX_SAVE = 80          # Minimum width/height in pixels to save a cropped figure to disk
_MIN_PX_OCR = 8            # Minimum width/height in pixels to attempt OCR
_MIN_OCR_CHARS = 2         # Minimum characters required to accept an OCR result
_OCR_UPSCALE_TARGET = 80   # Upscale small inline images to this width/height before OCR

# OCR paths and threshold options
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSDATA_PREFIX = os.path.join(os.path.expanduser("~"), ".tessdata")
OCR_BROKEN_THRESH = 0.05   # Broken character ratio threshold to trigger full-page fallback OCR
OCR_LANG = "por"           # Default OCR language for pytesseract
```

### 2.3 Logic & Helper Functions to Extract
The following blocks of code and helper functions are moved out of `engines/extract_pdf.py`:

1. **Unicode Conversion Maps & Inline Formatting**:
   * `_SUB_SAFE` & `_SUP_SAFE`: Subscript and superscript mapping dictionaries.
   * `_apply_sub(text)` & `_apply_sup(text)`: Translate standard text to Unicode equivalent subscripts/superscripts.

2. **Clean-up Routines**:
   * `sanitize_filename(name)`: Sanitizes names for cross-platform OS filename compatibility.
   * `clean_markdown(md_text)`: Post-extraction Markdown optimization (removes floating page numbers and controls character sequences).

3. **OCR Core Functions**:
   * `_upscale(pil_img, scale=8)`: Scaler helper to improve OCR accuracy on tiny glyphetic captures.
   * `_get_easyocr_reader(use_gpu=True)`: Singleton provider for EasyOCR loader, updated with try-except blocks for dynamic GPU-to-CPU switching.
   * `_ocr_image(pil_img, inline=False, use_gpu=True)`: Directs block-level OCR (`pytesseract` PSM 6) or inline symbol recognition (`easyocr` or `pytesseract` PSM 7).
   * `_ocr_inline_easyocr(pil_img, use_gpu=True)`: Implements vertical-offset baseline alignment to categorize characters as superscript, subscript, or baseline.
   * `_ocr_inline_tesseract(pil_img)`: Fallback inline character reader using PyTesseract.
   * `_ocr_block_tesseract(pil_img)`: Block text reader for figures using PyTesseract.

4. **Document Cropping & Injection Flow**:
   * `extract_images_with_ocr(doc, img_subdir, safe_name, start_index=1, use_gpu=True)`: Reads `doc.pictures` from the layout parser, exports matching crops, performs OCR, and indexes filenames as `p{page}_fig{index}.png`. Supports page offset trackers for chunked pipelines.
   * `inject_ocr_into_markdown(md_text, ocr_results)`: Line-by-line replacement of `<!-- image -->` comments with rich markdown references.
   * `_inject_inline_fitz_ocr(md_text, pdf_path, use_gpu=True)`: PyMuPDF-based fallback extraction of inline math markers not indexed by the core layout engine.

---

## 3. Designing `engines/parser.py` Integration

The web server parses documents via a background multiprocessing process to avoid VRAM resource contention and Flask GUI thread blocks. This process executes `engines/parser.py:parse_document` inside `parser_worker`.

### 3.1 Resolving Paths and Configuration
The parser will pull settings directly from the dynamically loaded `config.json` inside the worker:
```python
from engines.utils import sanitize_filename

config = load_config()
img_path_dir = config.get("img_path", "")
md_path_dir = config.get("md_path", "")

# Compute fallbacks dynamically if directories are unconfigured or deleted
if not md_path_dir or not os.path.exists(md_path_dir):
    md_path_dir = os.path.dirname(file_path)
if not img_path_dir or not os.path.exists(img_path_dir):
    img_path_dir = os.path.join(md_path_dir, "_imagens")
```

### 3.2 Dynamic Portable Relative Path Calculation (D-01)
To ensure that generated Markdown files are portable across directories and system environments, image links in the final text must refer to files using relative paths.
The relative path is computed dynamically inside the worker based on the physical distance between the output Markdown directory and the image output folder:
```python
# Example: md_path_dir = "C:/docs", img_subdir = "C:/docs/_imagens/document_extracted"
# Relative path = "_imagens/document_extracted"
rel_img_dir = os.path.relpath(img_subdir, md_path_dir).replace("\\", "/")
```
Using forward slashes (`/`) ensures that relative paths remain functional when rendering markdown inside web interfaces or standard viewer tools on both Linux and Windows systems.

### 3.3 Dynamic GPU-to-CPU Fallback for EasyOCR (D-02)
EasyOCR handles complex inline sub/superscripts but can crash or error due to CUDA driver mismatch, Blackwell GPU constraints, or insufficient VRAM.
The reader instance inside `engines/utils.py` will implement a self-healing fallback loop:
```python
_easyocr_readers = {}

def get_easyocr_reader(use_gpu=True):
    """
    Returns an EasyOCR reader instance.
    Attempts GPU loading first if requested, automatically falling back to CPU upon any failure.
    """
    global _easyocr_readers
    if use_gpu in _easyocr_readers:
        return _easyocr_readers[use_gpu]
        
    try:
        import easyocr
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            # Attempt to instantiate with requested CUDA device
            reader = easyocr.Reader(["en"], gpu=use_gpu, verbose=False)
            _easyocr_readers[use_gpu] = reader
            return reader
    except Exception as e:
        logger.warning(f"EasyOCR initialization failed with gpu={use_gpu}: {e}. Retrying fallback...")
        if use_gpu:
            # Re-attempt creation without GPU
            return get_easyocr_reader(use_gpu=False)
        return None
```

### 3.4 Integration inside `parse_document` and `parser_worker`
The integration flow within `parse_document` is designed as follows:

1. **Verify Docling Availability**: Run core simulation if missing.
2. **Setup Conversion Pipeline**: Define layout extraction parameters, scale parameters (DPI), and `generate_picture_images = True`.
3. **Parse and Accumulate**:
   * If PDF is `<= 20 pages`: Parse in a single run.
   * If PDF is `> 20 pages`: Execute the **Chunked Parsing** routine.
4. **Integrate Cropping and OCR Execution**:
   For each processed document object:
   ```python
   from engines.utils import (
       sanitize_filename, 
       extract_images_with_ocr, 
       inject_ocr_into_markdown,
       _inject_inline_fitz_ocr,
       clean_markdown
   )
   
   safe_name = sanitize_filename(os.path.basename(file_path))
   img_subdir = os.path.join(img_path_dir, f"{safe_name}_extracted")
   
   # For chunked pages, track running index for figure filenames
   fig_count, ocr_results = extract_images_with_ocr(
       doc=doc_chunk, 
       img_subdir=img_subdir, 
       safe_name=safe_name, 
       start_index=running_figure_index,
       use_gpu=(resolved_device == "cuda")
   )
   running_figure_index += fig_count
   ```
5. **Inject References**: Substitute `<!-- image -->` placeholders using `inject_ocr_into_markdown` and PyMuPDF-based inline injections.
6. **Transmit to Flask**: Send the updated Markdown text and extraction warning strings back through the `multiprocessing.Queue` in `parser_worker`.

---

## 4. Silent Graceful Degradation Strategy (D-03)

If the user’s system lacks a local Tesseract installation (`pytesseract.TesseractNotFoundError` or `_pytesseract_ok == False`) or fails to import `easyocr`, the engine must degrade gracefully without interrupting the broader layout processing.

### Resiliency Steps:
1. **Detect Availability**: Attempt to resolve `pytesseract` and `easyocr` imports during module initialization. If either is missing, raise no exceptions, set internal boolean flags `_pytesseract_ok = False`, and return a `None` reader instance.
2. **Bypass OCR**: If libraries are missing, bypass the execution of OCR blocks inside `_ocr_image()`, returning an empty string `""` immediately.
3. **Persist Cropping and Links**:
   * Cropping remains operational. PIL-based image crops are successfully extracted and written to `[img_path]/[doc_name]_extracted/p{page}_fig{idx}.png`.
   * Standard Markdown links are successfully written: `![Figura pág.X](relative_path_to_image)`.
   * Blockquote segments containing `> **Texto na imagem:**` are dynamically omitted from output strings because the OCR result is empty.
4. **Log Diagnostics**: Output warnings to the logging channel to support troubleshooting:
   ```python
   logger.warning("OCR tools not fully available on this platform. Figure cropping remains active, but image OCR text generation was bypassed.")
   ```

---

## 5. Phase 2 Unit Testing Strategy (TEST-03)

A new test module `tests/test_extraction_utils.py` will be introduced to validate the extraction, cropping thresholds, OCR baseline classification, and relative link calculations.

### 5.1 Architecture & Mock Specifications
To guarantee that tests run quickly, headlessly, and without dependencies on massive pre-trained PyTorch weight downloads, all major external systems are mocked.

* **Mocking PyPDFium2 (`pypdfium2`)**:
  Simulate document pages and size metadata using:
  ```python
  mock_pdf = MagicMock()
  mock_pdf.__len__.return_value = 5  # Simulated 5-page document
  ```

* **Mocking Docling Models**:
  We mock a `DoclingDocument` object containing multiple `PictureItem` elements within its `doc.pictures` list:
  ```python
  class MockProv:
      def __init__(self, page_no):
          self.page_no = page_no

  class MockImage:
      def __init__(self, size=(100, 100)):
          self.pil_image = PILImage.new("RGB", size, color="blue")
          self.mimetype = "image/png"

  class MockPicture:
      def __init__(self, size, page_no):
          self.image = MockImage(size)
          self.prov = [MockProv(page_no)]
  ```

* **Mocking Tesseract (`pytesseract`)**:
  Mock `pytesseract.image_to_string` to return simulated text values based on the PSM configurations passed.

* **Mocking EasyOCR**:
  Mock `easyocr.Reader` and stub its `readtext` method. To test vertical offset baseline tracking, configure `readtext` to return simulated bounding boxes:
  ```python
  # EasyOCR return format: [(bbox, text, confidence), ...]
  # bbox is defined as: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
  mock_reader = MagicMock()
  mock_reader.readtext.return_value = [
      ([[10, 80], [30, 80], [30, 95], [10, 95]], "2", 0.95),  # Subscript-like position
      ([[40, 10], [60, 10], [60, 25], [40, 25]], "3", 0.92),  # Superscript-like position
      ([[70, 45], [90, 45], [90, 65], [70, 65]], "X", 0.99)   # Baseline/Main position
  ]
  ```

### 5.2 Verification Scenarios (Assertion Targets)

1. **Crop Size Thresholds Test**:
   * Assert that a mock picture of size `100x100` (above the `_MIN_PX_SAVE = 80` threshold) is successfully cropped, saved to disk, and generates a markdown image reference.
   * Assert that a mock picture of size `50x50` (below the `_MIN_PX_SAVE` threshold but above `_MIN_PX_OCR = 8` threshold) is **not** written to disk as a file, but receives OCR processing and is formatted inline.
   * Assert that a tiny crop of `5x5` is completely bypassed.

2. **Portable Relative Path Integration**:
   * Set up a virtual test environment with a temporary directory `temp_dir`.
   * Configure `md_path` to `[temp_dir]/md_out` and `img_path` to `[temp_dir]/img_out`.
   * Run the extraction and assert that generated markdown images are formatted as:
     `![Figura pág.1](../img_out/[doc_name]_extracted/p1_fig1.png)`.

3. **Subscript/Superscript Classification Accuracy**:
   * Execute the vertical offset tracker on the mocked EasyOCR output.
   * Assert that standard text characters are correctly mapped to their Unicode subscript and superscript representation equivalents (e.g. `2` is mapped to `₂` and `3` is mapped to `³`).

---

## 6. Key Implementation Decisions Mapped to Codebase

| Decision ID | Context Decision | Proposed Method / Class Implementation |
|---|---|---|
| **D-01** | Portable Relative Path | Resolved via `os.path.relpath(img_subdir, md_path_dir)` inside `parse_document`. |
| **D-02** | Dynamic OCR Fallback | Implemented as a retry exception block in `engines/utils.py:get_easyocr_reader(use_gpu=True)`. |
| **D-03** | Silent Degradation | Controlled via `_pytesseract_ok` flags and try-except wrappers on `easyocr` imports. |
| **D-04** | Shared Constants | All thresholds defined at the top of `engines/utils.py` as transparent, module-level variables. |
| **TEST-03** | Unit Verification | Implemented in `tests/test_extraction_utils.py` using robust Mock elements. |

---

## RESEARCH COMPLETE
