# Testing Architecture and Coverage

This document outlines the testing strategy, framework setup, test history analysis, and future test expansion plan for the `Document-Extractor` application.

---

## 1. Testing Framework and Setup

The application is structured to use Python’s built-in **`unittest`** library, supplemented by **`unittest.mock`** (using the `@patch` decorator). This maintains zero external testing dependencies, ensuring lightweight and extremely fast test suites.

### 1.1 Mocking Strategy for Heavy Dependencies
Because document parsing is powered by deep learning frameworks (IBM's `docling` and `PyTorch`), executing full-fidelity tests on local systems or CI environments:
- Requires massive GPU resources and heavy library compilation.
- Can download gigabytes of model weights during test initialization.
- Causes CPU/memory bottlenecks in containerized CI runners.

**Standard Policy**: All logic, configuration routing, and state transition tests must strictly mock hardware capabilities, PyTorch loading state, and Docling converter functions using `unittest.mock.patch`. Raw document parsing tests are reserved for isolated integration testing environments.

---

## 2. History of Config Tests (Deleted File Analysis)

In recent codebase history, the test suite `tests/test_config.py` was **deleted** (Commit: `4dd1223f2b82f058024b167cefbdcca8d1376bff`). 

### 2.1 Why the Original Tests Broke
The original test suite attempted to force the engine into simulation/fallback mode by patching a global status variable:
```python
self.docling_patcher = patch("engines.parser.DOCLING_AVAILABLE", False)
```
During subsequent optimizations to speed up application startup, the parser was refactored to use **lazy imports** and status check helper functions:
```python
# Refactored engines/parser.py
_DOCLING_AVAILABLE = None

def check_docling():
    global _DOCLING_AVAILABLE
    if _DOCLING_AVAILABLE is None:
        try:
            from docling.document_converter import DocumentConverter
            _DOCLING_AVAILABLE = True
        except ImportError:
            _DOCLING_AVAILABLE = False
    return _DOCLING_AVAILABLE
```
Since `engines.parser.DOCLING_AVAILABLE` no longer existed, the unit tests crashed during initialization with an `AttributeError` during patching, leading to the deletion of the test file.

### 2.2 Re-establishing the Configuration Test Suite
To restore the test suite, the patching mechanism must target the helper checking functions `check_docling` and `check_torch` instead of module variables. 

Below is the corrected standard pattern for the restored `tests/test_config.py` suite:

```python
import unittest
from unittest.mock import patch
import os
import sys

# Add root folder to sys.path so we can import modules properly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engines.parser import parse_document

class TestConfigResolution(unittest.TestCase):

    def setUp(self):
        # Corrected: Patch the check helper functions to prevent model loading
        self.docling_patcher = patch("engines.parser.check_docling", return_value=False)
        self.torch_patcher = patch("engines.parser.check_torch", return_value=False)
        self.docling_patcher.start()
        self.torch_patcher.start()

    def tearDown(self):
        self.docling_patcher.stop()
        self.torch_patcher.stop()

    @patch("engines.parser.load_config")
    @patch("engines.parser.get_hardware_status")
    def test_cpu_device_resolution(self, mock_hw, mock_load_config):
        """Should always resolve to CPU when device config is explicitly cpu"""
        mock_load_config.return_value = {"device": "cpu"}
        mock_hw.return_value = {
            "cuda_available": True,  # CPU is forced even if GPU is active
            "gpu_name": "NVIDIA RTX 4090",
            "docling_available": False,
            "torch_available": True
        }
        
        result = parse_document("dummy_file.pdf")
        
        self.assertTrue(result["success"])
        self.assertEqual(result["device_used"], "cpu")
        self.assertEqual(result.get("warning"), "Docling is not installed. Running in simulation mode.")
```

---

## 3. Comprehensive Quality Testing Plan

To achieve robust test coverage, developers should implement tests targeting the following critical application components:

### 3.1 Parser Configuration & Device Resolution
- **Test Target**: `engines/parser.py:parse_document` and `get_hardware_status`.
- **Scenarios to Cover**:
  1. *GPU Explicitly Set & Available*: Verifies the engine resolves device to `"cuda"`.
  2. *GPU Explicitly Set & Unavailable*: Verifies graceful CPU fallback with a Portuguese/English fallback warning string.
  3. *Auto Option (CUDA Available)*: Automatically selects `"cuda"`.
  4. *Auto Option (CUDA Unavailable)*: Automatically falls back to `"cpu"`.
  5. *Corrupt Config Handling*: Mock configuration loading throwing file access exceptions, verifying fallback defaults to `"auto"`.

### 3.2 Thread-Level Task Cancellation
- **Test Target**: `app.py:async_parse_task` monitor loops.
- **Scenarios to Cover**:
  1. *Task Interruption*: Setting `TASKS[task_id]["cancel_requested"] = True` while the subprocess is still active.
  2. *Resource Release*: Asserting that the worker process receives a `process.terminate()` call and thread resources are clean-joined.
  3. *State Consistency*: Ensuring the task state transitions from `"processing"` to `"failed"` with the error `"Cancelled by user"`.

### 3.3 Large PDF Chunked Parsing Logic
- **Test Target**: `engines/parser.py:parse_document` large file pipeline.
- **Scenarios to Cover**:
  1. *Standard Conversion (<20 pages)*: Mock `pypdfium2.PdfDocument` page count to 10. Assert that `converter.convert` is called exactly once.
  2. *Chunked Conversion (>20 pages)*: Mock page count to 45. Assert that chunk loops are triggered three times (`page_range=(1,20)`, `(21,40)`, `(41,45)`).
  3. *Memory Recovery Calls*: Assert that `gc.collect()` and `torch.cuda.empty_cache()` are invoked on every chunk boundary to prevent RAM exhaustion.

### 3.4 Process-Level Isolation & Crashes
- **Test Target**: `app.py:async_parse_task` process management.
- **Scenarios to Cover**:
  1. *Subprocess Crashed (Segfault/OOM)*: Inject `process.exitcode = -11` (or non-zero). Verify that the background thread catches the crash, terminates safely, and sets task state to `"failed"`.
  2. *Subprocess Empty Queue Exception*: Mock the process ending without raising an exitcode, ensuring `"Unknown error: Process exited without returning data."` is logged correctly.

### 3.5 Flask API Routes Integration
- **Test Target**: `app.py` endpoint routes.
- **Scenarios to Cover**:
  1. *Config POST validation*: Test `/api/config` with payload `{"device": "unsupported_name"}`. Assert status code is `400` with the response `"Invalid device selection"`.
  2. *Missing Local File POST*: Test `/api/process-local-file` with non-existent system paths, asserting standard return is `400 Bad Request`.
  3. *Cancellation API Method*: Assert `/api/cancel/<task_id>` returns proper error states when active tasks do not exist or are already in a terminal state.

---

## 4. How to Run the Test Suite

Once tests are created under the `tests/` directory at the project root, execute them using the standard Python test discovery runner:

### 4.1 Running All Unit Tests
Open a terminal in the root directory of the workspace and run:
```powershell
python -m unittest discover -s tests -p "test_*.py"
```

### 4.2 Running a Single Test File
To run a specific test suite directly (e.g., `tests/test_config.py`):
```powershell
python -m unittest tests/test_config.py
```

### 4.3 Running Tests in Verbose Mode
For detailed information about each test case execution status:
```powershell
python -m unittest -v tests/test_config.py
```
