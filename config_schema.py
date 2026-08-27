"""Schema e resolucao de configuracao.

Sem Qt de proposito: a API de lote (`batch.py`) usa este modulo, e um agente
headless nao pode depender de PyQt6 nem de display.

Nenhum valor de ambiente hardcoded — o caminho do Tesseract vem do config ou
da autodeteccao, nunca de uma constante cravada no codigo.
"""

import json
import os
import shutil

IMAGE_SUBDIR = "imagens"

# Formatos aceitos. Moram aqui, e nao em queue_table.py, porque a API de lote
# precisa deles sem importar Qt.
# .sdocx/.spd sao Samsung Notes: container ZIP com texto digitado, tracos de
# caneta e, quase metade das vezes, o PDF de origem intacto.
SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".pptx", ".sdocx", ".spd"})

# Locais onde o instalador do Tesseract costuma cair no Windows. Isto e uma
# lista de PALPITES para autodeteccao, nao um caminho de configuracao: se
# nenhum existir, o OCR e reportado como indisponivel em vez de assumir um.
_TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.join(os.path.expanduser("~"), "AppData", "Local", "Tesseract-OCR",
                 "tesseract.exe"),
]


def default_threads():
    """Nucleos fisicos, nao logicos.

    Acima disso entra SMT, que em carga de inferencia rende pouco e as vezes
    atrapalha. `os.cpu_count()` conta os logicos, dai a metade.
    """
    logical = os.cpu_count() or 2
    return max(1, logical // 2)


DEFAULT_CONFIG = {
    "device": "auto",
    "md_path": "",
    "num_threads": default_threads(),
    "ocr_enabled": False,
    "tesseract_path": "",
    "ocr_language": "auto",
    # formula vira LaTeX em vez de "<!-- formula-not-decoded -->". Custa o
    # download de um modelo na primeira vez e deixa a conversao mais lenta.
    "formula_enrichment": True,
}

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")


def load_config():
    """Le o config.json e completa com os defaults. Chave fora do schema e
    descartada: o schema e a fonte unica."""
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            stored = json.load(f)
    except (OSError, ValueError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    known = {k: v for k, v in stored.items() if k in DEFAULT_CONFIG}
    return {**DEFAULT_CONFIG, **known}


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        return True
    except OSError:
        return False


def _autodetect_tesseract():
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _TESSERACT_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return None


def resolve_tesseract(cfg):
    """Caminho configurado vence, desde que ainda exista.

    Um caminho salvo que sumiu (Tesseract desinstalado ou movido) cai para a
    autodeteccao em vez de quebrar silenciosamente na hora do OCR.
    """
    configured = (cfg or {}).get("tesseract_path") or ""
    if configured and os.path.isfile(configured):
        return configured
    return _autodetect_tesseract()


def installed_languages():
    """Idiomas disponiveis, lidos dos .traineddata instalados."""
    roots = [os.path.join(os.path.expanduser("~"), ".tessdata")]
    exe = _autodetect_tesseract()
    if exe:
        roots.append(os.path.join(os.path.dirname(exe), "tessdata"))
    if os.environ.get("TESSDATA_PREFIX"):
        roots.append(os.environ["TESSDATA_PREFIX"])

    found = []
    for root in roots:
        try:
            entries = os.listdir(root)
        except OSError:
            continue
        for name in entries:
            if name.endswith(".traineddata"):
                lang = name[: -len(".traineddata")]
                if lang not in found:
                    found.append(lang)
    return found


def resolve_ocr_languages(cfg):
    """Traduz "auto" para uma lista concreta de idiomas.

    O Tesseract nao tem deteccao automatica de idioma. O que existe e passar
    varios idiomas numa passada so ("por+eng") e deixar o motor decidir por
    palavra. Montamos essa lista a partir do que esta instalado, com portugues
    na frente por ser o corpus dominante aqui.
    """
    configured = ((cfg or {}).get("ocr_language") or "").strip() or "auto"
    if configured != "auto":
        return configured
    # osd detecta orientacao e script, nao le texto: passado como idioma de
    # OCR, o Tesseract falha
    langs = [lang for lang in installed_languages() if lang != "osd"]
    if not langs:
        return "por"
    langs.sort(key=lambda lang: (lang != "por", lang != "eng", lang))
    return "+".join(langs)


def image_dir_for(md_dir):
    """As imagens sempre nascem numa subpasta do destino do Markdown.

    Nao ha seletor para isto: decisao do Eduardo.
    """
    return os.path.join(md_dir, IMAGE_SUBDIR)
