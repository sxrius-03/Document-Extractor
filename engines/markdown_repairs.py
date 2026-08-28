"""Reparos do Markdown extraido, um por classe de defeito.

Cada defeito aqui foi encontrado em documento real (o corpus de Calculo I da
UFMT, PDFs gerados por LaTeX) e tem causa propria. Por isso sao funcoes
separadas, e nao um "limpa tudo": a causa dita a correcao, e uma funcao unica
esconderia qual regra disparou.

`repair_markdown()` encadeia as que dependem so do texto. O reparo de negacao
mora em `restore_negations()`, chamado a parte porque precisa do PDF de origem.
"""

import re
import unicodedata

# ──────────────────────────────────────────────
# 1. Acentos que o LaTeX escreve como glifo solto
# ──────────────────────────────────────────────
# O PDF nao contem a letra composta: "funcao" chega como
# "fun" + U+00B8 + "c" + U+02DC + "ao". Recompor aqui e a unica chance.
_SPACING_ACCENTS = {
    "\u00b4": "\u0301",  # agudo
    "\u02ca": "\u0301",
    "\u02cb": "\u0300",  # grave
    "\u02dc": "\u0303",  # til
    "\u00b8": "\u0327",  # cedilha
    "\u02c6": "\u0302",  # circunflexo
    "\u00a8": "\u0308",  # trema
    "\u02c7": "\u030c",  # caron
}

# O LaTeX poe o acento sobre o i SEM pingo; U+0131 + combinante nao tem forma
# composta em Unicode, entao a base volta a ser i antes de normalizar.
_DOTLESS = {"\u0131": "i", "\u0237": "j"}

_ACCENT_PATTERN = re.compile(
    "([" + "".join(_SPACING_ACCENTS) + r"])[ \t]?([A-Za-z\u0131\u0237])")

# Consoante maiuscula sozinha antes de vogal maiuscula acentuada: sobra da
# primeira letra de uma palavra cujo acento o LaTeX desenhou solto. No PDF
# "CALCULO I" o acento vai para o FIM da linha; o Docling o reordena pela
# posicao do glifo e entrega "C ' ALCULO".
#
# So consoante: "A", "E" e "O" sao palavras, e juntar produziria "AARVORE".
_ORPHAN_CONSONANT = re.compile(
    r"(?<![A-Za-z\u00c0-\u00ff])([BCDFGHJKLMNPQRSTVWXYZ])[ \t]+"
    r"(?=[\u00c0-\u00dd][A-Z\u00c0-\u00dd])")


def repair_diacritics(text):
    """Recompoe acento solto + letra numa unica letra acentuada.

    O espaco entre o acento e a letra some (era artefato do glifo), mas o
    espaco ANTES do acento fica: em "A ' e o dominio" o acento inicia a palavra
    "e", e juntar para tras produziria "Ae".
    """
    def compose(match):
        base = _DOTLESS.get(match.group(2), match.group(2))
        return unicodedata.normalize(
            "NFC", base + _SPACING_ACCENTS[match.group(1)])

    text = _ACCENT_PATTERN.sub(compose, text)
    return _ORPHAN_CONSONANT.sub(lambda m: m.group(1), text)


# ──────────────────────────────────────────────
# 2. Entidades HTML no meio da prosa
# ──────────────────────────────────────────────
# O Docling escapa "<" e ">" ao montar o Markdown, e "a &gt; 0" aparece assim
# no texto lido. Sao 106 ocorrencias num semestre de material.
_ENTITIES = {"&gt;": ">", "&lt;": "<", "&amp;": "&", "&quot;": '"',
             "&apos;": "'", "&#39;": "'", "&nbsp;": " "}
_ENTITY_PATTERN = re.compile("|".join(re.escape(e) for e in _ENTITIES))
_FENCE = re.compile(r"```.*?```", re.S)

# Referencia numerica tambem e escape do Docling. A excecao e a barra
# vertical: dentro de tabela ela PRECISA continuar escapada, senao parte a
# celula — "&#124; x - b &#124;" e o modulo, nao duas colunas novas.
_PIPE_ENTITY = "&#124;"
_NUMERIC_ENTITY = re.compile(r"&#(\d{1,5});")


