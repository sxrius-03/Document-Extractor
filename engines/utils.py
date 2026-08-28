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


# Consoante maiuscula sozinha antes de vogal maiuscula acentuada: sobra da
# primeira letra de uma palavra cujo acento o LaTeX desenhou solto. No PDF
# "CALCULO I" o acento vai parar no FIM da linha ("CALCULO I ´"); o Docling o
# reordena pela posicao do glifo e entrega "C ´ ALCULO".
#
# So consoante: "A", "E" e "O" sao palavras em portugues, e juntar produziria
# "AARVORE" a partir de "A ARVORE".
_ORPHAN_CONSONANT = re.compile(
    r"(?<![A-Za-zÀ-ÿ])([BCDFGHJKLMNPQRSTVWXYZ])[ 	]+"
    r"(?=[À-Ý][A-ZÀ-Ý])")


def repair_diacritics(text: str) -> str:
    """Recompoe acento solto + letra numa unica letra acentuada.

    O espaco entre o acento e a letra some (era artefato do glifo), mas o
    espaco ANTES do acento fica: em "A ´ e o dominio" o "´ e" e a palavra
    "e" inteira, e juntar produziria "Ae". A excecao esta em
    `_ORPHAN_CONSONANT`, aplicada depois da composicao.
    """
    def compose(match):
        base = _DOTLESS.get(match.group(2), match.group(2))
        return unicodedata.normalize("NFC", base + _SPACING_ACCENTS[match.group(1)])
    text = _ACCENT_PATTERN.sub(compose, text)
    return _ORPHAN_CONSONANT.sub(lambda m: m.group(1), text)


# O modelo de formula decodifica em modo guloso e as vezes trava em
# repeticao: uma Baskara legitima saiu com 3585 caracteres de barra invertida
# depois do fim da conta. Barra dupla de verdade e quebra de linha e aparece
# aos pares em matriz e sistema, dai o piso alto de 12 repeticoes.
_LATEX_BLOCK = re.compile(r"\$\$(.+?)\$\$", re.S)
_LATEX_RUNAWAY = re.compile(r"(?:\\+[ \t]*){12,}")
_LATEX_TRAILING_JUNK = re.compile(
    r"(?:\s*(?:\\\\|\\quad|\\,|\\;|\\!|\\intertext\s*\{[^}]*\}))+\s*$")
_TRUNCATED_NOTE = "<!-- formula truncada: o modelo entrou em repeticao -->"
_UNREADABLE_NOTE = "<!-- formula ilegivel: o modelo entrou em repeticao -->"


def trim_runaway_latex(md_text: str) -> str:
    """Corta a formula no ponto em que o modelo comecou a se repetir.

    O prefixo costuma ser a conta inteira e correta, entao jogar o bloco fora
    perderia matematica boa. O corte fica anotado: formula que sai pela metade
    sem aviso e pior do que formula ausente.
    """
    def fix(match):
        body = match.group(1)
        hit = _LATEX_RUNAWAY.search(body)
        if hit is None:
            return match.group(0)
        kept = _LATEX_TRAILING_JUNK.sub("", body[:hit.start()]).strip()
        if not kept:
            return _UNREADABLE_NOTE
        return "$$" + kept + "$$\n\n" + _TRUNCATED_NOTE

    return _LATEX_BLOCK.sub(fix, md_text)


def clean_markdown(md_text: str) -> str:
    """Clean markdown post-extraction to remove floating numbers and control characters."""
    md_text = re.sub(r'^\s*\d{1,3}\s*$', '', md_text, flags=re.MULTILINE)
    md_text = re.sub(r'\n{4,}', '\n\n\n', md_text)
    md_text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', md_text)
    md_text = repair_diacritics(md_text)
    md_text = trim_runaway_latex(md_text)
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
