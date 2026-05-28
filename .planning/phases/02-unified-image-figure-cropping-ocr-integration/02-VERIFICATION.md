# Verification Report: Phase 2 — Unified Image/Figure Cropping & OCR Integration

- **Phase:** Phase 2
- **Verifier:** `gsd-verifier` (Phase Verification Subagent)
- **Date:** 2026-05-28
- **Status:** `passed`
- **Score:** `9/9` Must-Haves Verified

---

## 1. Phase Goal

The goal of Phase 2 was to cleanly decouple image cropping, file-saving, optical character recognition (OCR), and vertical baseline subscript/superscript alignment from the CLI utility (`engines/extract_pdf.py`) into a unified utility library (`engines/utils.py`). This decoupled logic was then integrated into the main multiprocessing web pipeline (`engines/parser.py`) so that web-based document conversions automatically crop, save, and perform OCR on figures to the configured `img_path` (defaulting to a subfolder structure matching the source document name) while maintaining relative, portable cross-platform Markdown links. Finally, a robust, headless test suite was established to verify extraction boundaries and fallbacks under CI/CD environments.

---

## 2. Observable Truths Verified

The following table details the verification of the 9 core requirements and architectural decisions for Phase 2:

| Requirement / Decision | Type | Goal | Verification Method | Status |
| :--- | :--- | :--- | :--- | :--- |
| **IMG-01** | Requirement | Extract image cropping and OCR methods from CLI into a unified module. | Code structure review of `engines/utils.py`. | **Passed** |
| **IMG-02** | Requirement | Web parser automatically crops and saves embedded figures to `img_path`. | Pipeline configuration review in `engines/parser.py`. | **Passed** |
| **IMG-03** | Requirement | Save figures in a subfolder structure matching the source document name. | Directory resolution logic review in `engines/parser.py`. | **Passed** |
| **IMG-04** | Requirement | Unique filenames based on page numbers and sequential indexing (`p{page}_fig{index}.png`). | File-saving loop and chunking loop indexing verification. | **Passed** |
| **TEST-03** | Requirement | Automated tests validating cropping, scaling, saving, and baseline classification. | Execution of `tests/test_extraction_utils.py` and `tests/test_parser.py`. | **Passed** |
| **D-01** | Decision | Portable Relative Path mapping normalized with forward slashes (`/`). | Relative path mapping formula and normalization checks. | **Passed** |
| **D-02** | Decision | Dynamic GPU Fallback for EasyOCR with graceful CPU-only recovery. | Try/except recovery wrapper implementation review. | **Passed** |
| **D-03** | Decision | Silent Graceful Fallback for missing OCR binaries (pytesseract/EasyOCR). | Graceful degradation and warning propagation check. | **Passed** |
| **D-04** | Decision | Shared Module Constants for pixel thresholds. | Module-level constant declarations review. | **Passed** |

---

### Detailed Evidence & Verification Log

