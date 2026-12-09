"""Fluxo PDF/imagem -> DOCX: roteador e motor de layout (pdf2docx).

Sem Qt de proposito (mesma regra de config_schema.py e batch.py).

Roteamento por arquivo:
- imagem -> OCR (Docling, entra na Task 3);
- PDF com texto em todas as paginas -> layout (pdf2docx, preserva posicao);
- PDF com qualquer pagina sem texto (escaneado ou hibrido) -> OCR, inteiro.
"""

import gc
import io
import os
import tempfile

import docx
import pypdfium2 as pdfium

from config_schema import detect_kind

ROUTE_LAYOUT = "layout"
ROUTE_OCR = "ocr"

# ponytail: 144 px/pol = escala 2.0 do Docling sobre PDF de 72 pt; figura
# pode sair grande ou pequena demais se o DPI real da fonte fugir disso.
PX_PER_INCH = 144
# ponytail: blocos fixos de 20 paginas como no parser.py; sem ajuste por memoria.
MAX_PAGES_WHOLE = 20
# Limite de caminho do Windows sem o prefixo longo (260), com folga.
MAX_PATH = 240


def _page_has_text(page):
    textpage = page.get_textpage()
    try:
        return any(not ch.isspace() for ch in textpage.get_text_range())
    finally:
        textpage.close()


def route_for(path):
    """"layout" ou "ocr". Erro ao abrir o PDF propaga: quem chama trata."""
    if detect_kind(path) == "image":
        return ROUTE_OCR
    # ponytail: pagina em branco legitima manda o arquivo para OCR; refinar
    # contando objetos de imagem se isso acontecer.
    pdf = pdfium.PdfDocument(path)
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                if not _page_has_text(page):
                    return ROUTE_OCR
            finally:
                page.close()
    finally:
        pdf.close()
    return ROUTE_LAYOUT


def convert_layout(src, dest, emit, label=None):
    """Converte PDF digital em DOCX preservando layout. Levanta em falha.

    `label` e o nome final do arquivo para o log: `dest` pode ser o temporario.
    """
    from pdf2docx import Converter

    emit(type="log", level="info", message=f"Layout: {os.path.basename(src)}")
    converter = Converter(src)
    try:
        converter.convert(dest)
    finally:
        converter.close()
    emit(type="log", level="info", message=f"Layout concluido: {os.path.basename(label or dest)}")


def _append_table(word, item, emit):
    grid = item.data.grid
    if not grid:
        # tabela sem grade (ex.: sem celulas estruturadas): texto vira paragrafos
        for cell in item.data.table_cells:
            if cell.text:
                word.add_paragraph(cell.text)
        return
    table = word.add_table(rows=len(grid), cols=len(grid[0]))
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            table.cell(r, c).text = cell.text


def _append_picture(word, item, doc, emit):
    from docx.shared import Inches

    image = item.get_image(doc)
    if image is None:
        emit(type="log", level="warn", message="Figura sem imagem, ignorada.")
        return
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    section = word.sections[-1]
    usable = section.page_width - section.left_margin - section.right_margin
    natural = Inches(image.width / PX_PER_INCH)
    word.add_paragraph().add_run().add_picture(buffer, width=min(usable, natural))


