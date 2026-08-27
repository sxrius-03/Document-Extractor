import os
import re
import sys
import logging
import unicodedata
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

TESSDATA_PREFIX = os.path.join(os.path.expanduser("~"), ".tessdata")
OCR_BROKEN_THRESH = 0.05   # Broken character ratio threshold to trigger full-page fallback OCR

# ──────────────────────────────────────────────
# OCR: estado vindo da configuracao, nao de constante
# ──────────────────────────────────────────────
# O caminho do Tesseract e o idioma eram literais neste modulo, entao as
# opcoes de OCR do painel eram gravadas no config.json e lidas por ninguem.
# Agora quem manda e configure_ocr(cfg); os palpites de autodeteccao vivem em
# config_schema.
_PYTESSERACT_IMPORTED = False
try:
    import pytesseract
    _PYTESSERACT_IMPORTED = True
except ImportError:
    pass

_OCR_CMD = None
_OCR_LANG = "por"
_OCR_ENABLED = False


def configure_ocr(cfg):
    """Aplica a configuracao de OCR. Devolve se o OCR esta utilizavel.

    Falha fechada: OCR desligado, pytesseract ausente ou Tesseract nao
    encontrado resultam em False, e quem chamou avisa o usuario — silencio
    aqui e o que faz alguem achar que o OCR rodou.
    """
    global _OCR_CMD, _OCR_LANG, _OCR_ENABLED
    import config_schema

    cfg = cfg or {}
    _OCR_LANG = config_schema.resolve_ocr_languages(cfg)
    _OCR_CMD = config_schema.resolve_tesseract(cfg)
    _OCR_ENABLED = (bool(cfg.get("ocr_enabled")) and bool(_OCR_CMD)
                    and _PYTESSERACT_IMPORTED)

    if _PYTESSERACT_IMPORTED and _OCR_CMD:
        pytesseract.pytesseract.tesseract_cmd = _OCR_CMD
        os.environ.setdefault("TESSDATA_PREFIX", TESSDATA_PREFIX)
    return _OCR_ENABLED


def tesseract_cmd():
    return _OCR_CMD


def ocr_language():
    return _OCR_LANG


def ocr_available():
    return _OCR_ENABLED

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


# Acentos que PDFs de LaTeX escrevem como glifo separado, e o combinante
# equivalente. O PDF nao contem a letra composta: recompor aqui e a unica
# chance de "fun¸ c˜ ao" virar "função".
_SPACING_ACCENTS = {
    "´": "́",  # acute
    "ˊ": "́",
    "ˋ": "̀",  # grave
    "˜": "̃",  # tilde
    "¸": "̧",  # cedilla
    "ˆ": "̂",  # circumflex
    "¨": "̈",  # diaeresis
    "ˇ": "̌",  # caron
}

# LaTeX poe o acento sobre o i SEM pingo; U+0131 + combinante nao tem forma
# composta em Unicode, entao a base volta a ser i antes de normalizar.
_DOTLESS = {"ı": "i", "ȷ": "j"}

_ACCENT_PATTERN = re.compile(
    "([" + "".join(_SPACING_ACCENTS) + r"])[ 	]?([A-Za-zıȷ])")


def repair_diacritics(text: str) -> str:
    """Recompoe acento solto + letra numa unica letra acentuada.

    O espaco entre o acento e a letra some (era artefato do glifo), mas o
    espaco ANTES do acento fica: em "A ´ e o dominio" o "´ e" e a palavra
    "e" inteira, e juntar produziria "Ae".
    """
    def compose(match):
        base = _DOTLESS.get(match.group(2), match.group(2))
        return unicodedata.normalize("NFC", base + _SPACING_ACCENTS[match.group(1)])
    return _ACCENT_PATTERN.sub(compose, text)


