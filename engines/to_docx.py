"""Fluxo PDF/imagem -> DOCX: roteador e motor de layout (pdf2docx).

Sem Qt de proposito (mesma regra de config_schema.py e batch.py).

Roteamento por arquivo:
- imagem -> OCR (Docling, entra na Task 3);
- PDF com texto em todas as paginas -> layout (pdf2docx, preserva posicao);
- PDF com qualquer pagina sem texto (escaneado ou hibrido) -> OCR, inteiro.
"""

import os

import pypdfium2 as pdfium

from config_schema import detect_kind

ROUTE_LAYOUT = "layout"
ROUTE_OCR = "ocr"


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


def convert_layout(src, dest, emit):
    """Converte PDF digital em DOCX preservando layout. Levanta em falha."""
    from pdf2docx import Converter

    emit(type="log", level="info", message=f"Layout: {os.path.basename(src)}")
    converter = Converter(src)
    try:
        converter.convert(dest)
    finally:
        converter.close()
    emit(type="log", level="info", message=f"Layout concluido: {os.path.basename(dest)}")
