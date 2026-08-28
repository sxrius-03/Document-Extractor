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

# ──────────────────────────────────────────────
# TEXT CLEANING & SANITIZATION UTILITIES
# ──────────────────────────────────────────────
def sanitize_filename(name: str) -> str:
    """Deixa o nome utilizavel no Windows mudando o MINIMO possivel.

    A pasta de imagens leva este nome, e ela precisa casar com o documento:
    colapsar "___" em "_" fazia "Handout___002_C_lculo_I___Fun__es" virar
    "Handout_002_C_lculo_I_Fun_es", que nao e o nome de arquivo nenhum.

    Some so o que o sistema de arquivos recusa: caracteres proibidos, os de
    controle, e ponto ou espaco no fim.
    """
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"[\x00-\x1f]", "", name)
    return name.rstrip(". ")[:120].rstrip(". ")


def clean_markdown(md_text: str) -> str:
    """Limpeza generica + os reparos por classe de defeito.

    Os reparos moram em `engines/markdown_repairs.py`, um por causa: acento de
    LaTeX, entidade HTML, glifo de montagem, repeticao do modelo, palavra
    soletrada, delimitador aberto, marca orfa.
    """
    from engines.markdown_repairs import repair_markdown

    md_text = re.sub(r'^\s*\d{1,3}\s*$', '', md_text, flags=re.MULTILINE)
    md_text = re.sub(r'\n{4,}', '\n\n\n', md_text)
    md_text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', md_text)
    md_text = repair_markdown(md_text)
    return md_text.strip()


# ──────────────────────────────────────────────
# FIGURAS: RECORTE E LINK NO MARKDOWN
# ──────────────────────────────────────────────
def extract_figures(doc, img_subdir: str, safe_name: str, start_index: int = 1,
                    rel_img_dir: str = None) -> tuple:
    """Corta e grava as figuras do documento.

    Devolve `(quantidade, [(caminho_relativo|None, pagina, e_figura), ...])`,
    uma entrada por imagem — inclusive as que nao viram arquivo. A lista e
    consumida em ordem contra os `<!-- image -->` do Markdown, e pular uma
    desalinharia todas as seguintes.

    Sem OCR: o texto lido dos recortes era ruido ("Jy", "fOr TG, 6)") em cima
    de figura tecnica, e formula de verdade agora vem decodificada em LaTeX
    pelo enriquecimento do Docling.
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
            results.append((None, page, False))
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

        results.append((img_rel, page, is_figure))

    return figure_count, results


def inject_figures(md_text: str, figures: list) -> str:
    """Troca cada `<!-- image -->` pelo link da figura correspondente.

    Recorte pequeno demais para virar arquivo simplesmente some: era ali que
    entrava o OCR inline entre crases, hoje ruido puro.

    Placeholder sem entrada na lista fica como esta: um comentario HTML
    sobrando incomoda menos do que consumir a figura errada dali em diante.
    """
    it = iter(figures)

    def _replace(match):
        try:
            img_rel, page, is_figure = next(it)
        except StopIteration:
            return match.group(0)
        return f"![Figura pag.{page}]({img_rel})" if is_figure else ""

    return re.sub(r'<!-- image -->', _replace, md_text)
