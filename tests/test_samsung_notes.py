"""Samsung Notes (.sdocx / .spd) -> Markdown.

Contrato do spec 2026-08-27-desktop-transition-design.md:
  1. PDF embutido e o caminho principal (vai para o pipeline Docling).
  2. Caixas de texto digitadas sao mantidas.
  3. Traco de caneta nao e convertido, mas deixa `<parte desenhada>` NA
     POSICAO onde aparece.
  4. Nota inteiramente manuscrita e sucesso, nao erro.
"""

import os
import struct
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import config_schema
from engines import samsung_notes as sn


# ── fixtures sinteticas ──────────────────────────────────────────────
# Montadas a partir da estrutura observada em notas reais: cada objeto de
# pagina comeca por um UUID ASCII; texto digitado e UTF-16LE com prefixo
# int32 de contagem de caracteres.

def u16(text):
    return struct.pack("<I", len(text)) + text.encode("utf-16le")


def uuid_at(n):
    return ("%08x-aaaa-11f0-bbbb-cccccccccccc" % n).encode("ascii")


def stroke_blob(n=200):
    # bytes de controle: nunca decodificam como texto plausivel
    return bytes((i % 7) + 1 for i in range(n))


def page(*kinds):
    """kinds: strings viram caixa de texto; None vira objeto de traco."""
    out = b"\x00" * 64  # cabecalho
    for i, kind in enumerate(kinds):
        out += uuid_at(i + 1)
        out += u16(kind) if isinstance(kind, str) else stroke_blob()
    return out


def make_note(path, pages, pdf_bytes=None):
    """pages: lista de listas de kinds, na ordem desejada."""
    # de proposito em ordem lexical DECRESCENTE: se o leitor ordenar pelo
    # nome do arquivo em vez de pelo pageIdInfo.dat, o documento sai trocado
    ids = ["%08x-dddd-11f0-eeee-ffffffffffff" % (len(pages) - i)
           for i in range(len(pages))]
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("note.note", b"\x00" * 32)
        zf.writestr("pageIdInfo.dat", b"".join(u16(i) for i in ids))
        for page_id, kinds in zip(ids, pages):
            zf.writestr(page_id + ".page", page(*kinds))
        if pdf_bytes is not None:
            zf.writestr("media/0@pdf_1.pdf", pdf_bytes)
    return path


class SamsungFixtureMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def note(self, name, pages, pdf_bytes=None):
        return make_note(os.path.join(self.tmp.name, name), pages, pdf_bytes)


class TestSupportedExtensions(unittest.TestCase):
    def test_sdocx_and_spd_are_accepted_formats(self):
        # sem isto o lote recusa o arquivo antes de chegar ao motor
        self.assertIn(".sdocx", config_schema.SUPPORTED_EXTENSIONS)
        self.assertIn(".spd", config_schema.SUPPORTED_EXTENSIONS)


class TestReadNote(SamsungFixtureMixin, unittest.TestCase):
    def test_typed_text_is_preserved(self):
        path = self.note("a.sdocx", [["Gene segmento do DNA"]])
        md = sn.note_to_markdown(sn.read_note(path))
        self.assertIn("Gene segmento do DNA", md)

    def test_handwriting_only_note_is_not_an_error(self):
        path = self.note("h.sdocx", [[None, None]])
        md = sn.note_to_markdown(sn.read_note(path))
        self.assertIn(sn.DRAWING_MARKER, md)

    def test_marker_sits_where_the_drawing_is(self):
        path = self.note("m.sdocx", [["Antes disso aqui", None,
                                      "Depois disso aqui"]])
        md = sn.note_to_markdown(sn.read_note(path))
        self.assertLess(md.index("Antes disso"), md.index(sn.DRAWING_MARKER))
        self.assertLess(md.index(sn.DRAWING_MARKER), md.index("Depois disso"))

    def test_consecutive_strokes_collapse_into_one_marker(self):
        path = self.note("c.sdocx", [[None, None, None, "Texto final aqui"]])
        md = sn.note_to_markdown(sn.read_note(path))
        self.assertEqual(md.count(sn.DRAWING_MARKER), 1)

    def test_pages_follow_pageidinfo_order_not_zip_order(self):
        # nomes de pagina sao UUID: ordem alfabetica nao e ordem do documento
        path = self.note("o.sdocx", [["Primeira pagina disso"],
                                     ["Segunda pagina disso"]])
        note = sn.read_note(path)
        md = sn.note_to_markdown(note)
        self.assertLess(md.index("Primeira pagina"), md.index("Segunda pagina"))

    def test_page_missing_from_the_index_still_converts(self):
        # pagina que o pageIdInfo.dat nao cita nao pode sumir em silencio
        path = os.path.join(self.tmp.name, "i.sdocx")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("note.note", b"x" * 32)
            zf.writestr("pageIdInfo.dat", b"")
            zf.writestr("00000001-dddd-11f0-eeee-ffffffffffff.page",
                        page("Pagina fora do indice"))
        md = sn.note_to_markdown(sn.read_note(path))
        self.assertIn("Pagina fora do indice", md)

    def test_embedded_pdf_is_returned_for_the_docling_pipeline(self):
        path = self.note("p.sdocx", [[None]], pdf_bytes=b"%PDF-1.4\n%%EOF\n")
        note = sn.read_note(path)
        self.assertEqual(len(note["pdfs"]), 1)


