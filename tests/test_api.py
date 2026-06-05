import unittest
from unittest.mock import patch, MagicMock
import os
import sys
import json

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app

class TestFolderSelectionAPI(unittest.TestCase):

    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True

    @patch("app.execute_native_folder_picker")
    @patch("app.check_directory_write_permissions")
    def test_select_folder_success(self, mock_permissions, mock_picker):
        """Should return HTTP 200 with path when directory selection is valid and writable."""
        mock_picker.return_value = {"success": True, "path": "C:\\valid\\user\\path"}
        mock_permissions.return_value = (True, None)

        response = self.app.get("/api/select-folder")
        self.assertEqual(response.status_code, 200)
        
        data = json.loads(response.data)
        self.assertTrue(data["success"])
        self.assertEqual(data["path"], "C:\\valid\\user\\path")

    @patch("app.execute_native_folder_picker")
    def test_select_folder_cancel(self, mock_picker):
        """Should return HTTP 200 with empty path when user cancels selection."""
        mock_picker.return_value = {"success": True, "path": ""}

        response = self.app.get("/api/select-folder")
        self.assertEqual(response.status_code, 200)
        
        data = json.loads(response.data)
        self.assertTrue(data["success"])
        self.assertEqual(data["path"], "")

    @patch("app.execute_native_folder_picker")
    @patch("app.check_directory_write_permissions")
    def test_select_folder_write_restricted(self, mock_permissions, mock_picker):
        """Should return HTTP 400 with Permission Denied error when folder is write-restricted."""
        mock_picker.return_value = {"success": True, "path": "C:\\Windows"}
        mock_permissions.return_value = (False, "Permission Denied: Write access is restricted for directory 'C:\\Windows'.")

        response = self.app.get("/api/select-folder")
        self.assertEqual(response.status_code, 400)
        
        data = json.loads(response.data)
        self.assertFalse(data["success"])
        self.assertIn("Permission Denied", data["error"])

    @patch("app.execute_native_folder_picker")
    def test_select_folder_timeout(self, mock_picker):
        """Should return HTTP 400 with Timeout error when dialog times out."""
        mock_picker.return_value = {"success": False, "error": "Folder selection interaction timed out."}

        response = self.app.get("/api/select-folder")
        self.assertEqual(response.status_code, 400)
        
        data = json.loads(response.data)
        self.assertFalse(data["success"])
        self.assertIn("timed out", data["error"])

if __name__ == "__main__":
    unittest.main()
