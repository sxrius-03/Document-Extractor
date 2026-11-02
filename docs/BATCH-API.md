# Batch API — Document Extractor

Conversão de documentos em Markdown ou DOCX **sem GUI**, para ser acionada por
script ou por um agente. Nada aqui importa PyQt6: roda sem display, sem Qt instalado
e sem interação humana.

A GUI (`python main.py`) e esta API compartilham o mesmo motor — mesma extração
em processo isolado, mesma configuração, mesmos eventos.

---

## Uso rápido

```bash
python -m batch "C:/docs/*.pdf" --out C:/saida --json
python -m batch "C:/materiais/Calculo I" --out "C:/saida/Calculo I"   # pasta inteira
python -m batch "C:/materiais/aula.pdf" --to docx --out "C:/saida-docx"  # PDF -> DOCX
```

```python
from batch import convert_batch

resultados = convert_batch(["a.pdf", "b.docx"], md_dir="C:/saida")
```

## Dois fluxos

`--to md` (padrão; `flow="md"` na API) converte documento em Markdown.
`--to docx` (`flow="docx"`) converte PDF ou imagem em DOCX editável.

| Fluxo | Entradas aceitas | Saída | Pasta de saída |
| --- | --- | --- | --- |
| `md` | `.pdf`, `.docx`, `.pptx`, `.sdocx`, `.spd` | `<nome>.md` | `md_path` |
| `docx` | PDF; `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.webp` | `<nome>.docx` | `docx_path` |

O tipo vem do **conteúdo** do arquivo, não da extensão. Arquivo que o fluxo não
aceita (um `.docx` no fluxo `docx`, por exemplo) falha com
`Formato nao suportado neste fluxo: .docx` e não derruba o lote.

`--out` (ou `md_dir`) vale para a pasta do fluxo ativo: é `md_path` no fluxo
`md` e `docx_path` no fluxo `docx`.

### Fluxo DOCX: motor por arquivo

O motor é escolhido sozinho, arquivo a arquivo:

- **Layout** (`pdf2docx`): PDF com texto em todas as páginas. Preserva fonte,
  tamanho e posição. O arquivo converte numa chamada só: o progresso é por
  arquivo, não por página.
- **OCR** (Docling): imagem, ou PDF com qualquer página sem texto (escaneado ou
  híbrido). O arquivo inteiro vai para o Docling. Títulos viram estilos
  `Heading 1` a `Heading 9`; listas e tabelas viram estilos e tabelas do Word;
  figuras ficam embutidas no `.docx`. Título com nível incerto vira
  `Heading 2` e um aviso (`warn`) no log.

Não há pasta `imagens/` nesse fluxo: as figuras ficam dentro do `.docx`.

O arquivo é gravado num temporário vizinho e só recebe o nome final quando
fica completo, então um `.docx` nunca fica pela metade.

**Colisão de nome.** Dois arquivos da mesma execução com o mesmo nome-base
(`a.pdf` e `a.png`) não se sobrescrevem: o segundo vira `a-2.docx`. Reprocessar
o mesmo arquivo sobrescreve o próprio DOCX. Um DOCX de execução anterior, com
outra origem, é sobrescrito.

**Destino ausente.** Sem `docx_path` e sem `--out`, cada arquivo do fluxo `docx`
volta com `success: false` e a mensagem
`Pasta de destino do DOCX nao configurada: defina docx_path no config ou use --out`.
Nunca grava ao lado da origem.

`.sdocx` e `.spd` são notas do Samsung Notes. O texto digitado vira Markdown;
o traço de caneta **não** é convertido nem passa por OCR — no lugar dele, na
posição em que aparece, fica o marcador `<parte desenhada>`. Quando a nota
carrega o PDF de origem (metade delas carrega), esse PDF atravessa o mesmo
pipeline Docling dos demais formatos, com as figuras recortadas indo para a
pasta `imagens/` do destino — não para o temporário de onde o PDF foi extraído.
Nota inteiramente manuscrita **não é erro**: converte com sucesso, só com os
marcadores e um aviso em `warnings`.

Cada documento vira `<nome-do-original>.md` na pasta de destino. As imagens
recortadas vão para uma subpasta `imagens/` **dentro dessa mesma pasta**, e os
links no Markdown são relativos — mover a pasta inteira não quebra as figuras.

### Pastas: a árvore de entrada se repete na saída

Passar uma **pasta** (na CLI, arrastando na fila da GUI ou pelo botão
"Adicionar na Fila" → "Pasta…") enfileira recursivamente todos os arquivos suportados de
dentro dela, subpastas incluídas. Cada `.md` guarda o subcaminho que o
original tinha, e as imagens de cada arquivo ficam na subpasta `imagens/`
daquele mesmo nível:

