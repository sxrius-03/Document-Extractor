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
# abaixo disto o prefixo casa qualquer coisa ("x=", "a+")
_MIN_PREFIX = 6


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


def _match_formula(body, formulas, used):
    """Acha o item do documento que originou este bloco.

    Casa pelo inicio do LaTeX, ignorando espaco. Um item so serve a um bloco:
    formulas repetidas no documento (frequente em lista de exercicios) senao
    apontariam todas para o mesmo recorte.
    """
    prefix = _condense(body)[:_MATCH_PREFIX]
    if len(prefix) < _MIN_PREFIX:
        return None
    for index, formula in enumerate(formulas):
        if index in used:
            continue
        candidate = _condense(formula.get("text"))[:_MATCH_PREFIX]
        # comparar por prefixo, e nao por fatia de tamanho fixo: um bloco
        # truncado pelos reparos e MENOR que o item original, e a fatia de 24
        # caracteres nunca seria igual
        if len(candidate) >= _MIN_PREFIX and (candidate.startswith(prefix)
                                              or prefix.startswith(candidate)):
            used.add(index)
            return formula
    return None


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