def unescape_html_entities(text):
    """Devolve "&gt;" ao ">" que era, sem estragar Markdown.

    Tres ressalvas: dentro de bloco de codigo o texto e literal e nao se
    mexe; ">" no inicio da linha vira citacao em Markdown, entao ali a
    entidade fica; e a barra vertical continua escapada por causa das tabelas.
    """
    def unescape_chunk(chunk):
        def replace(match):
            line_start = chunk.rfind("\n", 0, match.start()) + 1
            if (match.group(0) == "&gt;"
                    and not chunk[line_start:match.start()].strip()):
                return match.group(0)
            return _ENTITIES[match.group(0)]

        def decode_numeric(match):
            if match.group(0) == _PIPE_ENTITY:
                return match.group(0)
            code = int(match.group(1))
            return chr(code) if 32 <= code < 0x110000 else match.group(0)

        return _NUMERIC_ENTITY.sub(decode_numeric,
                                   _ENTITY_PATTERN.sub(replace, chunk))

    out, last = [], 0
    for fence in _FENCE.finditer(text):
        out.append(unescape_chunk(text[last:fence.start()]))
        out.append(fence.group(0))
        last = fence.end()
    out.append(unescape_chunk(text[last:]))
    return "".join(out)


# ──────────────────────────────────────────────
# 3. Glifos de montagem das fontes do LaTeX
# ──────────────────────────────────────────────
# Delimitador grande no LaTeX e desenhado em PEDACOS, cada um com seu glifo:
# a chave de uma funcao por partes vem como tres caracteres da area de uso
# privado (U+F8F1..U+F8F3), e a chave horizontal do \underbrace vem como
# U+FE37/U+FE38 repetidos. Sozinhos nao significam nada para quem le.
_PIECEWISE_BRACE = re.compile(r"[\uf8f0-\uf8f4](?:\s*[\uf8f0-\uf8f4])*")
_HORIZONTAL_BRACE = re.compile(r"[\ufe37\ufe38](?:\s*[\ufe37\ufe38])*")
_LEFTOVER_PUA = re.compile(r"[\ue000-\uf8ff]")
_GLYPH_PAIRS = {"\u21a6\u2192": "\u21a6"}   # \mapsto sai como barra + seta


def normalize_math_glyphs(text):
    """Traduz os pedacos de glifo para o simbolo unico equivalente.

    A chave por partes vira "{"; a chave horizontal do \\underbrace vira
    U+23DF, que e um caractere so e mantem o rotulo embaixo legivel; o resto
    da area de uso privado sai, porque so a fonte original sabia desenhar.
    """
    for pair, single in _GLYPH_PAIRS.items():
        text = text.replace(pair, single)
    text = _PIECEWISE_BRACE.sub("{", text)
    text = _HORIZONTAL_BRACE.sub("\u23df", text)
    return _LEFTOVER_PUA.sub("", text)


# ──────────────────────────────────────────────
# 4. Repeticao do modelo de formula
# ──────────────────────────────────────────────
# O CodeFormula decodifica em modo guloso e as vezes trava repetindo o mesmo
# token ate estourar o limite: uma Baskara correta terminou com 3585
# caracteres de barra invertida, e um \begin{array} saiu com 60 colunas "c".
# Barra dupla de verdade e quebra de linha e aparece aos pares em matriz, dai
# o piso alto.
_LATEX_BLOCK = re.compile(r"\$\$(.+?)\$\$", re.S)
_RUNAWAY_PATTERNS = [
    re.compile(r"(?:\\+[ \t]*){12,}"),                    # \ \ \ \ ...
    re.compile(r"(?:(\S{1,3})[ \t]+)(?:\1[ \t]+){19,}"),  # c c c c ...
]
_TRAILING_JUNK = re.compile(
    r"(?:\s*(?:\\\\|\\quad|\\,|\\;|\\!|\\intertext\s*\{[^}]*\}))+\s*$")
TRUNCATED_NOTE = "<!-- formula truncada: o modelo entrou em repeticao -->"
UNREADABLE_NOTE = "<!-- formula ilegivel: o modelo entrou em repeticao -->"


def trim_runaway_latex(text):
    """Corta a formula onde a repeticao comeca, preservando o prefixo.

    O prefixo costuma ser a conta inteira e correta, entao descartar o bloco
    perderia matematica boa. O corte fica anotado: formula que termina no meio
    sem aviso e pior do que formula ausente.
    """
    def fix(match):
        body = match.group(1)
        starts = [m.start() for m in
                  (p.search(body) for p in _RUNAWAY_PATTERNS) if m]
        if not starts:
            return match.group(0)
        kept = _TRAILING_JUNK.sub("", body[:min(starts)]).strip()
        if not kept:
            return UNREADABLE_NOTE
        return "$$" + kept + "$$\n\n" + TRUNCATED_NOTE

    return _LATEX_BLOCK.sub(fix, text)


# ──────────────────────────────────────────────
# 5. Palavra soletrada dentro da formula
# ──────────────────────────────────────────────
# O modelo as vezes devolve o texto de um \text{} letra por letra:
# "\text { a n e l }" em vez de "\text {anel}".
_SPELLED_OUT = re.compile(r"(\\(?:text|mathrm|textit|textbf|intertext)\s*\{)"
                          r"\s*((?:[A-Za-z\u00c0-\u00ff] ){3,}[A-Za-z\u00c0-\u00ff]?)\s*\}")


