"""Formula que nao renderiza vira imagem recortada do PDF.

Os reparos de `markdown_repairs.py` consertam o que da para consertar. Sobra
um resto que nao tem conserto honesto: LaTeX que o modelo devolveu corrompido
de tal jeito que nenhum fechamento inventado o torna correto. Emitir esse
LaTeX cru entrega ao leitor um erro de KaTeX; apagar a formula esconde que
havia uma.

A saida e recortar a regiao da formula da pagina do PDF e mostrar a equacao
como ela foi impressa. Perde-se busca e copia — por isso so acontece quando o
LaTeX REPROVA na validacao, nunca por precaucao.

O validador e o `latex2mathml`, que ja vem instalado com o Docling: converter
para MathML exercita a gramatica de verdade, em vez de contar chaves com
expressao regular (foi contando chaves que \\rightarrow virou \\right).
"""

import logging
import os
import re

logger = logging.getLogger("document_extractor.engines.formula_fallback")

FALLBACK_NOTE = ("<!-- formula como imagem: o LaTeX extraido nao e valido e "
                 "nao renderizaria -->")

_LATEX_BLOCK = re.compile(r"\$\$(.+?)\$\$", re.S)
# Prefixo usado para casar o bloco do Markdown com o item do documento: os
# reparos mexem no FIM (truncam, fecham delimitador), nunca no comeco.
_MATCH_PREFIX = 24
# abaixo disto o prefixo casaria qualquer coisa: "\frac{" tem 6 e aparece em
# metade das formulas do corpus
_MIN_PREFIX = 8


def _convert(latex):
    """Isolado para o teste conseguir simular o validador explodindo."""
    import latex2mathml.converter

    return latex2mathml.converter.convert(latex)


def is_renderable(latex):
    """Diz se o LaTeX chega a virar MathML — ou seja, se tem chance de render.

    Falha fechada: qualquer excecao conta como nao renderizavel. Um validador
    que estoura e um bloco que nao se pode garantir, e garantir errado aqui
    devolve o erro de KaTeX ao leitor.
    """
    if not (latex or "").strip():
        return False
    try:
        _convert(latex)
        return True
    except Exception:
        return False


def crop_formula(pdf_path, page_no, bbox, target_path, scale=3.0):
    """Recorta a regiao da formula da pagina e grava PNG. Devolve se deu certo.

    `bbox` vem em pontos do PDF, origem no canto superior esquerdo, na ordem
    (esquerda, topo, direita, base). A margem existe porque o retangulo do
    layout encosta nos simbolos e um corte rente come acento e expoente.
    """
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(pdf_path)
        try:
            if not 1 <= page_no <= len(document):
                return False
            page = document[page_no - 1]
            width, height = page.get_size()

            padding = 4.0
            left = max(0.0, bbox[0] - padding)
            top = max(0.0, bbox[1] - padding)
            right = min(width, bbox[2] + padding)
            bottom = min(height, bbox[3] + padding)
            if right <= left or bottom <= top:
                return False

            image = page.render(scale=scale).to_pil()
            box = (int(left * scale), int(top * scale),
                   int(right * scale), int(bottom * scale))
            os.makedirs(os.path.dirname(target_path) or ".", exist_ok=True)
            image.crop(box).save(target_path)
            return True
        finally:
            document.close()
    except Exception as error:
        logger.warning("recorte da formula falhou (%s p.%s): %s",
                       os.path.basename(pdf_path), page_no, error)
        return False


def _condense(text):
    return re.sub(r"\s+", "", text or "")


def _common_prefix(first, second):
    """Quantos caracteres iniciais as duas cadeias compartilham."""
    size = 0
    for left, right in zip(first, second):
        if left != right:
            break
        size += 1
    return size


def _match_formula(body, formulas, used):
    """Acha o item do documento que originou este bloco.

    Casa pelo MAIOR prefixo em comum, e nao por igualdade de prefixo: os
    reparos podem cortar dentro da janela de comparacao. Foi o que aconteceu
    com "\\begin{array} { c c c ... }", truncado no meio da especificacao de
    colunas — sobraram 14 caracteres iguais e nenhuma das duas cadeias era
    prefixo da outra.

    Um item so serve a um bloco: formula repetida no documento (comum em
    lista de exercicios) senao apontaria varias vezes para o mesmo recorte.
    """
    prefix = _condense(body)[:_MATCH_PREFIX]
    if len(prefix) < _MIN_PREFIX:
        return None

    best_index, best_score = None, 0
    for index, formula in enumerate(formulas):
        if index in used:
            continue
        candidate = _condense(formula.get("text"))[:_MATCH_PREFIX]
        score = _common_prefix(prefix, candidate)
        if score > best_score:
            best_index, best_score = index, score

    if best_index is None or best_score < _MIN_PREFIX:
        return None
    used.add(best_index)
    return formulas[best_index]


