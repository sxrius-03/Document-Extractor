import os
import re
import sys
import logging
from PIL import Image as PILImage

# Initialize logging for the engine utilities
logger = logging.getLogger("document_extractor.engines.utils")

# ──────────────────────────────────────────────
# CONFIGURATION CONSTANTS & THRESHOLDS (D-04, IMG-01)
# ──────────────────────────────────────────────
_MIME_TO_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/tiff": "tif"}
_MIN_PX_SAVE = 80          # Minimum width/height in pixels to save a cropped figure to disk
_MIN_PX_OCR = 8            # Minimum width/height in pixels to attempt OCR
_MIN_OCR_CHARS = 2         # Minimum characters required to accept an OCR result
_OCR_UPSCALE_TARGET = 80   # Upscale small inline images to this width/height before OCR

TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSDATA_PREFIX = os.path.join(os.path.expanduser("~"), ".tessdata")
OCR_BROKEN_THRESH = 0.05   # Broken character ratio threshold to trigger full-page fallback OCR
OCR_LANG = "por"           # Default OCR language for pytesseract

# Configure pytesseract
_pytesseract_ok = False
try:
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    os.environ.setdefault("TESSDATA_PREFIX", TESSDATA_PREFIX)
    _pytesseract_ok = os.path.isfile(TESSERACT_CMD)
except ImportError:
    pass

# ──────────────────────────────────────────────
# UNICODE TRANSLATION MAPS FOR SUB/SUPERSCRIPT
# ──────────────────────────────────────────────
_SUB_SAFE = {
    '0': '₀', '1': '₁', '2': '₂', '3': '₃', '4': '₄',
    '5': '₅', '6': '₆', '7': '₇', '8': '₈', '9': '₉',
    '+': '₊', '-': '₋',
}
_SUP_SAFE = {
    '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴',
    '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹',
    '+': '⁺', '-': '⁻', 'n': 'ⁿ', 'x': 'ˣ', 'a': 'ᵃ',
}


def _apply_sub(text: str) -> str:
    """Map standard characters to Unicode subscript representations."""
    return ''.join(_SUB_SAFE.get(c, c) for c in text)


def _apply_sup(text: str) -> str:
    """Map standard characters to Unicode superscript representations."""
    return ''.join(_SUP_SAFE.get(c, c) for c in text)


# ──────────────────────────────────────────────
# TEXT CLEANING & SANITIZATION UTILITIES
# ──────────────────────────────────────────────
def sanitize_filename(name: str) -> str:
    """Remove special characters and limit filename lengths to 120 characters."""
    name = re.sub(r'\.pdf$', '', name, flags=re.IGNORECASE)
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = re.sub(r'_+', '_', name)
    if len(name) > 120:
        name = name[:120]
    return name.strip('_ ')


def clean_markdown(md_text: str) -> str:
    """Clean markdown post-extraction to remove floating numbers and control characters."""
    md_text = re.sub(r'^\s*\d{1,3}\s*$', '', md_text, flags=re.MULTILINE)
    md_text = re.sub(r'\n{4,}', '\n\n\n', md_text)
    md_text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', md_text)
    return md_text.strip()