def clean_markdown(md_text: str) -> str:
    """Clean markdown post-extraction to remove floating numbers and control characters."""
    md_text = re.sub(r'^\s*\d{1,3}\s*$', '', md_text, flags=re.MULTILINE)
    md_text = re.sub(r'\n{4,}', '\n\n\n', md_text)
    md_text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', md_text)
    md_text = repair_diacritics(md_text)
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
    if not ocr_available():
        return ""
    try:
        w, h = pil_img.size
        short = min(w, h)
        scale = max(1, _OCR_UPSCALE_TARGET // short + 1) if short > 0 else 1
        big = pil_img.resize((w * scale, h * scale), PILImage.LANCZOS)
        import pytesseract
        text = pytesseract.image_to_string(big, lang=ocr_language(), config="--psm 7").strip()
        return text if len(text) >= _MIN_OCR_CHARS else ""
    except Exception as e:
        logger.warning(f"PyTesseract inline processing failed: {e}")
        return ""


def _ocr_block_tesseract(pil_img) -> str:
    """Fallback block Tesseract parser using PSM 6."""
    if not ocr_available():
        return ""
    try:
        import pytesseract
        text = pytesseract.image_to_string(pil_img, lang=ocr_language(), config="--psm 6").strip()
        return text if len(text) >= _MIN_OCR_CHARS else ""
    except Exception as e:
        logger.warning(f"PyTesseract block processing failed: {e}")
        return ""


# ──────────────────────────────────────────────
# IMAGES / FIGURES EXTRACTION & INJECTION (IMG-01, IMG-04)
# ──────────────────────────────────────────────
def extract_images_with_ocr(doc, img_subdir: str, safe_name: str, start_index: int = 1, use_gpu: bool = True, rel_img_dir: str = None) -> tuple:
    """
    Process all pictures in the document (including small inline formulas)
    to align with the <!-- image --> placeholders in Docling's markdown output.

    Returns (figure_count, [(img_rel_path|None, page, ocr_text, is_figure), ...]).
    - is_figure=True  → large image, saved to img_subdir and referenced in md.
    - is_figure=False → inline formula/symbol, only OCR text is inserted into md.
    """
    os.makedirs(img_subdir, exist_ok=True)
    figure_count = 0
    results = []

    pictures = getattr(doc, "pictures", [])
    for i, pic in enumerate(pictures):
        img_ref = getattr(pic, "image", None)
        page = pic.prov[0].page_no if (getattr(pic, "prov", None) and pic.prov) else 0

        if not img_ref or not getattr(img_ref, "pil_image", None):
            # Keep placeholder for alignment
            results.append((None, page, "", False))
            continue

        w, h = img_ref.pil_image.size
        mimetype = getattr(img_ref, "mimetype", "image/png")
        ext = _MIME_TO_EXT.get(mimetype, "png")
        is_figure = w >= _MIN_PX_SAVE and h >= _MIN_PX_SAVE

        if is_figure:
            fig_idx = i + start_index
            img_filename = f"p{page}_fig{fig_idx}.{ext}"
            img_ref.pil_image.save(os.path.join(img_subdir, img_filename))
            figure_count += 1
            if rel_img_dir:
                img_rel = f"{rel_img_dir}/{img_filename}"
            else:
                img_rel = f"_imagens/{safe_name}/{img_filename}"
        else:
            img_rel = None

        if w >= _MIN_PX_OCR and h >= _MIN_PX_OCR:
            ocr_text = _ocr_image(img_ref.pil_image, inline=not is_figure, use_gpu=use_gpu)
        else:
            ocr_text = ""

        results.append((img_rel, page, ocr_text, is_figure))

    return figure_count, results


def inject_ocr_into_markdown(md_text: str, ocr_results: list) -> str:
    """
    Substitutes <!-- image --> markers in the output markdown in order of appearance:
    - Large figure: image reference + blockquote with OCR (omitted if OCR text is empty).
    - Inline (formula/ion): inline OCR text inside backticks.
    """
    it = iter(ocr_results)

    def _replace(match):
        try:
            img_rel, page, ocr_text, is_figure = next(it)
        except StopIteration:
            return match.group(0)

        if is_figure:
            img_md = f"![Figura pág.{page}]({img_rel})"
            if ocr_text:
                indented = ocr_text.replace("\n", "\n> ")
                return f"{img_md}\n\n> **Texto na imagem:**\n> {indented}"
            return img_md
        else:
            # Inline formula/symbol: insert OCR text in backticks in-flow
            return f"`{ocr_text}`" if ocr_text else ""

    return re.sub(r'<!-- image -->', _replace, md_text)


def _inject_inline_fitz_ocr(md_text: str, pdf_path: str, use_gpu: bool = True) -> tuple:
    """
    Uses PyMuPDF to extract inline math/chemistry glyphs that Docling missed,
    performs inline OCR, and inserts the result relative to surrounding anchor words.
    """
    if not ocr_available():
        return md_text, 0

    try:
        import fitz
    except ImportError:
        return md_text, 0

    import io

    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return md_text, 0

    injections = []

    for page_num in range(doc.page_count):
        page = doc[page_num]
        try:
            img_infos = page.get_image_info(xrefs=True)
        except Exception:
            continue
        if not img_infos:
            continue

        try:
            xref_to_smask = {img[0]: img[1] for img in page.get_images(full=True)}
        except Exception:
            xref_to_smask = {}

        words = page.get_text("words")

        page_items = []
        ocr_cache = {}

        for info in img_infos:
            xref = info["xref"]
            w_px = info["width"]
            h_px = info["height"]
            bbox = info["bbox"]

            # Only small inline images
            if h_px > 60 or w_px < 5:
                continue

            smask = xref_to_smask.get(xref, 0)
            if smask <= 0:
                continue

            if xref not in ocr_cache:
                try:
                    mask_data = doc.extract_image(smask)
                    pil_mask = PILImage.open(io.BytesIO(mask_data["image"]))
                    ocr_cache[xref] = _ocr_image(pil_mask, inline=True, use_gpu=use_gpu)
                except Exception:
                    ocr_cache[xref] = ""

            ocr_text = ocr_cache[xref]
            if not ocr_text:
                continue

            x0, y0, x1, y1 = bbox
            y_mid = (y0 + y1) / 2
            tol = (y1 - y0) * 0.8
            line_words = sorted(
                [w for w in words if abs((w[1] + w[3]) / 2 - y_mid) < tol],
                key=lambda w: w[0]
            )
            before = [w[4] for w in line_words if w[2] <= x0 + 2]
            if not before:
                continue

            anchor = " ".join(before[-2:])
            page_items.append((y_mid, x0, anchor, ocr_text))

        page_items.sort(key=lambda t: (t[0], t[1]))
        injections.extend((a, o) for _, _, a, o in page_items)

    doc.close()

    count = 0
    search_start = 0

    for anchor, ocr_text in injections:
        idx = md_text.find(anchor, search_start)
        if idx == -1:
            idx = md_text.find(anchor, 0)
        if idx == -1:
            continue

        insert_at = idx + len(anchor)
        snippet = f"`{ocr_text}`"
        md_text = md_text[:insert_at] + snippet + md_text[insert_at:]
        search_start = insert_at + len(snippet)
        count += 1

    return md_text, count


