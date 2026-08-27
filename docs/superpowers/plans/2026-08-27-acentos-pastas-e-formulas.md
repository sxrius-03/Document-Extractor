# Acentos de LaTeX, pastas com subpastas e fórmulas — 27-08-2026

Executado. Origem: o Eduardo converteu
`C:\Eduardo\UFMT\materiais\20222 - AG - Cálculo I\01 - Unidade I ...` e o
Markdown saiu com "Fun¸ c˜ oes" no lugar de "Funções".

## Task 1: acento solto vira letra acentuada

- [x] Teste que falha (`tests/test_extraction_utils.py::TestDiacriticRepair`)
- [x] `repair_diacritics()` em `engines/utils.py`, chamada por `clean_markdown`
- [x] Verificado no arquivo real: 181 agudos, 170 tis, 145 cedilhas recompostos

**O achado:** PDF de LaTeX **não contém a letra composta**. O texto real é
`fun` + `U+00B8` + espaço + `c` + `U+02DC` + espaço + `ao`. Não é bug de
encoding de leitura nem do Docling: nenhum extrator pode recuperar o que não
está lá. Recompor é pós-processo.

**A regra:** o acento liga na letra **seguinte** e engole o espaço entre os
dois; o espaço **antes** do acento fica. Em "A ´ e o domínio", o `´ e` é a
palavra "é" inteira — juntar para trás produziria "Aé".

**Limite conhecido:** título all-caps `C ´ ALCULO` vira `C ÁLCULO`, não
`CÁLCULO`. Consertar isso exigiria juntar letra solta + palavra, o que
quebraria "A é o domínio". Um cabeçalho por documento — não vale o risco.

**Armadilha do Unicode:** `U+0131` (i sem pingo, que o LaTeX usa sob o acento)
+ combinante **não** tem forma composta. A base vira `i` antes do NFC.

## Task 2: pasta com subpastas, saída espelhada

- [x] Testes (`test_batch.py::TestFolderMirroring`, `test_queue_table.py::TestFolderDrop`,
      `test_markdown_output.py::TestMirroredSaveFromTheWindow`, `test_main_window.py::TestAddFolderButton`)
- [x] `expand_inputs` (era `_expand`) anda a pasta e devolve pares `(caminho, raiz)`
- [x] `_destination()` repete o subcaminho no destino; GUI e CLI usam a mesma
- [x] Botão "Adicionar pasta" + drop de pasta na fila
- [x] Linha da fila mostra o caminho relativo, não só o basename

**Por que a raiz viaja com o caminho:** sem ela não dá para saber qual pedaço
do caminho é estrutura a preservar. E `md_path` espelhado precisa chegar ao
**worker**, não só ao gravador do `.md`: é de `md_path` que o parser deriva a
pasta das imagens recortadas.

**Uma expansão só, usada pelos dois:** `queue_table` importa `expand_inputs` de
`batch`. Duas implementações divergiriam e a fila passaria a enfileirar coisa
diferente do lote headless.

## Task 3: fórmula vira LaTeX

- [x] Teste (`tests/test_formula_wiring.py`)
- [x] `build_pipeline_options()` extraída de `parse_document`
- [x] Chave `formula_enrichment` no schema (default `true`) + checkbox no painel
- [x] Verificado ponta a ponta: 11 `<!-- formula-not-decoded -->` viraram 11 blocos `$$`

**Por que a função saiu de dentro do `parse_document`:** opção esquecida no
pipeline custava uma conversão inteira para descobrir. Agora custa um teste.

**Custo:** baixa o `CodeFormulaV2` na primeira execução e deixa a conversão
mais lenta. Por isso é desligável no painel.

## Consertado de passagem

- CLI sem `--json` morria com `KeyError: 'total'`: o evento `file_start`
  carrega `batch_total`, e `total` é a contagem de PÁGINAS do progresso.
- Teste do painel escrevia no `config.json` **real** do usuário (o painel salva
  sozinho a cada toggle). Chegou a desligar o enriquecimento no meio da
  verificação e a fazer parecer que a feature não funcionava. Todo teste de
  painel tem de repontar `CONFIG_PATH`.
