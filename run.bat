@echo off
chcp 65001 >nul

rem Run the Document Extractor Flask app
python "%~dp0app.py"
