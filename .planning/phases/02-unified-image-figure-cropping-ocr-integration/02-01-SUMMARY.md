# Summary 02-01: Decoupling and Extraction of Document Image & OCR Utilities

All tasks in `02-01-PLAN.md` have been successfully executed. We have fully refactored the image cropping, Unicode maps, baseline alignment, and OCR processing logic from the CLI script into a shared, robust, and clean helper library `engines/utils.py`. We have also created a headless mock unit test suite in `tests/test_extraction_utils.py` that verifies the boundaries, thresholds, coordinate classifications, and graceful degradations in under 20 milliseconds.

---

## 🚀 Key Accomplishments

### 1. Unified Utility Library (`engines/utils.py`)
- Created a reusable helper module `engines/utils.py` containing standard, well-documented configurations and threshold constants (`_MIN_PX_SAVE = 80`, `_MIN_PX_OCR = 8`, `_MIN_OCR_CHARS = 2`, etc.), resolving **D-04**.
- Ported standard sanitization maps (`_SUB_SAFE`, `_SUP_SAFE`), conversion helpers (`_apply_sub`, `_apply_sup`), filenames cleaner (`sanitize_filename`), and markdown cleaner (`clean_markdown`) to achieve high PEP 8 and ES6 coding quality.

### 2. OCR Dynamic Fallback & Degradation Engine (D-02, D-03)
- Implemented `get_easyocr_reader(use_gpu=True)` to dynamically attempt CUDA initialization first, gracefully catching errors (e.g. driver incompatibilities or VRAM constraints) and falling back to a thread-safe CPU execution to ensure zero web server hangs.
- Built a fallback chain routing block OCR to Tesseract (PSM 6) and inline formulas/ions to EasyOCR/Tesseract (PSM 7).
- Bypassed OCR text rendering when binaries are missing or executions fail, keeping physical figure cropping and Markdown image links fully functional while dynamically omitting blockquotes to avoid cluttering.

### 3. Progressive Figure Indexing (IMG-04)
- Ported the main extraction routines (`extract_images_with_ocr`, `inject_ocr_into_markdown`, `_inject_inline_fitz_ocr`).
- Added a `start_index` parameter to `extract_images_with_ocr` to support continuous sequential image naming (e.g., `p{page}_fig{index}.png`) across multi-page chunks.

### 4. Headless Mock Test Suite (TEST-03)
- Created `tests/test_extraction_utils.py` implementing five mock tests covering crop size thresholds (`100x100`, `50x50`, `5x5`), vertical coordinates baseline classification, missing dependencies fallback degradation, and markdown cleanup outputs.
- Executed successfully on Windows terminal in **0.012 seconds** without downloading heavy model weights or using external resources.

---

## 🎯 Verification Results

### Automated Test Output
All 5 automated mock tests ran and passed flawlessly:

```powershell
python -m unittest tests/test_extraction_utils.py
.....
----------------------------------------------------------------------
Ran 5 tests in 0.012s

OK
```

---

## 📋 Self-Check & Quality Criteria

- [x] All constants declared as transparent module-level constants?
- [x] `_apply_sub` and `_apply_sup` map subscript/superscript representations correctly?
- [x] Filenames are sanitized and restricted to a max length of 120 characters?
- [x] EasyOCR dynamically recovers to CPU on initialization exception?
- [x] OCR gracefully falls back if pytesseract or easyocr are missing?
- [x] Bypassed OCR correctly writes figures and links while omitting blockquotes?
- [x] Automated test suite runs in under 2 seconds (completed in 0.012s)?
- [x] Tests contain NO physical disk or external deep learning dependencies?
