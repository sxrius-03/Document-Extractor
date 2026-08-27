"""Leitor de Samsung Notes (.sdocx / .spd) -> blocos de Markdown.

O container e um ZIP com:

    note.note              metadados
    pageIdInfo.dat         UUIDs das paginas, NA ORDEM do documento
    <uuid>.page            objetos da pagina (texto digitado e tracos)
    media/N@pdf_*.pdf      o PDF de origem, intacto
    media/N@files_*.jpg    imagens inseridas

Dentro de um `.page` cada objeto comeca por um UUID ASCII. Caixa de texto
digitada e UTF-16LE com prefixo int32 de contagem de caracteres; traco de
caneta e geometria binaria e nao e convertido — no lugar dele fica o marcador
`<parte desenhada>`, na posicao em que o objeto aparece.

Nada de OCR em manuscrito: decisao do Eduardo, registrada no spec de
transicao para desktop.
"""

import os
import re
import struct
import zipfile

SAMSUNG_EXTENSIONS = frozenset({".sdocx", ".spd"})
DRAWING_MARKER = "<parte desenhada>"

# Entrada nao confiavel: tetos contra zip bomb, checados antes de ler byte.
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_RATIO = 200

_OBJECT_ID = re.compile(
    rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# Prefiltro barato do prefixo int32 de 4..20000 caracteres (little-endian:
# os dois bytes altos sao zero e o segundo byte no maximo 0x4E). Varrer os
# 5,9 MB de uma pagina real offset a offset custava segundos.
_LENGTH_PREFIX = re.compile(rb"(?=[\x00-\xff][\x00-\x4e]\x00\x00)")
# pageIdInfo.dat lista os UUIDs das paginas em UTF-16LE, na ordem do
# documento — que nao tem relacao com a ordem alfabetica dos .page no ZIP.
_PAGE_ID = re.compile(
    rb"(?:[0-9a-f]\x00){8}(?:\x2d\x00(?:[0-9a-f]\x00){4}){3}"
    rb"\x2d\x00(?:[0-9a-f]\x00){12}")
_WORD = re.compile(r"[A-Za-zÀ-ɏ]{3,}")
_UUID_TEXT = re.compile(r"^[0-9a-fA-F-]{32,40}$")
_DRIVE = re.compile(r"^[A-Za-z]:")


class SamsungNotesError(Exception):
    """Container invalido, ilegivel ou recusado por guarda de seguranca."""


def _check_members(zf):
    """Recusa zip slip e zip bomb antes de descompactar qualquer coisa."""
    total = 0
    compressed = 0
    for info in zf.infolist():
        normalized = info.filename.replace("\\", "/")
        if normalized.startswith("/") or _DRIVE.match(normalized):
            raise SamsungNotesError(
                "Entrada com caminho absoluto no container: %s" % info.filename)
        if ".." in normalized.split("/"):
            raise SamsungNotesError(
                "Entrada com travessia de diretorio no container: %s"
                % info.filename)
        total += info.file_size
        compressed += info.compress_size
    if total > MAX_TOTAL_BYTES:
        raise SamsungNotesError(
            "Container excede o limite de %d bytes descompactados (%d)."
            % (MAX_TOTAL_BYTES, total))
    if compressed > 0 and total / compressed > MAX_RATIO:
        raise SamsungNotesError(
            "Razao de compressao suspeita (%dx); arquivo recusado."
            % (total // max(compressed, 1)))


def _plausible_text(text):
    """Geometria de traco tambem decodifica como UTF-16: filtra o ruido."""
    if not text or _UUID_TEXT.match(text.strip()):
        return False
    if len(_WORD.findall(text)) < 2:
        return False
    good = sum(1 for c in text
               if (c.isascii() and (c.isprintable() or c in "\r\n\t"))
               or " " <= c <= "ɏ")
    return good / len(text) >= 0.95


def find_utf16_strings(data, min_chars=4, max_chars=20000):
    """Strings UTF-16LE com prefixo int32 de contagem de caracteres."""
    found = []
    n = len(data)
    for match in _LENGTH_PREFIX.finditer(data):
        off = match.start()
        (count,) = struct.unpack_from("<I", data, off)
        if not (min_chars <= count <= max_chars):
            continue
        end = off + 4 + count * 2
        if end > n:
            continue
        try:
            text = data[off + 4:end].decode("utf-16le")
        except UnicodeDecodeError:
            continue
        if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
            continue
        if not _plausible_text(text):
            continue
        found.append(text)
    return found


def _object_texts(record):
    """Texto de um objeto, sem repetir o que ja foi capturado.

    Um mesmo trecho decodifica em mais de um offset quando o prefixo cai
    dentro de outra string; manter os dois duplicaria o conteudo no Markdown.
    """
    kept = []
    for text in find_utf16_strings(record):
        stripped = text.strip()
        if not stripped or any(stripped in k for k in kept):
            continue
        kept = [k for k in kept if k not in stripped]
        kept.append(stripped)
    return kept


def _page_blocks(data):
    """Blocos da pagina, na ordem dos objetos.

    ("text", str) para caixa de texto, ("drawing", None) para traco. Tracos
    seguidos viram um marcador so: o leitor precisa saber que havia desenho
    ali, nao quantos tracos o compunham.
    """
    starts = [m.start() for m in _OBJECT_ID.finditer(data)]
    # o cabecalho tambem entra: se houver texto antes do primeiro objeto,
    # descarta-lo perderia conteudo digitado sem ninguem notar
    bounds = [0] + starts + [len(data)]
    blocks = []
    for index in range(len(bounds) - 1):
        record = data[bounds[index]:bounds[index + 1]]
        texts = _object_texts(record)
        if texts:
            blocks.extend(("text", t) for t in texts)
        elif index > 0:  # cabecalho sem texto nao e desenho
            if not blocks or blocks[-1][0] != "drawing":
                blocks.append(("drawing", None))
    return blocks


def _page_order(zf, names):
    """Ordem das paginas vem do pageIdInfo.dat.

    Nome de pagina e UUID: ordem alfabetica do ZIP nao tem relacao com a
    ordem do documento.
    """
    pages = [n for n in names if n.endswith(".page")]
    try:
        index = zf.read("pageIdInfo.dat")
    except KeyError:
        index = b""
    ordered = []
    for match in _PAGE_ID.finditer(index):
        name = match.group().decode("utf-16le") + ".page"
        if name in pages and name not in ordered:
            ordered.append(name)
    # paginas que o indice nao citou continuam saindo, no fim e em ordem
    # estavel: sumir com conteudo em silencio seria pior que ordenar errado
    ordered.extend(sorted(n for n in pages if n not in ordered))
    return ordered


def read_note(file_path):
    """Le o container e devolve `blocks` (na ordem do documento) e `pdfs`."""
    if not zipfile.is_zipfile(file_path):
        raise SamsungNotesError(
            "%s nao e um container Samsung Notes valido (assinatura ZIP "
            "ausente)." % os.path.basename(file_path))
    try:
        with zipfile.ZipFile(file_path) as zf:
            _check_members(zf)
            names = zf.namelist()
            if "note.note" not in names:
                raise SamsungNotesError(
                    "Container sem note.note; nao parece um documento "
                    "Samsung Notes.")
            blocks = []
            for name in _page_order(zf, names):
                blocks.extend(_page_blocks(zf.read(name)))
            pdfs = []
            for name in sorted(n for n in names
                               if n.startswith("media/")
                               and n.lower().endswith(".pdf")):
                blob = zf.read(name)
                if blob[:5] == b"%PDF-":
                    pdfs.append((name, blob))
    except SamsungNotesError:
        raise
    except zipfile.BadZipFile as error:
        raise SamsungNotesError(
            "Container corrompido: %s" % error) from error
    return {"blocks": blocks, "pdfs": pdfs}


def note_to_markdown(note):
    """Blocos viram Markdown; o desenho vira marcador no lugar dele."""
    parts = [text if kind == "text" else DRAWING_MARKER
             for kind, text in note["blocks"]]
    return "\n\n".join(parts)