def append_docling(word, doc, emit, last_page=None):
    """Escreve um DoclingDocument em `word` (docx.Document) na ordem de leitura.

    Titulos, listas, tabelas e figuras viram estilos/objetos Word de verdade;
    o resto vira paragrafo. Quebra de pagina quando a pagina do item muda.
    `last_page` carrega a pagina anterior entre blocos (chunks); devolve a
    ultima pagina vista para o proximo bloco.
    """
    from docling_core.types.doc import (
        ListItem, PictureItem, SectionHeaderItem, TableItem, TitleItem,
    )

    for item, _level in doc.iterate_items():
        prov = getattr(item, "prov", None)
        page = prov[0].page_no if prov else None
        if page is not None:
            if last_page is not None and page != last_page:
                word.add_page_break()
            last_page = page

        if isinstance(item, TitleItem):
            word.add_paragraph(item.text, style="Title")
        elif isinstance(item, SectionHeaderItem):
            level = item.level
            if not isinstance(level, int) or level < 1:
                emit(type="log", level="warn",
                     message=f"Nivel de titulo desconhecido, usando 2: {item.text[:60]}")
                level = 2
            word.add_heading(item.text, min(level, 9))
        elif isinstance(item, ListItem):
            word.add_paragraph(item.text, style="List Number" if item.enumerated else "List Bullet")
        elif isinstance(item, TableItem):
            _append_table(word, item, emit)
        elif isinstance(item, PictureItem):
            _append_picture(word, item, doc, emit)
        elif getattr(item, "text", ""):
            word.add_paragraph(item.text)
    return last_page


def _page_count(path):
    pdf = pdfium.PdfDocument(path)
    try:
        return len(pdf)
    finally:
        pdf.close()


def _ensure_sane_dpi(src):
    """Copia temporaria de imagem com dpi (200, 200) quando o dpi da origem
    esta ausente ou abaixo de 72; origem sa ou falha de PIL devolvem `src`.

    ponytail: assume 200 dpi quando a metadata falta ou e absurda; caminho
    de upgrade e uma tabela de padroes por scanner se saida em escala errada
    aparecer.
    """
    tmp = None
    try:
        from PIL import Image

        def _sane(dpi):
            try:
                return len(dpi) == 2 and all(float(axis) >= 72 for axis in dpi)
            except (TypeError, ValueError):
                return False

        with Image.open(src) as im:
            if _sane(im.info.get("dpi")):
                return src
            frames = []
            for index in range(getattr(im, "n_frames", 1)):
                im.seek(index)
                frames.append(im.copy())

        suffix = os.path.splitext(src)[1].lower()
        # WebP nao grava dpi pelo PIL (verificado): normaliza como PNG.
        if suffix not in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"):
            suffix = ".png"
        handle, tmp = tempfile.mkstemp(prefix="de-dpi-", suffix=suffix)
        os.close(handle)
        if len(frames) > 1:
            frames[0].save(tmp, save_all=True, append_images=frames[1:],
                           dpi=(200, 200))
        else:
            frames[0].save(tmp, dpi=(200, 200))
        with Image.open(tmp) as check:
            if (not _sane(check.info.get("dpi"))
                    or getattr(check, "n_frames", 1) != len(frames)):
                os.remove(tmp)
                return src
        return tmp
    except Exception:
        if tmp is not None:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return src


def convert_with_docling(src, cfg, emit, converter=None):
    """OCR/layout Docling de PDF ou imagem -> docx.Document. Levanta em falha.

    PDF com mais de 20 paginas e convertido em blocos (page_range) e cada bloco
    e escrito antes do proximo, com gc entre eles (mesmo motivo do parser:
    std::bad_alloc em documento grande).
    """
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import (
        DocumentConverter, ImageFormatOption, PdfFormatOption,
    )
    from docling.pipeline.vlm_pipeline import VlmPipeline

    from config_schema import detect_kind
    from engines.parser import (
        _warn_if_partial, build_vlm_options, get_hardware_status,
        vlm_model_label,
    )

    cuda = get_hardware_status(use_cache=True)["cuda_available"]
    device = "cuda" if cuda and cfg.get("device", "auto") != "cpu" else "cpu"
    if converter is None:
        opts = build_vlm_options(cfg, device)
        emit(type="log", level="info",
             message=f"Modelo VLM: {vlm_model_label(opts)}")
        converter = DocumentConverter(format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline, pipeline_options=opts),
            InputFormat.IMAGE: ImageFormatOption(
                pipeline_cls=VlmPipeline, pipeline_options=opts),
        })

    eff_src = src
    if detect_kind(src) == "image":
        eff_src = _ensure_sane_dpi(src)
        if eff_src != src:
            emit(type="log", level="info",
                 message="dpi ausente ou absurdo: normalizado para 200.")

    total = _page_count(src) if detect_kind(src) == "pdf" else 1
    if total > MAX_PAGES_WHOLE:
        chunk = int(cfg.get("chunk_size", MAX_PAGES_WHOLE))
        blocks = [(s, min(s + chunk - 1, total)) for s in range(1, total + 1, chunk)]
    else:
        blocks = [(1, total)]

    word = docx.Document()
    last_page = None
    try:
        for start, end in blocks:
            kwargs = {} if len(blocks) == 1 else {"page_range": (start, end)}
            result = converter.convert(eff_src, **kwargs)
            _warn_if_partial(result, emit, [])
            last_page = append_docling(word, result.document, emit, last_page=last_page)
            emit(type="progress", current=end, total=total)
            del result
            gc.collect()
    finally:
        if eff_src != src:
            try:
                os.remove(eff_src)
            except OSError:
                pass
    return word