def join_spelled_out_words(text):
    """Junta as letras soltas de um \\text{} de volta em palavra."""
    def fix(match):
        return match.group(1) + match.group(2).replace(" ", "") + "}"
    return _SPELLED_OUT.sub(fix, text)


# ──────────────────────────────────────────────
# 6. Delimitador de formula que nao fecha
# ──────────────────────────────────────────────
# Formula com chave, \left ou \begin sem par nao renderiza: o KaTeX aborta o
# bloco inteiro e o leitor ve o codigo cru. Quase sempre falta o fechamento
# final, que o modelo cortou.
_ESCAPED_BRACE = re.compile(r"\\[{}]")
# A fronteira `(?![a-zA-Z])` nao e detalhe: sem ela `\rightarrow` conta como
# `\right`, e todo bloco com uma seta parece desbalanceado. Foram 13 falsos
# positivos no corpus antes disso.
_LEFT = re.compile(r"\\left(?![a-zA-Z])")
_RIGHT = re.compile(r"\\right(?![a-zA-Z])")
_BEGIN = re.compile(r"\\begin\s*\{(\w+\*?)\}")
_END = re.compile(r"\\end\s*\{(\w+\*?)\}")
UNBALANCED_NOTE = "<!-- formula possivelmente incompleta: delimitador sem par -->"
_MAX_AUTO_CLOSE = 3


def _missing_environments(body):
    """Ambientes abertos e nunca fechados, do mais interno para o mais externo.

    Conta POR NOME e por profundidade: dois `\\begin{cases}` com um `\\end{cases}`
    so ainda deixam um aberto, e olhar apenas se o nome aparece em algum lugar
    nao percebe isso.
    """
    stack = []
    for match in re.finditer(r"\\(begin|end)\s*\{(\w+\*?)\}", body):
        if match.group(1) == "begin":
            stack.append(match.group(2))
        elif stack and stack[-1] == match.group(2):
            stack.pop()
        elif match.group(2) in stack:          # fechou um de fora antes da hora
            stack.remove(match.group(2))
    return list(reversed(stack))


def _drop_stray_closing_braces(body):
    """Remove "}" que fecha o que nunca foi aberto.

    Chave sobrando encerra a formula cedo e o KaTeX aborta o bloco. Qual e a
    intrusa nao e chute: varrendo da esquerda para a direita, e a que aparece
    com profundidade zero.
    """
    depth, out, removed = 0, [], 0
    index = 0
    while index < len(body):
        pair = body[index:index + 2]
        if pair in ("\\{", "\\}"):             # chave escapada e conteudo
            out.append(pair)
            index += 2
            continue
        char = body[index]
        if char == "{":
            depth += 1
        elif char == "}":
            if depth == 0:
                removed += 1
                index += 1
                continue
            depth -= 1
        out.append(char)
        index += 1
    return "".join(out), removed, depth


def close_latex_delimiters(text):
    """Fecha o que ficou aberto e remove o que fecha demais.

    Tres desequilibrios, tres tratamentos: ambiente sem `\\end` ganha o seu;
    `\\left` sem par ganha `\\right.`; chave sobrando e removida, chave
    faltando e acrescentada — esta ultima ate `_MAX_AUTO_CLOSE`, porque acima
    disso o bloco esta corrompido de verdade e inventar fechamento produziria
    uma formula errada com cara de certa. O que sobrar assim e anotado.
    """
    def fix(match):
        body = match.group(1)

        body, removed, missing_brace = _drop_stray_closing_braces(body)

        suffix = "".join(r" \end{" + name + "}"
                         for name in _missing_environments(body))
        suffix += r" \right." * max(
            0, len(_LEFT.findall(body)) - len(_RIGHT.findall(body)))

        if missing_brace > _MAX_AUTO_CLOSE:
            return match.group(0) + "\n\n" + UNBALANCED_NOTE
        suffix += "}" * missing_brace

        if not suffix and not removed:
            return match.group(0)
        return "$$" + body.rstrip() + suffix + "$$"

    return _LATEX_BLOCK.sub(fix, text)


# ──────────────────────────────────────────────
# 7. Marca combinante orfa
# ──────────────────────────────────────────────
# Sobra de simbolo composto cuja base o extrator perdeu ou reordenou. Sozinha
# numa linha nao diz nada; o caso do "diferente" (U+0338) e tratado antes, com
# o PDF na mao, em restore_negations().
# `\s` aqui comeria a propria quebra de linha e colaria paragrafos: a classe
# so pode conter espaco HORIZONTAL.
_ORPHAN_LINE = re.compile(r"^[^\S\n]*[\u0300-\u036f][\u0300-\u036f\s]{0,2}$", re.M)
_ORPHAN_MARK = re.compile(r"(?<=\s)[\u0300-\u036f]+")


