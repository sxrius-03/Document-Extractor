"""Auditoria dos Markdown convertidos: procura o que os reparos nao pegaram.

Os reparos de `engines/markdown_repairs.py` rodam na conversao. Este script e o
outro lado: varre uma pasta ja convertida e diz o que ficou. Serve para provar
que uma correcao funcionou no corpus inteiro, nao so no arquivo em que foi
testada, e para descobrir a proxima classe de defeito.

    python audit_markdown.py "C:/saida/Calculo I"

Sai com 1 se achou alguma coisa, para poder entrar em script.
"""

import argparse
import glob
import os
import re
import sys
from collections import defaultdict

from engines.formula_fallback import is_renderable

# Cada entrada e uma CLASSE de defeito, com a causa no nome. Regex None quer
# dizer que a checagem e estrutural e mora em `_structural_findings`.
CHECKS = [
    ("acento-solto", re.compile(r"[\u00b4\u02dc\u00b8\u02c6\u00a8\u02c7]"),
     "acento que o LaTeX desenhou separado e nao foi recomposto"),
    ("i-sem-pingo", re.compile(r"[\u0131\u0237]"),
     "i/j sem pingo sobrando de um acento desfeito"),
    ("marca-combinante-orfa", re.compile(r"(?<![\w\)\]\}])[\u0300-\u036f]"),
     "marca combinante sem letra de base (inclui o tracinho do simbolo diferente)"),
    # &#124; fica de fora: a barra vertical PRECISA seguir escapada dentro de
    # tabela, senao "&#124; x - b &#124;" (modulo) parte a celula em duas.
    ("entidade-html", re.compile(r"&(?:gt|lt|amp|quot|apos|#(?!124;)\d+);"),
     "escape do Docling que sobrou na prosa"),
    ("glifo-de-montagem", re.compile(r"[\ue000-\uf8ff\ufe37\ufe38]"),
     "pedaco de delimitador grande das fontes do LaTeX"),
    ("latex-repetido", None,
     "modelo de formula travado repetindo o mesmo token"),
    ("latex-nao-decodificada", re.compile(r"formula-not-decoded"),
     "formula que o Docling nao decodificou (enriquecimento desligado?)"),
    ("palavra-soletrada", re.compile(r"\\(?:text|mathrm)\s*\{\s*(?:[A-Za-z] ){3,}"),
     "texto devolvido letra por letra dentro da formula"),
    ("delimitador-sem-par", None,
     "chave, \\left ou \\begin sem fechamento: o KaTeX aborta o bloco"),
    ("latex-nao-renderiza", None,
     "bloco que nao vira MathML: deveria ter virado imagem no lugar"),
    ("imagem-inexistente", None,
     "link apontando para figura que nao esta em disco"),
]

_LATEX_BLOCK = re.compile(r"\$\$(.+?)\$\$", re.S)
_ESCAPED_BRACE = re.compile(r"\\[{}]")
# `(?![a-zA-Z])` senao \rightarrow conta como \right e a formula correta e
# acusada de desbalanceada.
_LEFT = re.compile(r"\\left(?![a-zA-Z])")
_RIGHT = re.compile(r"\\right(?![a-zA-Z])")
_REPETITION = [re.compile(r"(?:\\+[ \t]*){12,}"),
               re.compile(r"(?:(\S{1,3})[ \t]+)(?:\1[ \t]+){19,}")]
_BEGIN_ANY = re.compile(r"\\begin\s*\{")
_END_ANY = re.compile(r"\\end\s*\{")


def _structural_findings(path, text):
    """As checagens que precisam de contexto, nao de um padrao no texto solto."""
    if text.count("$$") % 2:
        yield "delimitador-sem-par", f"numero impar de $$ ({text.count('$$')})"

    for match in _LATEX_BLOCK.finditer(text):
        body = _ESCAPED_BRACE.sub("", match.group(1))

        # repeticao SO dentro da formula: na prosa, "Nome: . . . . . ." e a
        # linha pontilhada de uma prova, conteudo legitimo do documento
        for pattern in _REPETITION:
            if pattern.search(body):
                yield "latex-repetido", body[:70]
                break

        # a checagem final: quem manda no que renderiza e a gramatica, nao a
        # contagem de chaves. O que reprova aqui era para ter virado imagem.
        if not is_renderable(match.group(1)):
            yield "latex-nao-renderiza", match.group(1)[:70]

        pairs = [("chaves", body.count("{"), body.count("}")),
                 ("left/right", len(_LEFT.findall(body)),
                  len(_RIGHT.findall(body))),
                 ("begin/end", len(_BEGIN_ANY.findall(body)),
                  len(_END_ANY.findall(body)))]
        for name, opened, closed in pairs:
            if opened != closed:
                yield ("delimitador-sem-par",
                       f"{name} {opened}/{closed}: {body[:70]}")

    for match in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", text):
        target = os.path.join(os.path.dirname(path),
                              match.group(1).replace("/", os.sep))
        if not os.path.exists(target):
            yield "imagem-inexistente", match.group(1)


def audit(root):
    """Devolve (contagens, exemplos, arquivos analisados)."""
    counts = defaultdict(int)
    examples = defaultdict(list)
    files = sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True))

    for path in files:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        name = os.path.basename(path)

        for label, pattern, _why in CHECKS:
            if pattern is None:
                continue
            for match in pattern.finditer(text):
                counts[label] += 1
                if len(examples[label]) < 3:
                    excerpt = text[max(0, match.start() - 30):match.start() + 40]
                    examples[label].append((name, excerpt.replace("\n", " ")))

        for label, excerpt in _structural_findings(path, text):
            counts[label] += 1
            if len(examples[label]) < 3:
                examples[label].append((name, excerpt))

    return counts, examples, files


def main(argv=None, stdout=None):
    stdout = stdout or sys.stdout
    parser = argparse.ArgumentParser(
        prog="audit_markdown",
        description="Procura defeitos residuais nos Markdown convertidos.")
    parser.add_argument("root", help="pasta com os .md (varre subpastas)")
    args = parser.parse_args(argv)

    counts, examples, files = audit(args.root)
    print(f"{len(files)} arquivo(s) em {args.root}\n", file=stdout)

    for label, _pattern, why in CHECKS:
        if not counts[label]:
            continue
        print(f"{label}  ({counts[label]}) - {why}", file=stdout)
        for name, excerpt in examples[label]:
            print(f"    {name[:40]:42} {excerpt[:90]}", file=stdout)
        print(file=stdout)

    total = sum(counts.values())
    print("nada encontrado" if not total else f"total: {total}", file=stdout)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