```
entrada/                          saída/
  Unidade I/aula.pdf      →         Unidade I/aula.md
                                    Unidade I/imagens/aula_extracted/...
  Unidade II/sub/lista.pdf →        Unidade II/sub/lista.md
```

Achatar tudo numa pasta só destruiria a organização já existente e faria dois
"Handout 001" de unidades diferentes colidirem pelo nome.

Na API, `expand_inputs` transforma pastas e globs em pares `(caminho, raiz)`, e
é a raiz que define o espelho:

```python
from batch import convert_batch, expand_inputs

convert_batch(expand_inputs(["C:/materiais/Calculo I"]),
              md_dir="C:/saida/Calculo I")
```

Arquivo avulso (sem raiz) continua caindo direto no destino, como sempre caiu.

---

## `convert_batch(...)`

```python
convert_batch(
    paths,                    # lista de caminhos
    md_dir=None,              # pasta de saída do fluxo: md_path (md) ou docx_path (docx)
    on_event=None,            # callback de progresso (ver abaixo)
    overrides=None,           # sobrescreve config só nesta execução
    timeout=1800,             # teto em segundos, POR ARQUIVO
    resume=False,             # pula o que já converteu (ver "Retomada")
    flow="md",                # "md" ou "docx"
    workers=None,             # None: um subprocesso por arquivo; N: pool de N workers
) -> list[dict]
```

### Retorno

Uma lista, **na mesma ordem da entrada**, com um dict por arquivo:

```python
[
  {"input": "C:/docs/a.pdf", "success": True,
   "output": "C:/saida/a.md", "error": None},
  {"input": "C:/docs/b.pdf", "success": False,
   "output": None, "error": "Worker crashed: std::bad_alloc"},
]
```

No fluxo `docx`, `output` é o `.docx` gravado (com `-2` se houve colisão). Com
`resume=True`, um arquivo pulado volta com `"skipped": true` e `success: true`.

`error` carrega a mensagem **real** do Docling, do PyTorch ou do sistema de
arquivos, não um texto genérico. `output` é `None` sempre que `success` é
`False`.

### Garantias

- **Falha não interrompe o lote.** Um `bad_alloc` na página 300 do terceiro
  arquivo não custa os outros trinta.
- **Cada documento roda num processo isolado.** Os modelos do Docling derrubam
  o processo com segfault e OOM; num lote grande isso vai acontecer, e o
  isolamento é o que impede de levar o lote junto.
- **Nada é gravado na configuração.** `md_dir` e `overrides` valem só para
  aquela execução. Rodar em lote é uso, não reconfiguração: um agente com
  `--out /tmp/x` não repõe a pasta padrão da GUI.
- **`timeout` é por arquivo**, não pelo lote. Um documento travado é abandonado
  e o lote segue.
- Arquivo inexistente ou de formato não suportado vira uma entrada de falha
  própria, não um erro que aborta tudo.

---

## Progresso

Passe `on_event` para acompanhar em tempo real. O callback recebe dicts, e
**todo evento carrega `file`, `index` e `batch_total`** — sem isso, um progresso
`20/60` no meio de um lote de 40 arquivos não diz de quem é.

| `type` | Quando | Campos além de `file`/`index`/`batch_total` |
| --- | --- | --- |
| `file_start` | antes de cada arquivo | — |
| `log` | mensagem do motor | `level` (`info`/`warn`/`error`), `message` |
| `progress` | por bloco de páginas | `current` e `total` **de páginas** |
| `file_done` | ao fim de cada arquivo | `success`, `output`, `error` |
| `engine` | início de cada arquivo do fluxo `docx` | `engine`: `layout` ou `ocr`. Só informativo: não encerra o arquivo (o `file_done` é que encerra) |

- `index` / `batch_total` → posição **no lote** (arquivo 3 de 40).
- `current` / `total` no `progress` → posição **dentro do documento** (página
  40 de 96).

As duas contagens têm chaves separadas de propósito. A primeira versão
reaproveitava `total` para as duas e destruía o total de páginas do documento.

`file_start` e `file_done` saem **para todo arquivo**, inclusive os recusados
por formato ou ausência — um agente conta esses eventos para saber que o lote
andou.

```python
def acompanhar(evento):
    if evento["type"] == "file_start":
        print(f"[{evento['index']}/{evento['batch_total']}] {evento['file']}")
    elif evento["type"] == "file_done":
        print("   ", "ok" if evento["success"] else evento["error"])

convert_batch(caminhos, md_dir="C:/saida", on_event=acompanhar)
```