def replace_unrenderable_formulas(md_text, formulas, pdf_path, img_subdir,
                                  rel_img_dir, crop=crop_formula, emit=None):
    """Troca por imagem os blocos `$$` que nao passam na validacao.

    Bloco valido nao e tocado: texto continua sendo pesquisavel e copiavel, e
    e o formato que o leitor quer quando esta correto.

    Sem item correspondente no documento (logo, sem bbox) ou com recorte que
    falhou, o bloco fica como esta: LaTeX quebrado incomoda menos do que link
    para uma imagem que nao existe.
    """
    used = set()
    counter = [0]

    def fix(match):
        body = match.group(1)
        if is_renderable(body):
            return match.group(0)

        formula = _match_formula(body, formulas, used)
        if formula is None:
            return match.group(0)

        counter[0] += 1
        page = formula.get("page") or 0
        filename = f"p{page}_formula{counter[0]}.png"
        target = os.path.join(img_subdir, filename)
        if not crop(pdf_path, page, formula.get("bbox"), target):
            counter[0] -= 1
            return match.group(0)

        if emit is not None:
            emit(type="log", level="warn",
                 message=f"Formula da pagina {page} nao e LaTeX valido; "
                         f"entrou como imagem ({filename}).")
        link = f"![Fórmula pag.{page}]({rel_img_dir}/{filename})"
        return link + "\n\n" + FALLBACK_NOTE

    return _LATEX_BLOCK.sub(fix, md_text)


_FORMULA_SYMBOLS = "=∫√Σ∑±×÷≤≥≈∞∂∆αβγθλμπσΩ"
# ponytail: heuristica por simbolo no texto embutido, nao visual. Teto: PDF
# escaneado sem camada de texto sempre da False (mas OCR ja fica desligado
# nesses mesmos casos, entao formula nao faria diferenca de qualquer jeito).
# Falso positivo (planilha cheia de "=") custa so o load do modelo 1x por
# worker, nao por pagina — barato de sobra.
_MIN_SAMPLE_CHARS = 200
_MIN_SYMBOL_HITS = 3


def likely_has_formulas(pdf_path, sample_pages=15):
    """Estimativa barata (sem GPU) de se o PDF tem formula matematica.

    Decide se vale a pena pagar o carregamento do modelo de formula: ele
    custa VRAM e uma passada autoregressiva por elemento, mesmo em documento
    sem formula nenhuma, se `do_formula_enrichment` estiver ligado sem
    condicao. Amostra as primeiras paginas em vez do documento inteiro —
    suficiente pra decidir, e nao acrescenta o custo de abrir tudo.
    """
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(pdf_path)
        try:
            total_chars = 0
            hits = 0
            for index in range(min(len(document), sample_pages)):
                text = document[index].get_textpage().get_text_range()
                total_chars += len(text)
                hits += sum(text.count(symbol) for symbol in _FORMULA_SYMBOLS)
        finally:
            document.close()
    except Exception:
        return False

    if total_chars < _MIN_SAMPLE_CHARS:
        # sem camada de texto (scan) ou paginas praticamente vazias: nao da
        # pra saber, e o do_ocr=False do corpus ja mata o formula de qualquer
        # jeito nesse caso
        return False
    return hits >= _MIN_SYMBOL_HITS


def likely_is_scanned(pdf_path, sample_pages=15):
    """True se o PDF nao tem camada de texto (imagem pura, precisa de OCR
    pra sair com algum texto). Mesma amostragem de `likely_has_formulas`,
    limiar bem menor: aqui so importa "tem texto nenhum" ou nao."""
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(pdf_path)
        try:
            total_chars = 0
            for index in range(min(len(document), sample_pages)):
                total_chars += len(document[index].get_textpage().get_text_range())
        finally:
            document.close()
    except Exception:
        return False
    return total_chars < _MIN_SAMPLE_CHARS


def collect_formulas(doc):
    """Extrai (latex, pagina, bbox) de cada formula do documento Docling.

    O bbox sai em origem no topo, que e o sistema do recorte. Item sem
    posicao e ignorado: sem bbox nao ha o que recortar.
    """
    found = []
    for item in getattr(doc, "texts", []):
        label = getattr(item, "label", None)
        if str(getattr(label, "value", label)).lower() != "formula":
            continue
        provenance = getattr(item, "prov", None)
        if not provenance:
            continue
        prov = provenance[0]
        bbox = getattr(prov, "bbox", None)
        page_no = getattr(prov, "page_no", None)
        if bbox is None or page_no is None:
            continue
        try:
            page = doc.pages[page_no]
            top_left = bbox.to_top_left_origin(page.size.height)
            box = (top_left.l, top_left.t, top_left.r, top_left.b)
        except Exception:
            box = (bbox.l, bbox.t, bbox.r, bbox.b)
        found.append({"text": getattr(item, "text", ""), "page": page_no,
                      "bbox": box})
    return found
