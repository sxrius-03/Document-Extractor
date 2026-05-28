# Phase 1 Technical Research: Config Path Selector & Testing Setup

This document outlines the concrete technical architecture, design patterns, and validation structures for Phase 1. It acts as a prescriptive technical specification for the planner and developers.

---

## 1. Tkinter Multiprocessing Integration Architecture

### 1.1 The Threading Conundrum in Flask
Flask serves incoming requests concurrently using worker threads. Tkinter relies heavily on **Tcl/Tk**, a GUI toolkit that is not thread-safe. Tcl/Tk is bound to the thread in which it was initialized. If spawned inside a non-main worker thread (like a Flask request thread):
1. **Silent Freezes**: Thread collisions can cause Tcl to block indefinitely waiting for lock acquisitions.
2. **Access Violations**: Memory segmentation faults occur when child threads attempt to update GUI states belonging to parent handles on Windows.
3. **Z-Order/Focus Issues**: Dialog windows often spawn *behind* the active web browser window without user focus.
4. **Headless Failures**: Running Tcl/Tk directly inside SSH, headless containers, or CI environments without a display buffer instantly throws `TclError`.

### 1.2 Isolated Subprocess Design (`multiprocessing.Process`)
To isolate the GUI interpreter from the Flask core, the Tkinter directory and file dialogs must be run inside a standalone **`multiprocessing.Process`**. This decouples the GUI loop entirely, executing it on the child process's main thread.

```
+--------------------+            +-----------------------+
| Flask Server Thread| ---------> | multiprocessing.Queue | <----------+
+--------------------+            +-----------------------+            |
          |                                                            |
          | Spawns                                                     | Pushes Path
          v                                                            |
+--------------------+                                        +------------------+
| Isolated Process   | -------------------------------------> | Tkinter Dialog   |
| (Main OS Thread)   |   Initializes root tk.Tk() hide / top  | (askdirectory)   |
+--------------------+                                        +------------------+
```

### 1.3 Windows-Specific Native Focus Configuration
To make the Tkinter dialog a native topmost window on Windows, the hidden root window must be configured with specific window attributes:
- **`root.withdraw()`**: Prevents the standard blank Tkinter frame from displaying.
- **`root.attributes('-topmost', True)`**: Injects the `WS_EX_TOPMOST` extended window style flags in the Win32 window manager, placing the dialog above the web browser.
- **`root.lift()`** and **`root.focus_force()`**: Programmatically forces keyboard and mouse focus onto the dialog window.
- **`root.destroy()`**: Completely disposes of underlying Tk handles upon dialog exit.

### 1.4 Code Blueprint: Multiprocessing Dialog Picker
```python
import multiprocessing
import queue as pyqueue
from flask import jsonify

def _tk_folder_picker_worker(queue_channel):
    """Worker target executing inside a dedicated child process."""
    import tkinter as tk
    from tkinter import filedialog
    try:
        root = tk.Tk()
        root.withdraw()
        # Windows-specific topmost styling & focus injection
        root.attributes('-topmost', True)
        root.lift()
        root.focus_force()
        
        # Open directory dialog
        selected_path = filedialog.askdirectory(title="Select Extracted Output Directory")
        root.destroy()
        
        # Push resulting path (or empty string if cancelled) back to queue
        queue_channel.put({"success": True, "path": selected_path})
    except Exception as e:
        queue_channel.put({"success": False, "error": str(e)})

def execute_native_folder_picker():
    """
    Executes the folder picker worker inside an isolated process.
    Guarantees thread-safe UI execution without blocking the Flask main loop.
    """
    q = multiprocessing.Queue()
    process = multiprocessing.Process(target=_tk_folder_picker_worker, args=(q,))
    process.start()
    
    try:
        # 300 second (5 min) user interaction timeout to prevent orphaned processes
        result = q.get(timeout=300)
    except pyqueue.Empty:
        result = {"success": False, "error": "Folder selection interaction timed out."}
        if process.is_alive():
            process.terminate()
    finally:
        process.join()
        
    return result
```

---

## 2. Active Directory Write Validation Policy on Windows

