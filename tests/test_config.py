import unittest
from unittest.mock import patch, MagicMock
import os
import sys
import tempfile
import json

# Add parent path to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import engines.parser as parser
from engines.parser import parse_document, load_config, get_hardware_status
from app import save_config

class TestConfigResolution(unittest.TestCase):

    def setUp(self):
        # 1. Setup temp config file
        self.temp_config_fd, self.temp_config_path = tempfile.mkstemp()
        
        # Patch CONFIG_PATH in engines.parser and app
        self.patch_config_path_parser = patch("engines.parser.CONFIG_PATH", self.temp_config_path)
        self.patch_config_path_app = patch("app.CONFIG_PATH", self.temp_config_path)
        self.patch_config_path_parser.start()
        self.patch_config_path_app.start()

        # 2. Patch lazy loaders to False by default to run headlessly/fast
        self.docling_patcher = patch("engines.parser.check_docling", return_value=False)
        self.torch_patcher = patch("engines.parser.check_torch", return_value=False)
        self.mock_check_docling = self.docling_patcher.start()
        self.mock_check_torch = self.torch_patcher.start()

    def tearDown(self):
        self.docling_patcher.stop()
        self.torch_patcher.stop()
        self.patch_config_path_parser.stop()
        self.patch_config_path_app.stop()
        try:
            os.close(self.temp_config_fd)
        except OSError:
            pass
        try:
            os.remove(self.temp_config_path)
        except OSError:
            pass

    @patch("engines.parser.load_config")
    @patch("engines.parser._probe_cuda_subprocess")
    def test_cpu_fallback_when_gpu_unavailable(self, mock_probe_cuda, mock_load_config):
        """Should fall back to CPU and return warnings if GPU is selected but CUDA is unavailable."""
        mock_load_config.return_value = {"device": "gpu"}
        self.mock_check_torch.return_value = True  # Torch is installed
        mock_probe_cuda.return_value = {
            "cuda_available": False,  # GPU drivers missing
            "gpu_name": None,
            "vram_total_gb": None,
            "vram_free_gb": None,
            "cuda_error": None
        }

        result = parse_document("sample.pdf")
        self.assertTrue(result["success"])
        self.assertEqual(result["device_used"], "cpu")
        self.assertIn("Fell back to CPU", result["warning"])

    @patch("engines.parser.load_config")
    @patch("engines.parser._probe_cuda_subprocess")
    def test_device_forced_to_cpu(self, mock_probe_cuda, mock_load_config):
        """Should force CPU usage when device is set to CPU, even if CUDA is available."""
        mock_load_config.return_value = {"device": "cpu"}
        self.mock_check_torch.return_value = True
        mock_probe_cuda.return_value = {
            "cuda_available": True,
            "gpu_name": "NVIDIA GeForce RTX 4080",
            "vram_total_gb": 16.0,
            "vram_free_gb": 14.5,
            "cuda_error": None
        }

        result = parse_document("sample.pdf")
        self.assertTrue(result["success"])
        self.assertEqual(result["device_used"], "cpu")

    def test_simulation_fallback_when_docling_missing(self):
        """Should run in simulation mode and return simulated markdown when docling is missing."""
        self.mock_check_docling.return_value = False
        result = parse_document("mock.pdf")
        self.assertTrue(result["success"])
        self.assertIn("Docling Library Not Detected", result["text"])
        self.assertIn("Simulated Extraction Output", result["text"])

    def test_config_load_and_save(self):
        """Should persist config fields to disk and load them back correctly."""
        test_data = {
            "device": "cpu",
            "md_path": "C:\\temp",
            "img_path": "C:\\temp\\img",
            "num_threads": 8
        }
        
        # Save to mock config path
        saved = save_config(test_data)
        self.assertTrue(saved)
        
        # Load and verify
        loaded = load_config()
        self.assertEqual(loaded["device"], "cpu")
        self.assertEqual(loaded["md_path"], "C:\\temp")
        self.assertEqual(loaded["img_path"], "C:\\temp\\img")
        self.assertEqual(loaded["num_threads"], 8)

    def test_config_load_default_when_missing(self):
        """Should load default config when config file does not exist."""
        os.close(self.temp_config_fd)
        try:
            os.remove(self.temp_config_path)
        except OSError:
            pass
        
        loaded = load_config()
        self.assertEqual(loaded, {"device": "auto"})

if __name__ == "__main__":
    unittest.main()
