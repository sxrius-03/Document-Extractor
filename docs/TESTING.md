# Testing — Document Extractor

<!-- GSD-DOCS:generated -->

## Overview

The test suite uses Python's built-in `unittest` framework with `unittest.mock` for patching heavy dependencies (Docling, PyTorch, CUDA). All 14 tests run without GPU hardware or Docling installed.

---

## Running Tests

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

Expected output:
```
Ran 14 tests in ~9s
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

## Test Coverage

The current suite covers:

- ✅ Config round-trip (load + save)
- ✅ Config missing file fallback
- ✅ GPU → CPU fallback when CUDA unavailable
- ✅ CPU forced mode
- ✅ Simulation mode when Docling not installed
- ✅ Utility functions (OCR, image extraction, Markdown cleaning)

Planned in Phase 7:
- GUI headless testing via `pytest-qt`
- Worker thread signal/slot testing
- Drag-and-drop queue state tests
