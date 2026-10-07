# Document Extractor — CLI para agentes

Caminho do projeto: `D:\Programação\Projetos\Programas\Document-Extractor`

A CLI existe para converter documentos em Markdown **sem abrir a interface**.
Ela é a porta de entrada de agentes, scripts e pipelines: mesma extração da
GUI, mesmo motor isolado, mesma config, mas com entrada/saída de máquina.

## Comando básico

```bash
cd D:\\Programação\\Projetos\\Programas\\Document-Extractor
python -m batch "C:/docs/*.pdf" --out C:/saida --json
```

Pasta inteira, recursiva, espelhando a árvore de entrada:

```bash
python -m batch "C:/materiais/Cálculo I" --out "C:/saida/Cálculo I" --json
```

Formatos aceitos: `.pdf`, `.docx`, `.pptx`, `.sdocx`, `.spd`.
`.xlsx` **não** está no pipeline atual.

## Saída

Com `--json`, o stdout é um array limpo:

```json
[
  {
    "input": "C:/docs/a.pdf",
    "success": true,
    "output": "C:/saida/a.md",
    "error": null
  }
]
```

Cada documento vira `<nome-do-original>.md`. As figuras recortadas vão para
`imagens/` dentro da pasta de destino do respectivo `.md`, e os links no
Markdown são relativos.

## Flags importantes

```bash
python -m batch <entradas> [opções]
```

| Flag | Efeito |
| --- | --- |
| `--out <pasta>` | destino dos `.md`; default: `md_path` do `config.json` |
| `--json` | stdout como JSON |
| `--progress` | eventos NDJSON no stderr |
| `--progress-file <arq>` | eventos NDJSON em arquivo separado (fluxo limpo) |
| `--workers <n>` | workers persistentes; default `2`. `0` volta ao subprocesso-por-arquivo |
| `--device auto\|cpu\|gpu` | força aceleração |
| `--threads <n>` | threads de CPU do pipeline |
| `--timeout <s>` | teto por arquivo; default `1800` |
| `--formula auto\|on\|off` | LaTeX para fórmulas; default `auto` |
| `--ocr auto\|on\|off` | OCR só se não houver camada de texto; default `auto` |
| `--resume` | pula arquivos já convertidos e não modificados |

## Códigos de saída

| Código | Significado |
| --- | --- |
| `0` | tudo converteu |
| `1` | pelo menos um arquivo falhou |
| `2` | nenhum arquivo de entrada encontrado |

## Progresso e logs

Sem `--json`, o resultado sai em texto. Com `--json --progress`, stdout fica só
com o JSON final e stderr recebe um evento JSON por linha. O stderr também pode
carregar a barra do Docling, então pule linha que não parseia como JSON — ou
use `--progress-file` para isolar os eventos:

```bash
python -m batch "C:/docs/*.pdf" --out C:/saida --json \
  --progress-file eventos.ndjson 1>resultado.json 2>docling.log
```

## Retomada

`--resume` registra sucesso em `<destino>/.conversion_log.ndjson`. Na próxima
chamada, só reconverte arquivo novo ou fonte modificada desde a última
conversão com sucesso. Sem `--resume`, reconverte tudo de novo.

## API Python

```python
from batch import convert_batch

resultados = convert_batch(
    ["a.pdf", "b.docx"],
    md_dir="C:/saida",
    overrides={"device": "cpu", "num_threads": 4},
    workers=2,
    resume=True,
)
```

`results` vem na mesma ordem da entrada:

```python
{"input": "...", "success": True, "output": "...", "error": None}
```

## Falhas esperadas

- Falha de um arquivo **não aborta o lote**.
- Um arquivo inexistente ou formato não suportado vira entrada de falha
  nomeada, não exceção.
- Documento sem texto sai com `success: true` e aviso em `warnings`.
- `.sdocx`/`.spd` inteiramente manuscritas convertem com marcadores
  `<parte desenhada>` e aviso; traço de caneta não vira texto.
- Dois formatos com o mesmo nome-base na mesma pasta de destino colidem
  (`teste.docx` e `teste.pptx` viram `teste.md`). Espelhe em subpastas ou use
  destinos separados.

## Teste rápido de funcionalidade

```bash
python -m batch --help
python -m pytest tests/test_batch.py -q
```