def drop_orphan_marks(text):
    """Remove marca combinante que ficou sem letra de base."""
    text = _ORPHAN_LINE.sub("", text)
    return _ORPHAN_MARK.sub("", text)


# ──────────────────────────────────────────────
# Encadeamento dos reparos que dependem so do texto
# ──────────────────────────────────────────────
TEXT_REPAIRS = (
    repair_diacritics,
    unescape_html_entities,
    normalize_math_glyphs,
    join_spelled_out_words,
    trim_runaway_latex,
    close_latex_delimiters,
    drop_orphan_marks,
)


def repair_markdown(text):
    """Aplica os reparos de texto, na ordem em que um habilita o outro.

    Acentos primeiro (o resto ja ve palavra formada); repeticao antes do
    fechamento de delimitador, senao o fechador tentaria salvar um bloco que
    vai ser cortado de qualquer jeito; marcas orfas por ultimo, quando ja se
    sabe o que sobrou.
    """
    for repair in TEXT_REPAIRS:
        text = repair(text)
    return text


# ──────────────────────────────────────────────
# 8. Negacao perdida (precisa do PDF)
# ──────────────────────────────────────────────
# "a ≠ 1" e desenhado pelo LaTeX como "=" com uma barra por cima (U+0338). O
# Docling separa os dois e joga a barra sozinha em outro paragrafo, e o texto
# passa a AFIRMAR o contrario: "a = 1", "g(x) = 0". E corrupcao de sentido,
# nao sujeira visual.
#
# O PDF ainda sabe onde a barra estava ("a ̸= 1", coladas), entao a posicao se
# recupera de la em vez de ser adivinhada.
NEGATION_LOST_NOTE = "<!-- atencao: um simbolo de diferente (≠) desta secao nao pôde ser reposicionado -->"
_CONTEXT_CHARS = 24


def _condense(text):
    """Texto sem espaco, com o mapa de volta para as posicoes originais."""
    kept, index = [], []
    for position, char in enumerate(text):
        if not char.isspace():
            kept.append(char)
            index.append(position)
    return "".join(kept), index


def restore_negations(md_text, pdf_text):
    """Devolve o "≠" a igualdade certa, usando o PDF como fonte da posicao.

    Para cada "̸=" do PDF, pega o contexto seguinte, procura o mesmo contexto
    no Markdown ignorando espacos e troca ali o "=" por "≠". O que nao casar
    vira aviso: negacao perdida em silencio inverte o sentido da frase.
    """
    marks = [m.start() for m in re.finditer("\u0338=", pdf_text)]
    if not marks:
        return md_text

    def negations_present(text):
        """Quantos "diferente" o Markdown ja tem, escritos de qualquer forma.

        Dentro de `$$` o modelo de formula costuma acertar e escrever `\\neq`;
        so a prosa e que perde a barra. Sem contar as duas formas, um
        documento correto levaria aviso de perda.
        """
        return (text.count("\u2260") + len(re.findall(r"\\neq\b", text))
                + len(re.findall(r"\\ne\b", text)))

    already = negations_present(md_text)

    for mark in marks:
        before = _condense(pdf_text[:mark].replace("\u0338", ""))[0]
        flat_md, positions = _condense(md_text)

        # ancora no que vem ANTES do sinal: o Markdown reescreve o que vem
        # depois (quebra de linha, item de lista), mas a frase que antecede
        # sobrevive. Encurta ate achar uma ocorrencia unica.
        found = -1
        for size in (_CONTEXT_CHARS, 16, 10):
            needle = before[-size:]
            if len(needle) < size:
                continue
            if flat_md.count(needle) == 1:
                found = flat_md.find(needle) + len(needle)
                break
        if found < 0:
            if NEGATION_LOST_NOTE not in md_text:
                md_text += "\n\n" + NEGATION_LOST_NOTE
            continue

        # o "=" e o proximo caractere util; a folga cobre pontuacao que o
        # Markdown tenha acrescentado no meio
        equals = next((positions[i] for i in range(found, min(found + 3, len(positions)))
                       if md_text[positions[i]] == "="), None)
        if equals is None:
            if NEGATION_LOST_NOTE not in md_text:
                md_text += "\n\n" + NEGATION_LOST_NOTE
            continue
        md_text = md_text[:equals] + "\u2260" + md_text[equals + 1:]
    return md_text
