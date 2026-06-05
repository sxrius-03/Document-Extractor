import unittest
from unittest.mock import patch, MagicMock
import os
import sys
import multiprocessing
import queue as pyqueue

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import (
    execute_native_folder_picker,
    check_directory_write_permissions,
    _tk_folder_picker_worker
)

class TestGUIProcessIsolation(unittest.TestCase):

    @patch("multiprocessing.Queue")
    @patch("multiprocessing.Process")
    def test_execute_folder_picker_success(self, mock_process_class, mock_queue_class):
        """Should return picked folder path successfully when picker worker terminates cleanly."""
        mock_queue = MagicMock()
        mock_queue.get.return_value = {"success": True, "path": "C:\\MockSelectedFolder"}
        mock_queue_class.return_value = mock_queue
        
        mock_proc = MagicMock()
        mock_proc.is_alive.return_value = False
        mock_process_class.return_value = mock_proc

        result = execute_native_folder_picker()
        self.assertTrue(result["success"])
        self.assertEqual(result["path"], "C:\\MockSelectedFolder")
        
        mock_proc.join.assert_called_once()

    @patch("multiprocessing.Queue")
    @patch("multiprocessing.Process")
    def test_execute_folder_picker_timeout(self, mock_process_class, mock_queue_class):
        """Should terminate active child process and return timeout error when queue get times out."""
        mock_queue = MagicMock()
        mock_queue.get.side_effect = pyqueue.Empty()
        mock_queue_class.return_value = mock_queue
        
        mock_proc = MagicMock()
        mock_proc.is_alive.return_value = True
        mock_process_class.return_value = mock_proc

        result = execute_native_folder_picker()
        self.assertFalse(result["success"])
        self.assertIn("timed out", result["error"])
        
        mock_proc.terminate.assert_called_once()
        mock_proc.join.assert_called_once()

    def test_check_directory_write_permissions_success(self):
        """Should return (True, None) for a valid writable folder."""
        import tempfile
        temp_dir = tempfile.mkdtemp()
        try:
            is_writable, err = check_directory_write_permissions(temp_dir)
            self.assertTrue(is_writable)
            self.assertIsNone(err)
            
            # Check no probe file remained
            files = os.listdir(temp_dir)
            probe_files = [f for f in files if f.startswith(".extract_test_write_")]
            self.assertEqual(len(probe_files), 0)
        finally:
            os.rmdir(temp_dir)

    def test_check_directory_write_permissions_invalid_path(self):
        """Should return (False, error) when target path is invalid or non-existent."""
        is_writable, err = check_directory_write_permissions("C:\\non_existent_folder_xyz_123")
        self.assertFalse(is_writable)
        self.assertIn("does not exist", err)

    def test_check_directory_write_permissions_empty_path(self):
        """Should return (False, error) when directory path is empty."""
        is_writable, err = check_directory_write_permissions("")
        self.assertFalse(is_writable)
        self.assertIn("empty", err)

if __name__ == "__main__":
    unittest.main()
