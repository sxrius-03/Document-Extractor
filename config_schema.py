"""Schema e resolucao de configuracao.

Sem Qt de proposito: a API de lote (`batch.py`) usa este modulo, e um agente
headless nao pode depender de PyQt6 nem de display.

Nenhum valor de ambiente hardcoded — o caminho do Tesseract vem do config ou
da autodeteccao, nunca de uma constante cravada no codigo.
"""

import json
import os

IMAGE_SUBDIR = "imagens"

# Formatos aceitos. Moram aqui, e nao em queue_table.py, porque a API de lote
# precisa deles sem importar Qt.
# .sdocx/.spd sao Samsung Notes: container ZIP com texto digitado, tracos de
# caneta e, quase metade das vezes, o PDF de origem intacto.
SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".pptx", ".sdocx", ".spd"})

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


def image_dir_for(md_dir):
    """As imagens sempre nascem numa subpasta do destino do Markdown.

    Nao ha seletor para isto: decisao do Eduardo.
    """
    return os.path.join(md_dir, IMAGE_SUBDIR)