def unique_docx_path(dest_dir, src, claimed):
    """`<stem>.docx` em `dest_dir`, sem colidir com outra origem da mesma
    execucao. `claimed` mapeia alvo -> origem e e reaproveitado pela chamada.

    ponytail: so enxerga colisao da mesma execucao; um DOCX de execucao
    anterior com outra origem e sobrescrito, como o .md hoje.
    """
    stem = os.path.splitext(os.path.basename(src))[0]
    room_dir = len(os.path.join(dest_dir, ""))
    number = 1
    while True:
        suffix = "" if number == 1 else f"-{number}"
        room = MAX_PATH - room_dir - len(".docx") - len(suffix)
        candidate = os.path.join(dest_dir, stem[:max(room, 1)] + suffix + ".docx")
        if claimed.get(candidate, src) == src:
            claimed[candidate] = src
            return candidate
        number += 1


def _error_message(error, target):
    if isinstance(error, PermissionError):
        # os.replace(tmp, alvo): filename e o temporario, filename2 e o alvo
        locked = getattr(error, "filename2", None) or getattr(error, "filename", None) or target
        return (f"Sem permissao para gravar {locked}: feche o arquivo "
                f"se ele estiver aberto no Word.")
    return f"Falha na conversao: {str(error) or type(error).__name__}"


def convert_to_docx(src, target, cfg, emit, converter=None):
    """PDF/imagem -> DOCX em `target`. Nunca levanta: falha vira
    `success False` com mensagem. Grava num temporario vizinho e so troca
    para `target` quando o arquivo ficou completo (nunca DOCX pela metade).
    """
    warnings = []

    def tracked(**event):
        if event.get("type") == "log" and event.get("level") == "warn":
            warnings.append(event.get("message"))
        emit(**event)

    engine = None
    tmp = None
    try:
        if detect_kind(src) not in ("pdf", "image"):
            raise ValueError("Formato nao suportado neste fluxo")
        route = route_for(src)
        engine = "layout" if route == ROUTE_LAYOUT else "ocr"
        emit(type="engine", engine=engine)
        handle, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(target)),
                                       prefix=".docx-", suffix=".tmp")
        os.close(handle)
        if route == ROUTE_LAYOUT:
            convert_layout(src, tmp, tracked, label=target)
        else:
            convert_with_docling(src, cfg, tracked, converter=converter).save(tmp)
        os.replace(tmp, target)
        tmp = None
        return {"success": True, "output": target, "error": None,
                "engine": engine, "warnings": warnings}
    except Exception as error:
        return {"success": False, "output": None,
                "error": _error_message(error, target),
                "engine": engine, "warnings": warnings}
    finally:
        if tmp is not None:
            try:
                os.remove(tmp)
            except OSError:
                # temporario ja sumiu ou esta preso: nao muda o resultado
                # da conversao, que ja foi reportado acima
                pass