class TestFailsClosed(SamsungFixtureMixin, unittest.TestCase):
    def test_non_zip_is_refused(self):
        path = os.path.join(self.tmp.name, "x.sdocx")
        with open(path, "wb") as f:
            f.write(b"nao sou um zip")
        with self.assertRaises(sn.SamsungNotesError):
            sn.read_note(path)

    def test_container_without_note_note_is_refused(self):
        path = os.path.join(self.tmp.name, "n.sdocx")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("qualquer.txt", b"x")
        with self.assertRaises(sn.SamsungNotesError):
            sn.read_note(path)

    def test_zip_slip_entry_is_refused(self):
        path = os.path.join(self.tmp.name, "s.sdocx")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("note.note", b"\x00")
            zf.writestr("../fora.txt", b"x")
        with self.assertRaises(sn.SamsungNotesError):
            sn.read_note(path)

    def test_zip_bomb_ratio_is_refused(self):
        path = os.path.join(self.tmp.name, "b.sdocx")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("note.note", b"\x00")
            zf.writestr("bomba.bin", b"\x00" * (40 * 1024 * 1024))
        with self.assertRaises(sn.SamsungNotesError):
            sn.read_note(path)



class TestParserDispatch(SamsungFixtureMixin, unittest.TestCase):
    """A nota tem de atravessar o mesmo `parse_document` que os outros
    formatos — e o texto digitado nao pode depender do Docling estar
    instalado."""

    def setUp(self):
        super().setUp()
        from engines import parser
        self.parser = parser

    def test_typed_note_converts_without_docling(self):
        path = self.note("t.sdocx", [["Registro de cultivar disso"]])
        with patch.object(self.parser, "check_docling", return_value=False):
            res = self.parser.parse_document(path)
        self.assertTrue(res["success"])
        self.assertIn("Registro de cultivar disso", res["text"])

    def test_handwritten_note_succeeds_with_the_marker(self):
        path = self.note("w.sdocx", [[None, None]])
        with patch.object(self.parser, "check_docling", return_value=False):
            res = self.parser.parse_document(path)
        self.assertTrue(res["success"])
        self.assertIn(sn.DRAWING_MARKER, res["text"])

    def test_a_note_with_only_strokes_warns_that_nothing_was_converted(self):
        """So marcador nao e conteudo. Num lote grande, o .md de 17 bytes
        precisa se distinguir de uma conversao que deu certo — e a doc ja
        promete o aviso."""
        path = self.note("so_traco.sdocx", [[None, None]])
        eventos = []
        with patch.object(self.parser, "check_docling", return_value=False):
            res = self.parser.parse_document(
                path, on_event=eventos.append)
        self.assertTrue(res["success"])
        self.assertIn(sn.DRAWING_MARKER, res["text"])
        self.assertTrue(any("caneta" in w.lower() for w in res["warnings"]),
                        res["warnings"])
        self.assertTrue(any(e.get("level") == "warn" for e in eventos), eventos)

    def test_broken_container_fails_with_the_real_message(self):
        path = os.path.join(self.tmp.name, "x.spd")
        with open(path, "wb") as f:
            f.write(b"nem zip nem nada")
        res = self.parser.parse_document(path)
        self.assertFalse(res["success"])
        self.assertIn("ZIP", res["error"])

    def test_embedded_pdf_images_land_on_the_real_destination(self):
        # o PDF sai para um arquivo temporario; sem output_base as figuras
        # recortadas iriam para o temp e os links relativos quebrariam
        path = self.note("e.sdocx", [[None]], pdf_bytes=b"%PDF-1.4\n%%EOF\n")
        destino = os.path.join(self.tmp.name, "saida")
        seen = {}

        def fake(inner_path, on_event=None, config_override=None,
                 output_base=None):
            seen["path"] = inner_path
            seen["output_base"] = output_base
            return {"success": True, "text": "PDF CONVERTIDO",
                    "device_used": "cpu", "warnings": []}

        with patch.object(self.parser, "parse_document", side_effect=fake):
            res = self.parser._parse_samsung_note(
                path, {"md_path": destino}, lambda **e: None, None)
        self.assertEqual(seen["output_base"], os.path.abspath(destino))
        self.assertTrue(seen["path"].lower().endswith(".pdf"))
        self.assertIn("PDF CONVERTIDO", res["text"])

    def test_the_embedded_pdf_reports_its_own_progress_and_logs(self):
        """Sem repassar on_event, toda a etapa Docling da nota roda muda: nem
        "OCR ativo", nem progresso por bloco, nem o aviso de GPU. Numa nota de
        100 paginas a janela ficaria parada em 0% sem uma linha de log."""
        path = self.note("p.sdocx", [[None]],
                         pdf_bytes=b"%PDF-1.4\n%%EOF\n")

        def fake(inner_path, on_event=None, config_override=None,
                 output_base=None):
            if on_event is not None:
                on_event({"type": "log", "level": "info",
                          "message": "OCR ativo (idioma: por+eng)"})
                on_event({"type": "progress", "current": 7, "total": 9})
            return {"success": True, "text": "TEXTO", "device_used": "cpu",
                    "warnings": []}

        eventos = []
        with patch.object(self.parser, "parse_document", side_effect=fake):
            self.parser._parse_samsung_note(
                path, {"md_path": self.tmp.name},
                lambda **e: eventos.append(e), None)
        self.assertTrue(any("OCR ativo" in (e.get("message") or "")
                            for e in eventos), eventos)
        self.assertTrue(any(e["type"] == "progress" and e.get("current") == 7
                            for e in eventos), eventos)

    def test_an_embedded_pdf_that_yields_nothing_is_not_silent(self):
        """Nota cujo conteudo todo e um PDF escaneado: o Docling devolve
        sucesso com texto vazio, e a nota saia com 17 bytes, "Done" na fila e
        nenhum aviso. Texto vazio nao conta como conteudo."""
        path = self.note("vazio.sdocx", [[None]],
                         pdf_bytes=b"%PDF-1.4\n%%EOF\n")

        def fake(inner_path, on_event=None, config_override=None,
                 output_base=None):
            return {"success": True, "text": "", "device_used": "cpu",
                    "warnings": []}

        eventos = []
        with patch.object(self.parser, "parse_document", side_effect=fake):
            res = self.parser._parse_samsung_note(
                path, {"md_path": self.tmp.name},
                lambda **e: eventos.append(e), None)
        self.assertTrue(any("nao produziu texto" in w.lower()
                            for w in res["warnings"]), res["warnings"])
        # o marcador continua saindo: o aviso acrescenta, nao substitui
        self.assertIn(sn.DRAWING_MARKER, res["text"])
        self.assertTrue(any(e.get("level") == "warn" for e in eventos), eventos)

    def test_output_base_only_applies_when_config_has_no_md_path(self):
        # config explicito continua vencendo: output_base e fallback, nao
        # sobrescrita
        self.assertEqual(
            self.parser._resolve_md_dir({"md_path": "C:/config"},
                                        "C:/docs/a.pdf", "C:/base"),
            os.path.abspath("C:/config"))
        self.assertEqual(
            self.parser._resolve_md_dir({}, "C:/docs/a.pdf", "C:/base"),
            os.path.abspath("C:/base"))
        # sem os dois, continua sendo a pasta do proprio arquivo — o
        # comportamento que os chamadores de hoje ja dependem
        self.assertEqual(
            self.parser._resolve_md_dir({}, "C:/docs/a.pdf", None),
            "C:/docs")


class TestBatchEndToEnd(SamsungFixtureMixin, unittest.TestCase):
    def test_note_converts_through_the_headless_batch_api(self):
        # sem mock: processo isolado de verdade, como um agente chamaria
        import batch
        path = self.note("lote.sdocx", [["Nota de teste do lote", None]])
        destino = os.path.join(self.tmp.name, "out")
        results = batch.convert_batch([path], md_dir=destino, timeout=120)
        self.assertTrue(results[0]["success"], results[0]["error"])
        with open(results[0]["output"], encoding="utf-8") as handle:
            md = handle.read()
        self.assertIn("Nota de teste do lote", md)
        self.assertIn(sn.DRAWING_MARKER, md)


if __name__ == "__main__":
    unittest.main()