#### 1. IMG-01: Decoupled Unified Utility Module (`engines/utils.py`)
- **Evidence:** `engines/utils.py` successfully encapsulates all image cropping, file-saving, character translation maps, text cleaning/sanitization, EasyOCR/Tesseract handlers, and placeholder injection functions. It operates fully independently without back-importing from any CLI script.
- **Lines of Code Referenced:**
  - Character Maps and conversion helpers: [utils.py:L37-56](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/utils.py#L37-L56)
  - Filename & Markdown cleaning: [utils.py:L62-78](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/utils.py#L62-L78)
  - OCR Execution: [utils.py:L117-231](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/utils.py#L117-L231)
  - Figure Extraction and Markdown Injection: [utils.py:L236-311](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/utils.py#L236-L311)

#### 2. IMG-02: Web Parser Automated Cropping & Configured Paths
- **Evidence:** `engines/parser.py` loads user paths from `config.json` via `load_config()`. It enables picture generation with `pipeline_opts.generate_picture_images = True` and sets a high-fidelity image scale of `2.0`.
- **Lines of Code Referenced:**
  - Config Loading & Path Selection: [parser.py:L189-200](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/parser.py#L189-L200)
  - Pipeline Configuration: [parser.py:L223-231](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/parser.py#L223-L231)

#### 3. IMG-03: Subfolder Structure by Source Document Name
- **Evidence:** The extraction subfolder is dynamically constructed by sanitizing the source document filename and combining it with the configured `img_path_dir`.
- **Code Block:**
  ```python
  safe_name = sanitize_filename(os.path.basename(file_path))
  img_subdir = os.path.join(img_path_dir, f"{safe_name}_extracted")
  ```
  - Located at: [parser.py:L202-203](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/parser.py#L202-L203)

#### 4. IMG-04: Unique Filenames and Sequential Indexing Across Page Chunks
- **Evidence:** Cropped files are dynamically named `p{page}_fig{fig_idx}.{ext}`. In multi-page chunked PDF conversions (> 20 pages), sequential indexing is maintained globally using `running_figure_index` to prevent duplicate or overlapping indices between chunks.
- **Code Block:**
  ```python
  running_figure_index = 1
  for start in range(1, total_pages + 1, chunk_size):
      # ...
      fig_count, ocr_results = extract_images_with_ocr(
          doc=doc_chunk,
          img_subdir=img_subdir,
          safe_name=safe_name,
          start_index=running_figure_index,
          use_gpu=(resolved_device == "cuda"),
          rel_img_dir=rel_img_dir
      )
      running_figure_index += fig_count
  ```
  - Located at: [parser.py:L253-268](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/parser.py#L253-L268)

#### 5. TEST-03: Automated Test Suite Validating Image Operations
- **Evidence:** Headless mock unit test suites are fully implemented in `tests/test_extraction_utils.py` and `tests/test_parser.py` using `sys.modules` magic mocking for deep learning libraries. The entire test suite completes in under `0.3` seconds on the Windows environment.
- **Automated Test Run Output:**
  ```powershell
  python -m unittest discover -s tests -p "test_*.py"
  Ran 23 tests in 0.295s
  OK
  ```

#### 6. D-01: Portable Cross-Platform Markdown Links
- **Evidence:** Relative image link directories are dynamically computed relative to the saved Markdown file location. All backslashes (`\`) are normalized to forward slashes (`/`) for cross-platform rendering (Windows/Linux/macOS/Browser).
- **Code Block:**
  ```python
  rel_img_dir = os.path.relpath(img_subdir, md_path_dir).replace("\\", "/")
  ```
  - Located at: [parser.py:L205-206](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/parser.py#L205-L206)

#### 7. D-02: Dynamic GPU-to-CPU Fallback for EasyOCR
- **Evidence:** `get_easyocr_reader(use_gpu=True)` automatically intercepts CUDA/VRAM/driver allocation exceptions and instantly falls back to threads-safe CPU initialization.
- **Code Block:**
  ```python
  try:
      import easyocr
      # ...
      reader = easyocr.Reader(["en"], gpu=use_gpu, verbose=False)
      _easyocr_readers[use_gpu] = reader
      return reader
  except Exception as e:
      logger.warning(f"EasyOCR initialization failed with gpu={use_gpu}: {e}. Retrying fallback to CPU...")
      if use_gpu:
          return get_easyocr_reader(use_gpu=False)
      return None
  ```
  - Located at: [utils.py:L95-109](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/utils.py#L95-L109)

#### 8. D-03: Silent Graceful Degradation on Missing OCR Binaries
- **Evidence:** If PyTesseract or EasyOCR are missing, the system dynamically skips text extraction, saves cropped figure files, inserts standard Markdown image references, and collects descriptive warnings to propagate back through the multiprocessing queue for the web log.
- **Code Block:**
  ```python
  if not _pytesseract_ok:
      warnings_list.append("Tesseract OCR is not installed or not found at the configured path. Image OCR text generation was bypassed.")
  ```
  - Located at: [parser.py:L209-217](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/parser.py#L209-L217)

#### 9. D-04: Shared Architecture Constants
- **Evidence:** Module-level, highly-documented constants are configured inside `engines/utils.py`.
- **Code Block:**
  ```python
  _MIN_PX_SAVE = 80          # Minimum width/height in pixels to save a cropped figure to disk
  _MIN_PX_OCR = 8            # Minimum width/height in pixels to attempt OCR
  _MIN_OCR_CHARS = 2         # Minimum characters required to accept an OCR result
  _OCR_UPSCALE_TARGET = 80   # Upscale small inline images to this width/height before OCR
  ```
  - Located at: [utils.py:L14-17](file:///C:/Users/oedua/Meu%20Drive/Programa%C3%A7%C3%A3o/GitHub/Document-Extractor/engines/utils.py#L14-L17)

---

## 3. Gaps Summary

> [!NOTE]
> **No Gaps Found:** Every single requirement (IMG-01 to IMG-04, TEST-03) and architectural decision (D-01 to D-04) from both plans has been completely satisfied, verified, and backed by comprehensive, green-passing unit and integration tests.

---

## 4. Verification Metadata

- **Verifier ID:** `gsd-verifier`
- **Project Scope:** `Phase 2 — Unified Image/Figure Cropping & OCR Integration`
- **Validation Result:** `PASSED`
- **Verification Score:** `9/9`
- **Total Automated Tests Executed:** `23`
- **Total Automated Tests Passed:** `23`
- **Average Test Execution Time:** `0.295s`
- **Windows OS Verification:** Confirmed UTF-8 path compatibility and system-agnostic forward-slashed relative mappings.
