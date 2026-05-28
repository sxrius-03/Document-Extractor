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


# ──────────────────────────────────────────────
# OCR ENGINES & DYNAMIC DEGRADATION (D-02, D-03)
# ──────────────────────────────────────────────
_easyocr_readers = {}


def get_easyocr_reader(use_gpu: bool = True):
    """
    Returns an EasyOCR reader instance.
    Attempts GPU loading first if requested, automatically falling back to CPU upon any failure.
    """
    global _easyocr_readers
    if use_gpu in _easyocr_readers:
        return _easyocr_readers[use_gpu]

    try:
        import easyocr
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            # Attempt to instantiate with requested CUDA/GPU support
            reader = easyocr.Reader(["en"], gpu=use_gpu, verbose=False)
            _easyocr_readers[use_gpu] = reader
            return reader
    except Exception as e:
        logger.warning(f"EasyOCR initialization failed with gpu={use_gpu}: {e}. Retrying fallback to CPU...")
        if use_gpu:
            # Re-attempt creation without GPU
            return get_easyocr_reader(use_gpu=False)
        return None


def _upscale(pil_img, scale: int = 8):
    """Upscale small PIL image for improved OCR detection accuracy."""
    return pil_img.resize((pil_img.width * scale, pil_img.height * scale), PILImage.LANCZOS)


def _ocr_image(pil_img, inline: bool = False, use_gpu: bool = True) -> str:
    """
    Perform OCR on a PIL image.
    inline=True  → EasyOCR (sub/superscript tracking); fallback to Tesseract PSM 7.
    inline=False → Tesseract PSM 6 (block text for large figures).
    """
    if inline:
        return _ocr_inline_easyocr(pil_img, use_gpu=use_gpu) or _ocr_inline_tesseract(pil_img)
    return _ocr_block_tesseract(pil_img)


def _ocr_inline_easyocr(pil_img, use_gpu: bool = True) -> str:
    """
    EasyOCR with vertical position tracking for subscripts and superscripts.
    Categorizes characters based on their y_center relative to the baseline.
    """
    reader = get_easyocr_reader(use_gpu=use_gpu)
    if reader is None:
        return ""
    try:
        import numpy as np
        import warnings

        big = _upscale(pil_img, 8)
        img_h = big.height
        arr = np.array(big)

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            results = reader.readtext(arr, detail=1, paragraph=False)

        if not results:
            return ""

        segments = []
        for bbox, text, conf in results:
            text = text.strip()
            if not text:
                continue
            ys = [p[1] for p in bbox]
            xs = [p[0] for p in bbox]
            y_top = min(ys)
            y_bot = max(ys)
            seg_h = y_bot - y_top
            segments.append({
                "text": text,
                "x": min(xs),
                "y_top": y_top,
                "y_bot": y_bot,
                "y_mid": (y_top + y_bot) / 2,
                "height": seg_h,
            })

        if not segments:
            return ""

        # Classify by absolute position relative to image height:
        #   subscript   → y_top > img_h * 0.45 (starts in lower half)
        #   superscript → y_bot < img_h * 0.55 (ends in upper half)
        #   Requires a small segment (< 55% of total height)
        sub_thresh = img_h * 0.45
        sup_thresh = img_h * 0.55
        small_limit = img_h * 0.55

        # Sort left to right
        segments.sort(key=lambda s: s["x"])

        parts = []
        for seg in segments:
            text = seg["text"]
            is_small = seg["height"] < small_limit

            if is_small and seg["y_top"] > sub_thresh:   # Below baseline -> subscript
                parts.append(_apply_sub(text))
            elif is_small and seg["y_bot"] < sup_thresh:  # Above baseline -> superscript
                parts.append(_apply_sup(text))
            else:                                         # Normal baseline text
                parts.append(text)

        result = "".join(parts)
        return result if len(result) >= _MIN_OCR_CHARS else ""
    except Exception as e:
        logger.warning(f"EasyOCR inline processing failed: {e}")
        return ""


def _ocr_inline_tesseract(pil_img) -> str:
    """Fallback inline Tesseract character parser using PSM 7."""
    if not _pytesseract_ok:
        return ""
    try:
        w, h = pil_img.size
        short = min(w, h)
        scale = max(1, _OCR_UPSCALE_TARGET // short + 1) if short > 0 else 1
        big = pil_img.resize((w * scale, h * scale), PILImage.LANCZOS)
        import pytesseract
        text = pytesseract.image_to_string(big, lang=OCR_LANG, config="--psm 7").strip()
        return text if len(text) >= _MIN_OCR_CHARS else ""
    except Exception as e:
        logger.warning(f"PyTesseract inline processing failed: {e}")
        return ""


def _ocr_block_tesseract(pil_img) -> str:
    """Fallback block Tesseract parser using PSM 6."""
    if not _pytesseract_ok:
        return ""
    try:
        import pytesseract
        text = pytesseract.image_to_string(pil_img, lang=OCR_LANG, config="--psm 6").strip()
        return text if len(text) >= _MIN_OCR_CHARS else ""
    except Exception as e:
        logger.warning(f"PyTesseract block processing failed: {e}")
        return ""

