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
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"})
SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".pptx", ".sdocx", ".spd"} | IMAGE_EXTENSIONS)

# Extensao -> tipo interno. O tipo e o que o resto do sistema pergunta; a
# extensao e so uma das formas de descobri-lo.
KIND_BY_EXTENSION = {".pdf": "pdf", ".docx": "docx", ".pptx": "pptx",
                     ".sdocx": "samsung", ".spd": "samsung",
                     **{ext: "image" for ext in IMAGE_EXTENSIONS}}

# Fluxos. md: documento -> Markdown. docx: PDF/imagem -> DOCX editavel.
FLOW_MD = "md"
FLOW_DOCX = "docx"
_FLOW_KINDS = {FLOW_MD: frozenset({"pdf", "docx", "pptx", "samsung"}),
               FLOW_DOCX: frozenset({"pdf", "image"})}

# Assinaturas de conteudo. Existem porque nome de arquivo mente: dois PDFs do
# material de Calculo chegaram com o nome cortado em 90 caracteres pela
# ferramenta que os baixou, sem o ".pdf" no fim. Eram PDFs intactos, e o
# conversor os ignorava calado.
_PDF_MAGIC = b"%PDF"
_ZIP_MAGIC = b"PK\x03\x04"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"
_TIFF_MAGICS = (b"II*\x00", b"MM\x00*")
_BMP_MAGIC = b"BM"

# Dentro de um ZIP, o que distingue cada formato. Ordem importa: uma nota do
# Samsung Notes nao tem "word/", e um .docx nao tem "pageIdInfo.dat".
_ZIP_MARKERS = (("samsung", ("pageIdInfo.dat", ".page")),
                ("docx", ("word/",)),
                ("pptx", ("ppt/",)))


def _kind_from_zip(path):
    """Olha as entradas do ZIP para separar docx, pptx e nota do Samsung."""
    import zipfile

    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
    except (OSError, zipfile.BadZipFile):
        return None
    for kind, markers in _ZIP_MARKERS:
        if any(name.startswith(marker) or name.endswith(marker)
               for name in names for marker in markers):
            return kind
    return None


def detect_kind(path):
    """Tipo do documento: "pdf", "docx", "pptx", "samsung" — ou None.

    O CONTEUDO decide. A extensao serve para saber o que procurar primeiro e
    para nao abrir arquivo a toa, mas um ".pdf" que nao comeca com %PDF nao e
    PDF, e um arquivo sem extensao nenhuma pode ser.

    Falha fechada: ilegivel, vazio, pasta ou formato desconhecido devolvem
    None, e quem chamou recusa o arquivo com mensagem.
    """
    try:
        with open(path, "rb") as handle:
            header = handle.read(12)
    except OSError:
        # nao da para inspecionar (nao existe, sem permissao, e uma pasta): o
        # nome e a unica evidencia. Recusar aqui trocaria "arquivo nao
        # encontrado" por "formato nao suportado", que manda procurar o erro
        # no lugar errado.
        if os.path.isdir(path):
            return None
        return KIND_BY_EXTENSION.get(os.path.splitext(path)[1].lower())

    if header.startswith(_PDF_MAGIC):
        return "pdf"
    if header.startswith(_ZIP_MAGIC):
        return _kind_from_zip(path)
    if (header.startswith(_PNG_MAGIC) or header.startswith(_JPEG_MAGIC)
            or header.startswith(_TIFF_MAGICS) or header.startswith(_BMP_MAGIC)
            or (header[:4] == b"RIFF" and header[8:12] == b"WEBP")):
        return "image"
    return None


def flow_accepts(flow, path):
    """Este arquivo entra neste fluxo? Falha fechada: tipo desconhecido ou
    fluxo desconhecido devolvem False."""
    kind = detect_kind(path)
    return kind is not None and kind in _FLOW_KINDS.get(flow, frozenset())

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
    "docx_path": "",
    "num_threads": default_threads(),
    # preset VLM vazio = o device decide (cuda: 2B, cpu: 500M).
    "vlm_model": "",
    # engine VLM: "transformers" roda o modelo no processo; "api" delega
    # ao servidor vLLM local (docker-compose.vllm.yml) via HTTP.
    "vlm_engine": "transformers",
    # 127.0.0.1 explicito: no Docker Desktop/Windows o publish IPv6 de
    # localhost pode travar (medido: ::1 timeout, 127.0.0.1 responde em ms)
    "vlm_api_url": "http://127.0.0.1:8000/v1/chat/completions",
    "vlm_concurrency": 64,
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
