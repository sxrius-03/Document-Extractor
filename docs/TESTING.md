# Testing — Document Extractor


## Overview

The test suite uses Python's built-in `unittest` framework with `unittest.mock` for patching heavy dependencies (Docling, PyTorch, CUDA). Every test runs **headless** and without GPU hardware or Docling installed: no test ever loads a real model.

The GUI tests need Qt to run without a display. `tests/__init__.py` sets
`QT_QPA_PLATFORM=offscreen` for the whole package, so a new test file inherits
it instead of having to remember the local `setdefault`.

---

## Running Tests

```powershell
# Preferred entry point: sets the offscreen platform and returns the exit code
powershell -File .un_tests.ps1
```

```bash
# Run all tests
python -m unittest discover -s tests

# Run a specific test file
python -m unittest tests.test_config
python -m unittest tests.test_parser
python -m unittest tests.test_extraction_utils

# Verbose output
python -m unittest discover -s tests -v
```

Expected output (119 tests at the time of writing; the number grows with the
suite, the `OK` does not):
```
Ran 119 tests in ~14s
OK
```

---

## Test Files

### `tests/test_config.py` — Configuration & Extraction Logic

Tests the config I/O and device-selection behavior in `engines/parser.py`.

| Test | Description |
|------|-------------|
| `test_cpu_fallback_when_gpu_unavailable` | Device set to `"gpu"` but CUDA probe returns `False` → falls back to CPU with a warning |
| `test_device_forced_to_cpu` | Device set to `"cpu"` even when CUDA is available → always uses CPU |
| `test_simulation_fallback_when_docling_missing` | Docling not installed → returns simulation Markdown with `"Docling Library Not Detected"` |
| `test_config_load_and_save` | Round-trips `device`, `md_path`, `img_path`, `num_threads` through `save_config` / `load_config` |
| `test_config_load_default_when_missing` | Missing `config.json` → `load_config()` returns `{"device": "auto"}` |

**Mocking strategy:**
- `engines.parser.CONFIG_PATH` is patched to a `tempfile.mkstemp()` path so tests never touch the real `config.json`.
- `check_docling` and `check_torch` are patched at the module level to `False` for headless speed.
- `_probe_cuda_subprocess` is patched per test to inject controlled CUDA results.

### `tests/test_parser.py` — Parser Unit Tests

Tests the extraction pipeline including the simulation mode path and error handling.

### `tests/test_extraction_utils.py` — Utility Function Tests

Tests OCR helpers, image utilities, and Markdown cleaning functions in `engines/utils.py`.

### `tests/test_parser_events.py` — Worker Event Protocol

`parse_document(file_path, on_event=None)` streams tagged events. Covers the
old contract still holding when `on_event` is omitted, and the worker always
terminating the queue with a single `{"type": "result"}`, crash included.

### `tests/test_settings_panel.py` — Settings Panel

Startup must not rewrite `config.json` (signals are connected only after the
widgets hydrate), the 7-key schema round-trips, and `_is_writable_dir` rejects
a protected directory instantly.

### `tests/test_queue_table.py` — Drop Queue

Format filter, row/status handling, status colors, and the empty state.

### `tests/test_log_console.py` — Log Console

Level colors, read-only, scroll lock, and HTML in a message being escaped
rather than rendered.

### `tests/test_pipeline.py` — Extraction Runner

Queue draining, `queue.Empty` treated as "nothing new", and `result` ending
the run. No real process is spawned.

### `tests/test_main_window.py` — Window Wiring

Panels, event routing, queue processing, and cancellation.

### `tests/test_theme.py` — Design Tokens

Every color token is hex (Qt's QSS parser has no `oklch()`), the stylesheet
covers every widget, and **WCAG contrast ratios are computed from the tokens**:
body text below 4.5:1 fails the suite.

### `tests/test_markdown_output.py` and `tests/test_e2e_flow.py`

The `.md` actually reaching disk, and the full drop-to-result flow with a fake
worker.

---

## Writing New Tests

### Conventions

1. Place test files in `tests/` with the prefix `test_`.
2. Extend `unittest.TestCase`.
3. Use `setUp` / `tearDown` for resource setup and cleanup.
4. Mock all external I/O — never read/write real `config.json` or real files in unit tests.
5. Patch at the module level (e.g., `engines.parser.check_docling`) not the import level.

### Example: Adding a Test for a New Engine

```python
import unittest
from unittest.mock import patch, MagicMock
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engines.extract_docx import extract

class TestDocxExtraction(unittest.TestCase):
    def test_returns_markdown_string(self):
        result = extract("tests/fixtures/sample.docx", config={"device": "cpu"})
        self.assertTrue(result["success"])
        self.assertIsInstance(result["text"], str)
        self.assertGreater(len(result["text"]), 0)
```

### Patching CUDA for Tests

Any test that invokes `parse_document()` or `get_hardware_status()` must patch the CUDA probe to avoid a 180-second subprocess timeout:

```python
@patch("engines.parser._probe_cuda_subprocess")
@patch("engines.parser.check_torch", return_value=True)
def test_something(self, mock_torch, mock_probe):
    mock_probe.return_value = {
        "cuda_available": False,
        "gpu_name": None,
        "vram_total_gb": None,
        "vram_free_gb": None,
        "cuda_error": None,
    }
    result = parse_document("dummy.pdf")
    ...
```

---

## A green suite is the floor, not the proof

A test that has never been seen failing is not evidence. Before claiming a
guard works, **break the code on purpose and watch the test go red**, then
restore it. Guards that were proven this way:

| Break | Test that catches it |
|---|---|
| `_connect_signals()` moved above `_apply_config()` | `test_startup_does_not_rewrite_the_file` |
| `os.access` back in place of the write probe | `test_protected_dir_is_rejected_fast` |
| `_start_next()` removed from `_on_finished` | queue advance tests |
| Cancel no longer restoring the buttons | `test_cancel_restores_the_buttons` |
| Empty-state message changed to "Nada aqui" | the two empty-state message tests |

## Coverage

- ✅ Config round-trip, missing file fallback, and the 7-key schema
- ✅ GPU → CPU fallback, forced CPU, simulation mode without Docling
- ✅ Utility functions (OCR, image extraction, Markdown cleaning)
- ✅ Tagged worker event protocol, crash included
- ✅ Headless GUI: settings panel, drop queue, log console, window wiring
- ✅ Cancellation and queue advance
- ✅ Design tokens with measured contrast
- ✅ Markdown written to disk and the end-to-end flow

Not covered:

- The real Docling path with a live model. Verified by hand against a real
  8-page PDF (21s on CUDA, 5 figures cropped); never in the suite.
- Chunked parsing of a PDF over 20 pages.
