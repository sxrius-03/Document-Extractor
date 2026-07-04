# Getting Started — Document Extractor

<!-- GSD-DOCS:generated -->

This guide walks you through installing and running Document Extractor for the first time.

---

## Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Python | 3.10+ | Required |
| PyQt6 | latest | Required |
| Docling | 2.x | Optional (simulation mode if absent) |
| CUDA PyTorch | 2.11+ cu128 | Optional (GPU acceleration) |
| Tesseract OCR | 5.x | Optional (image-level text extraction) |

---

## Step 1 — Clone the Repository

```bash
git clone <your-repo-url>
cd Document-Extractor
```

---

## Step 2 — Install Python Dependencies

Install all pinned dependencies from `requirements.txt`:

```bash
pip install -r requirements.txt
```

> [!TIP]
> Use a virtual environment to avoid conflicts with other projects:
> ```bash
> python -m venv .venv
> .venv\Scripts\activate   # Windows
> pip install -r requirements.txt
> ```

---

## Step 3 — (Optional) Install GPU-Accelerated PyTorch

For NVIDIA GPUs with CUDA 12.8 support:

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
```

If skipped, the application will use CPU mode automatically.

---

## Step 4 — (Optional) Install Docling

Docling is the layout analysis engine. Without it, the app runs in simulation mode (returns mock Markdown):

```bash
pip install docling
```

---

## Step 5 — (Optional) Install Tesseract OCR

Tesseract is used for image-level text extraction from figures and inline formulas.

1. Download the installer from: https://github.com/UB-Mannheim/tesseract/wiki
2. Install to the **default path**: `C:\Program Files\Tesseract-OCR\tesseract.exe`
3. Download Portuguese language data (`por.traineddata`) to `~/.tessdata/`

---

## Step 6 — Run the Application

```bash
python main.py
```

The window opens with the `Fusion` Qt style and a 1024×768 default size.

---

## Step 7 — Configure Output Paths (optional)

Edit `config.json` in the project root to set default output directories:

```json
{
  "device": "auto",
  "md_path": "C:/Users/you/Documents/extracted",
  "img_path": "",
  "num_threads": 4
}
```

See [Configuration](CONFIGURATION.md) for the full reference.

---

## Verifying Installation

Run the test suite to confirm the core engines are working:

```bash
python -m unittest discover -s tests
```

Expected output:
```
Ran 14 tests in ~9s
OK
```

---

## Troubleshooting

### App starts but extraction fails silently
- Check that Docling is installed: `python -c "import docling; print('ok')"`
- If not installed, extraction returns a simulation Markdown — this is expected behavior.

### CUDA not detected
- Confirm your GPU is NVIDIA and CUDA drivers are installed.
- Check `config.json`: set `"device": "gpu"` to force GPU and surface error messages.
- The CUDA probe times out after 180 seconds — incompatible driver/PyTorch builds will show a warning.

### Tesseract not found
- Ensure Tesseract is installed at `C:\Program Files\Tesseract-OCR\tesseract.exe`.
- Missing Tesseract is non-fatal — OCR on figures is skipped with a warning.