### 2.1 The Failure of `os.access`
Standard Python calls like `os.access(path, os.W_OK)` are highly unreliable on Windows environments. They only check the read-only attribute byte of the directory. They **do not** validate complex system constraints:
- **Windows Access Control Lists (ACLs)**: Group policies or user permission profiles.
- **User Account Control (UAC)**: Restrictive administrative write access.
- **System Folders**: Restrictions on folders like `C:\Windows` or `C:\Program Files`.
- **Active Network Drive Permissions**: Read-only SMB/DFS shares.

### 2.2 Active Write Probe Pattern
To ensure bulletproof validation before configuring target directories:
1. Generate a unique, hidden temporary file inside the target directory.
2. Attempt to open, write a small string, flush buffers, and close the file.
3. Immediately unlink (delete) the temporary probe file.
4. Capture all raised permissions or IO exceptions defensively, map them to standard errors, and block the configuration save sequence if access fails.

```python
import os
import uuid

def check_directory_write_permissions(directory_path: str) -> tuple[bool, str | None]:
    """
    Actively probes write access in a Windows directory by attempting an atomic write-and-delete.
    Returns (True, None) if successful, or (False, error_reason) on failure.
    """
    if not directory_path:
        return False, "Target path is empty."
        
    if not os.path.isdir(directory_path):
        return False, "The specified path does not exist or is not a valid directory."
        
    # Generate unique hidden test file to avoid locks or collisions
    probe_filename = f".extract_test_write_{uuid.uuid4().hex}"
    probe_filepath = os.path.join(directory_path, probe_filename)
    
    try:
        # 1. Attempt File Write
        with open(probe_filepath, "w", encoding="utf-8") as test_file:
            test_file.write("document_extractor_write_probe")
            
        # 2. Attempt File Clean-up
        os.remove(probe_filepath)
        return True, None
        
    except PermissionError:
        return False, f"Permission Denied: Write access is restricted for directory '{directory_path}'."
    except FileNotFoundError:
        return False, f"Path not found: Target path '{directory_path}' is invalid."
    except OSError as e:
        return False, f"Storage access error: Unable to read/write on drive. OS Error: {e.strerror}"
```

---

## 3. Lazy Helper Mocking and Config Testing Pattern

### 3.1 Startup Optimization Pitfalls
To optimize startup speed and support simulation fallbacks, references to `docling` and `torch` libraries are deferred using lazy-loading helper functions:
- `engines/parser.py:check_docling()`
- `engines/parser.py:check_torch()`

Mocking old module-level variables (e.g. `DOCLING_AVAILABLE`) is obsolete and raises `AttributeError`. Modern unit tests must mock these checker helper functions directly to completely bypass loading deep learning modules during test cycles.

### 3.2 Prescriptive Mock Pattern for `tests/test_config.py`
The following mock strategy ensures unit tests run in **milliseconds** in a completely headless CI/CD pipeline, with zero dependencies on CUDA GPU drivers, PyTorch, or the Hugging Face Docling weights repository.