**Progresso só existe por bloco em PDF de mais de 20 páginas.** Abaixo disso o
motor não fatia o documento, e o progresso vai de 0 direto a 100 no fim. No
fluxo `docx` com motor `layout` não há progresso por página: o `pdf2docx`
converte o arquivo numa chamada só.

---

## CLI

```
python -m batch <arquivos ou globs> [opções]
```

| Opção | Efeito |
| --- | --- |
| `--out <pasta>` | pasta de saída do fluxo ativo (default: `md_path` no `md`, `docx_path` no `docx`) |
| `--to md\|docx` | fluxo: documento → Markdown (default) ou PDF/imagem → DOCX |
| `--resume` | pula o que já converteu, ver [Retomada](#retomada---resume). Default: desligado |
| `--ocr auto\|on\|off` | OCR no fluxo `md`. No fluxo `docx` o OCR do Docling é sempre usado para páginas sem texto, e a flag não vale |
| `--formula auto\|on\|off` | enriquecimento de fórmula (LaTeX) |
| `--workers <n>` | processos persistentes que reusam os modelos entre arquivos (default 2). `0` volta a um subprocesso por arquivo |
| `--json` | imprime o resultado final como JSON no **stdout** |
| `--progress` | transmite os eventos como **NDJSON no stderr**, um por linha |
| `--progress-file <arq>` | grava os eventos NDJSON num arquivo, fluxo limpo |
| `--device auto\|cpu\|gpu` | aceleração |
| `--threads <n>` | threads de CPU do pipeline |
| `--timeout <s>` | teto por arquivo (default 1800) |

**Códigos de saída:** `0` tudo converteu · `1` pelo menos um arquivo falhou ·
`2` nenhum arquivo de entrada encontrado.

### Por que stdout e stderr separados

Com `--json --progress`, o **stdout** fica só com o array final (o agente
parseia de uma vez, no fim) e o **stderr** recebe uma linha JSON por evento (o
agente lê incrementalmente, enquanto roda). Misturar os dois obrigaria o
consumidor a separar progresso de resultado no mesmo fluxo.

```bash
python -m batch "C:/docs/*.pdf" --out C:/saida --json --progress \
  1>resultado.json 2>eventos.ndjson
```

> **O stderr não é só nosso.** O Docling escreve a própria barra de progresso
> (`Loading weights: 100%|###...`) direto no stderr, então o fluxo de
> `--progress` tem linhas que não são JSON no meio. Quem consome **precisa
> pular linha que não parseia**, ou usar `--progress-file`, que recebe só os
> nossos eventos:
>
> ```bash
> python -m batch "C:/docs/*.pdf" --out C:/saida --json >   --progress-file eventos.ndjson 1>resultado.json
> ```

Sem `--json`, a saída é uma linha legível por arquivo. Sem `--progress` e sem
`--json`, o andamento aparece em texto no stderr.

### Globs

O shell do Windows não expande curingas, então a CLI expande por conta própria
(`*`, `?`, `[]`). Um caminho literal segue adiante mesmo se não existir, para
virar uma entrada de falha nomeada em vez de um erro genérico do lote.

---

## Retomada (`--resume`)

Com `resume=True` (API) ou `--resume` (CLI), cada sucesso grava uma linha em
`<pasta de saída>/.conversion_log.ndjson`. A execução seguinte pula o arquivo
que já deu certo e cuja fonte não mudou desde então (compara o mtime).

- O log fica na pasta de saída do fluxo (`md_path` ou `docx_path`). Cada linha
  traz o campo `flow`; linha sem `flow` é do fluxo `md`, então logs antigos
  continuam valendo.
- Só valem as linhas do fluxo atual. Uma origem convertida em Markdown não é
  pulada no fluxo DOCX.
- **Default diferente na GUI e na CLI.** A GUI tem o checkbox
  `Retomar (pular ja convertidos)`, ligado por padrão, e só grava o log com ele
  marcado. A CLI tem `--resume` desligado: sem a flag, não lê nem grava o log.

## Fórmulas que não validam viram imagem

Todo bloco `$$...$$` passa pelo `latex2mathml` antes de sair. O que **reprova**
não vai como LaTeX quebrado nem some: a região da fórmula é recortada da página
do PDF e entra como imagem, com um comentário HTML dizendo por quê.

```markdown
![Fórmula pag.3](imagens/<doc>_extracted/p3_formula1.png)

<!-- formula como imagem: o LaTeX extraido nao e valido e nao renderizaria -->
```

Fórmula válida continua texto — pesquisável e copiável, que é o que se quer
quando está correta. Sem posição no documento (logo sem recorte possível) ou com
falha ao gravar o PNG, o bloco fica como está: LaTeX quebrado incomoda menos do
que link para imagem inexistente.

No corpus de Cálculo I, 3 de 172 blocos caíram nesse caminho.

---

## Auditoria da saída

```bash
python audit_markdown.py "C:/saida/Calculo I"
```

Varre os `.md` já convertidos e reporta, por classe de defeito e com a causa
nomeada, o que os reparos não pegaram: acento solto, entidade HTML, glifo de
montagem do LaTeX, repetição do modelo de fórmula, palavra soletrada,
delimitador sem par, marca combinante órfã, figura referenciada que não existe
em disco. Sai com `1` se achou algo, então serve de portão em script.

É assim que uma correção se prova no corpus inteiro, e não só no arquivo em que
foi escrita.

---

## Configuração

A API lê o mesmo `config.json` da GUI. `overrides` (ou as flags da CLI) mudam
valores **só naquela execução**:

```python
convert_batch(paths, md_dir="C:/saida",
              overrides={"device": "cpu", "num_threads": 4,
                         "formula_enrichment": False})
```

| Chave | Significado |
| --- | --- |
| `device` | `auto` / `cpu` / `gpu`. GPU indisponível cai para CPU com aviso no log. |
| `num_threads` | Threads de CPU do pipeline Docling. Default: núcleos **físicos** da máquina. Acima disso é SMT, que rende pouco em inferência. |
| `md_path` | Pasta dos `.md`. As imagens derivam dela; não há caminho separado. |
| `docx_path` | Pasta dos `.docx` (fluxo `docx`). Vazia: cada arquivo falha com erro, sem gravar ao lado da origem. |
| `formula_enrichment` | Equações viram LaTeX (`$$...$$`) em vez de `<!-- formula-not-decoded -->`. Baixa um modelo na primeira execução e deixa a conversão mais lenta. |

**OCR no fluxo `md`.** `ocr` (`--ocr`) em `auto` liga só para PDF sem camada de
texto. Ligar OCR num PDF que já tem texto **destrói** o documento: a passada de
OCR substitui a camada de texto que o PDF já tinha (um handout de 154 linhas
virou 4). Figuras recortadas não passam por OCR: o texto lido delas era ruído.
PDF digitalizado com OCR desligado converte vazio e diz isso em `warnings`.
No fluxo `docx`, o OCR é sempre o do Docling (ver [Dois fluxos](#dois-fluxos)).

Documento que não produz texto nenhum sai com `success: true` **e** um aviso em
`warnings`: sem ele, um `.md` vazio passaria por conversão bem sucedida.

Pela mesma razão, **uma conversão que não produz um único caractere também
avisa** (`warn`, e a mensagem entra em `warnings`). Um PDF digitalizado com o
OCR desligado gera um `.md` vazio e um `success: true`: sem o aviso, o lote
inteiro passa por convertido. Numa nota Samsung, o aviso nomeia o PDF embutido
que não rendeu texto.

---

## Exemplo completo

```python
from batch import convert_batch

def acompanhar(evento):
    if evento["type"] == "file_start":
        print(f"[{evento['index']}/{evento['batch_total']}] {evento['file']}")
    elif evento["type"] == "log" and evento["level"] != "info":
        print(f"   {evento['level']}: {evento['message']}")

resultados = convert_batch(
    ["C:/docs/artigo.pdf", "C:/docs/aula.pptx"],
    md_dir="C:/saida",
    on_event=acompanhar,
    overrides={"device": "gpu", "num_threads": 8},
)

falhas = [r for r in resultados if not r["success"]]
print(f"{len(resultados) - len(falhas)} de {len(resultados)} converteram")
for falha in falhas:
    print("FALHOU", falha["input"], "->", falha["error"])
```

---

## Limites conhecidos

- **Paralelismo limitado.** A GUI roda um arquivo por vez. A CLI usa 2 workers
  por padrão (`--workers`), e cada um carrega os próprios modelos; com pouca
  VRAM, `--workers 0` volta a um subprocesso por arquivo.
- **Retomada é opt-in.** Sem `--resume`, reexecutar sobrescreve os `.md` e os
  `.docx` existentes.
- **Sem cancelamento.** A GUI tem botão de cancelar; a API só tem `timeout`.
- **Traço de caneta do Samsung Notes não vira texto.** Vira o marcador
  `<parte desenhada>`; não há OCR de manuscrito, por decisão de produto.
- **A posição do marcador é a do objeto na página**, não a coordenada exata
  no papel: a ordem dos objetos dentro do `.page` é o que se conhece do
  formato.
