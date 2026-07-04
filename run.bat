@echo off
chcp 65001 >nul

rem Run the Document Extractor desktop app
python "%~dp0main.py"