```python
import unittest
from unittest.mock import patch, MagicMock
import os
import sys

# Append root to path for absolute imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engines.parser import parse_document

class TestConfigResolution(unittest.TestCase):

    def setUp(self):
        # 1. Patch lazy loader functions to return False by default.
        # This blocks standard PyTorch and Docling imports during tests.
        self.docling_patcher = patch("engines.parser.check_docling", return_value=False)
        self.torch_patcher = patch("engines.parser.check_torch", return_value=False)
        
        self.mock_check_docling = self.docling_patcher.start()
        self.mock_check_torch = self.torch_patcher.start()

    def tearDown(self):
        self.docling_patcher.stop()
        self.torch_patcher.stop()

    @patch("engines.parser.load_config")
    @patch("engines.parser._probe_cuda_subprocess")
    def test_cpu_fallback_when_gpu_unavailable(self, mock_probe_cuda, mock_load_config):
        """Should fall back to CPU and return warnings if GPU is selected but CUDA is unavailable."""
        # Arrange
        mock_load_config.return_value = {"device": "gpu"}
        self.mock_check_torch.return_value = True  # Torch is installed
        mock_probe_cuda.return_value = {
            "cuda_available": False,  # GPU drivers missing
            "gpu_name": None,
            "vram_total_gb": None,
            "vram_free_gb": None,
            "cuda_error": None
        }

        # Act
        result = parse_document("sample.pdf")

        # Assert
        self.assertTrue(result["success"])
        self.assertEqual(result["device_used"], "cpu")
        self.assertIn("Fell back to CPU", result["warning"])

    @patch("engines.parser.load_config")
    @patch("engines.parser._probe_cuda_subprocess")
    def test_device_forced_to_cpu(self, mock_probe_cuda, mock_load_config):
        """Should force CPU usage when device is set to CPU, even if CUDA is available."""
        # Arrange
        mock_load_config.return_value = {"device": "cpu"}
        self.mock_check_torch.return_value = True
        mock_probe_cuda.return_value = {
            "cuda_available": True,  # Hardware is capable
            "gpu_name": "NVIDIA GeForce RTX 4080",
            "vram_total_gb": 16.0,
            "vram_free_gb": 14.5,
            "cuda_error": None
        }

        # Act
        result = parse_document("sample.pdf")

        # Assert
        self.assertTrue(result["success"])
        self.assertEqual(result["device_used"], "cpu")
```

---

## 4. Validation Architecture

To ensure 100% test coverage and runtime stability, Phase 1 introduces a dedicated **Validation Architecture**.

### 4.1 Folder and File Structure
All automated tests are grouped inside the `/tests` folder. 
```text
tests/
├── __init__.py
├── test_config.py       # Hardware checks, device resolution and configuration defaults
├── test_api.py          # Flask endpoint testing (/api/select-folder, permission errors)
└── test_gui_process.py  # Validation of multiprocessing queue transitions & subprocess lifecycles
```

### 4.2 Core Assertion Matrix

| Test Suite | Target Component | Mock / Injection Point | Primary Assertions |
| :--- | :--- | :--- | :--- |
| **test_config.py** | `get_hardware_status()` | Mock `_probe_cuda_subprocess` returns Blackwell driver timeout. | `self.assertFalse(result["cuda_available"])`<br>`self.assertIn("timed out", result["cuda_error"])` |
| **test_config.py** | `parse_document()` | Mock `check_docling` -> `False` (Simulation Mode). | `self.assertTrue(result["success"])`<br>`self.assertIn("Simulated Extraction", result["text"])` |
| **test_api.py** | `/api/select-folder` | Mock `execute_native_folder_picker` returning write-restricted dir. | HTTP Status Code `400`<br>`self.assertFalse(response.json["success"])`<br>`self.assertIn("Permission Denied", response.json["error"])` |
| **test_api.py** | `/api/select-folder` | Mock `execute_native_folder_picker` returning a successful path. | HTTP Status Code `200`<br>`self.assertTrue(response.json["success"])`<br>`self.assertEqual(response.json["path"], mock_path)` |
| **test_gui_process.py**| `execute_native_folder_picker` | Mock `multiprocessing.Process` starting up and queue timeouts. | `self.assertFalse(result["success"])`<br>`self.assertIn("timed out", result["error"])` |
| **test_gui_process.py**| `execute_native_folder_picker` | Mock `tkinter.filedialog.askdirectory` returning selected path. | `self.assertTrue(result["success"])`<br>`self.assertEqual(result["path"], expected_path)` |

---

## 5. Technical Execution Recommendations

1. **Keep Imports Local in Workers**: Inside picker workers, always import `tkinter` and `filedialog` locally. This prevents global namespaces in Flask thread forks from loading GUI bindings.
2. **Explicit Process Join in `finally`**: Ensure the child process is terminated and joined inside a `finally` block to protect the system from memory leaks and prevent runaway zombie picker processes.
3. **Graceful UI Errors**: The web frontend must display directory permission errors as descriptive, distinct red toast alerts to guide the user (e.g. telling them that write permission to `C:\Program Files` is denied).
