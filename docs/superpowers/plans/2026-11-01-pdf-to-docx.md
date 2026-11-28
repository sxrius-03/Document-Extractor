# Fluxo PDF/Imagem → DOCX + "Adicionar na Fila" — Plano de Implementação

> **Para agentes:** SUB-SKILL OBRIGATÓRIA: usar superpowers:subagent-driven-development (recomendado) ou superpowers:executing-plans para executar este plano task a task. Os passos usam checkbox (`- [ ]`).

**Objetivo:** adicionar ao Document Extractor um segundo fluxo, PDF/imagem → DOCX editável, escolhido por um seletor na UI, e trocar "Adicionar pasta" por "Adicionar na Fila" (arquivos ou pasta).

**Arquitetura:** módulo novo Qt-free `engines/to_docx.py` com dois motores atrás de um roteador por arquivo: `pdf2docx` para PDF com texto em todas as páginas (fidelidade de layout) e Docling + `python-docx` para escaneado/imagem (hierarquia de títulos). `batch.py` ganha o parâmetro `flow` e a flag `--to docx`; a GUI só troca visibilidade de painel e passa o fluxo adiante.

**Stack:** Python (PyQt6 6.11, Docling, PyMuPDF 1.27.2.3, python-docx 1.2.0, pypdfium2), `pdf2docx==0.5.13` (novo), `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-01-pdf-to-docx-design.md` (inclui a seção "Decisões do Claude após a revisão do construtor"). Mockup aprovado: https://claude.ai/artifact/6SbrcmbGwbRm6397mcdS2v

## Restrições globais

- `config_schema.py`, `batch.py` e `engines/to_docx.py` **não importam Qt**.
- Nada hardcoded: caminhos vêm do config (`docx_path`); dependência nova com versão fixa em `requirements.txt`.
- Contrato do worker: eventos `{"type": "log"|"progress"|"result"}`; `result` é o único terminador. Evento novo `{"type": "engine", "engine": "layout"|"ocr"}` é informativo.
- Fluxo Markdown não pode mudar de comportamento (pasta com imagens no fluxo Markdown continua ignorando as imagens).
- Chave nova no config precisa entrar em `DEFAULT_CONFIG` (chave fora do schema é descartada por `load_config`) e em `SettingsPanel._collect_config`.
- TDD: teste que falha primeiro. Suíte: `powershell -File run_tests.ps1` (offscreen, sem display).
- Tema: `DESIGN.md` é a fonte; sem cor nova. Qualquer regra de `DESIGN.md` que deixe de descrever o código muda no mesmo commit.
- Texto de UI e mensagens em pt-BR sem acento nos literais de código (convenção do repo); `.ps1` sem acento nem em-dash.

## Review Focus

Cada linha vira teste na task indicada.

1. PDF protegido por senha/corrompido no fluxo DOCX → `Failed` com mensagem, fila segue (Task 4).
2. Arquivo 0 bytes ou lixo renomeado `.png` → "Formato nao suportado", nunca vira linha `Queued` válida (Task 1 e 4).
3. `.docx` de destino aberto no Word (`PermissionError`) → `Failed` citando o caminho, original intacto (Task 4).
4. Nome com acento, espaço e caminho longo (>240 chars) → DOCX gravado sem estourar o limite do Windows (Task 4).
5. TIFF multipágina → todas as páginas no DOCX (Task 3, teste de integração lento).

## Mapa de arquivos

| Arquivo | Responsabilidade |
|---|---|
| `config_schema.py` (mod) | tipo `image`, `flow_accepts`, `docx_path` |
| `engines/to_docx.py` (novo) | roteador, motor layout, builder Docling→Word, `convert_to_docx` |
| `batch.py` (mod) | `flow` em `convert_batch`/`expand_inputs`/`_pool_worker`, `--to`, log de retomada por fluxo |
| `pipeline.py` (mod) | `ExtractionRunner.start(..., flow)` |
| `queue_table.py` (mod) | coluna Motor, texto vazio por fluxo, filtro de drop por fluxo |
| `settings_panel.py` (mod) | `docx_path`, grupo Motor, `set_flow` |
| `main.py` (mod) | seletor de fluxo, menu Adicionar na Fila, `_start_next` por fluxo |
| `theme.py`, `DESIGN.md`, `docs/BATCH-API.md`, `requirements.txt` (mod) | estilo do seletor, documentação, dependência |
| `tests/test_to_docx.py` (novo), demais `tests/test_*.py` (mod) | testes |

---

### Task 0: Spike — `pdf2docx` roda com o PyMuPDF instalado?

**Files:** nenhum arquivo do repo muda, exceto `requirements.txt` se passar. Script descartável no scratchpad.

**Interfaces:** Produces: decisão go/no-go. Se **no-go, PARAR e reportar ao Eduardo** com o erro exato (spec: não trocar engine nem fixar versão sozinho).

- [ ] **Step 1:** descobrir o interpretador que o app usa (`run.bat`) e instalar `pdf2docx==0.5.13` nele. Registrar a versão do Python e do PyMuPDF antes e depois (o install não pode rebaixar o PyMuPDF; se tentar, abortar).
- [ ] **Step 2:** converter `tests/Present Perfect x Present Perfect Continuous.pdf` com `pdf2docx.Converter(...).convert(out)` e conferir com `python-docx`: (a) o texto normalizado (palavras) do DOCX é igual ao do PDF; (b) todo par (família, tamanho) de span do PDF (`Aptos`/`Arial` 12 pt) aparece em algum run do DOCX.
- [ ] **Step 3:** passou → adicionar `pdf2docx==0.5.13` (e as dependências transitivas novas que o pip instalou, fixadas) ao `requirements.txt` e commitar `chore: add pdf2docx`. Falhou → parar e reportar.

---

### Task 1: Tipos de arquivo, fluxos e config

**Files:** Modify `config_schema.py`, `batch.py` (`expand_inputs`), `tests/test_file_kind.py`, `tests/test_config_schema.py`, `tests/test_batch.py`.

**Interfaces — Produces:**
- `IMAGE_EXTENSIONS: frozenset[str]` = `{".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}`; adicionados a `SUPPORTED_EXTENSIONS` e a `KIND_BY_EXTENSION` com tipo `"image"`.
- `detect_kind(path) -> str|None` reconhece `"image"` por assinatura (PNG, JPEG, TIFF `II*\0`/`MM\0*`, BMP `BM`, WEBP `RIFF…WEBP`), lendo 12 bytes.
- `FLOW_MD = "md"`, `FLOW_DOCX = "docx"`; `flow_accepts(flow: str, path: str) -> bool` (md: `pdf|docx|pptx|samsung`; docx: `pdf|image`; kind `None` → False).
- `DEFAULT_CONFIG["docx_path"] = ""`.
- `expand_inputs(patterns, flow=FLOW_MD)`: o filtro de pasta passa a ser `flow_accepts(flow, caminho)`.

- [ ] **Step 1: testes que falham**
  - `test_detect_kind_image_by_signature`: bytes mínimos de PNG/JPEG/TIFF/BMP/WEBP em arquivos sem extensão → `"image"`.
  - `test_garbage_named_png_is_none`: 64 bytes aleatórios em `x.png` e arquivo vazio `y.jpg` → `detect_kind(...) is None` (Review Focus 2).
  - `test_flow_accepts_matrix`: `flow_accepts("docx", pdf)` e `(…, png)` True; `("docx", docx_file)` e `("docx", pptx_file)` False; `("md", png)` False; `("md", pdf)` True.
  - `test_default_config_has_docx_path`: `DEFAULT_CONFIG["docx_path"] == ""` e `load_config()` preserva `docx_path` gravado.
  - `test_expand_inputs_md_ignores_images`: pasta com `a.pdf` e `b.png`: `expand_inputs([pasta])` só devolve `a.pdf`; `expand_inputs([pasta], flow="docx")` devolve os dois.
- [ ] **Step 2:** rodar `python -m unittest tests.test_file_kind tests.test_config_schema tests.test_batch -v`; esperar FAIL (nome não definido).
- [ ] **Step 3:** implementar conforme Interfaces. `_ZIP_MARKERS`/ordem atual não mudam.
- [ ] **Step 4:** mesmo comando; esperar PASS e a suíte inteira (`run_tests.ps1`) sem regressão.
- [ ] **Step 5:** commit `feat: image kind, flow_accepts and docx_path config`.

---

### Task 2: Roteador e motor de layout (`pdf2docx`)

**Files:** Create `engines/to_docx.py`, `tests/test_to_docx.py`.

**Interfaces — Produces:**
- `ROUTE_LAYOUT = "layout"`, `ROUTE_OCR = "ocr"`.
- `route_for(path: str) -> str`: imagem → `ROUTE_OCR`; PDF → `ROUTE_LAYOUT` se **toda** página tem ao menos 1 caractere não-branco de texto (pypdfium2), senão `ROUTE_OCR`. Erro ao abrir o PDF propaga a exceção. `# ponytail:` página em branco legítima manda o arquivo para OCR; refinar contando objetos de imagem se acontecer.
- `convert_layout(src: str, dest: str, emit) -> None`: `pdf2docx.Converter(src).convert(dest)`; fecha o conversor em `finally`; emite `log info` de início e fim (progresso por arquivo, spec).

- [ ] **Step 1: testes que falham** (fixtures: o PDF de exemplo em `tests/`; PDF escaneado sintético = página 1 renderizada via pypdfium2 para PNG e reembrulhada em PDF só-imagem, gerado em `setUp` numa pasta temporária)
  - `test_route_digital_pdf_is_layout`: PDF de exemplo → `"layout"`.
  - `test_route_image_pdf_is_ocr`: PDF só-imagem → `"ocr"`; PNG → `"ocr"`.
  - `test_route_hybrid_pdf_is_ocr`: PDF com página 1 digital + página 2 só-imagem → `"ocr"` (spec: híbrido vai inteiro para Docling).
  - `test_convert_layout_keeps_text_and_fonts`: converter o exemplo; palavras normalizadas do DOCX == as do PDF; todo `(font family, size)` dos spans do PDF aparece nos runs do DOCX (mesma checagem do spike, agora travada em teste).
- [ ] **Step 2:** `python -m unittest tests.test_to_docx -v` → FAIL.
- [ ] **Step 3:** implementar. Import de `pdf2docx` dentro de `convert_layout` (módulo importável sem a lib).
- [ ] **Step 4:** PASS.
- [ ] **Step 5:** commit `feat: to_docx router and pdf2docx layout engine`.

---

### Task 3: Docling → Word (hierarquia)

**Files:** Modify `engines/to_docx.py`, `batch.py` (`_pool_worker.get_converter`), `tests/test_to_docx.py`; Create `tests/test_to_docx_integration.py`.

**Interfaces — Produces:**
- `append_docling(word, doc, emit) -> None`: `word` é `docx.Document`, `doc` é `DoclingDocument`. Percorre `doc.iterate_items()` na ordem de leitura. `TitleItem` → estilo `Title`; `SectionHeaderItem` com `level` L → `add_heading(texto, min(L, 9))`; `ListItem` → `List Number` se `enumerated` senão `List Bullet`; `TableItem` → tabela Word a partir de `item.data.grid` (células com `.text`), e sem grid → um parágrafo por linha de texto; `PictureItem` → `item.get_image(doc)` inline, largura ≤ largura útil da página; demais textos → parágrafo; quebra de página quando `prov[0].page_no` muda. Nível de título incerto (item sem `level`) → `emit(type="log", level="warn", ...)` e usa Heading 2.
- `convert_with_docling(src: str, cfg: dict, emit, converter=None) -> docx.Document`: cria `docx.Document()`; `converter` default = `DocumentConverter` com `InputFormat.PDF: PdfFormatOption` **e** `InputFormat.IMAGE: ImageFormatOption`, ambos com `build_pipeline_options(dict(cfg, ocr=True), device)`; PDF com >20 páginas é convertido em blocos de `chunk_size` (`page_range`) chamando `append_docling` a cada bloco, com `emit(type="progress", current=fim, total=paginas)` e `gc.collect()` entre blocos (mesmo motivo do `parse_document`: bad_alloc).
- `_pool_worker.get_converter` registra também `InputFormat.IMAGE` (`ImageFormatOption`) — sem isso imagem não converte no pool.

- [ ] **Step 1: testes que falham** (rápidos, sem modelos: `DoclingDocument` montado à mão com `add_heading`, `add_text`, `add_list_item`, `add_table`)
  - `test_append_docling_heading_levels`: doc com H1 "Unit 3", H2 "Grammar", parágrafo → no DOCX, `paragraph.style.name` é `"Heading 1"`, `"Heading 2"`, `"Normal"` e os textos batem.
  - `test_append_docling_lists_and_table`: 2 itens com marcador → `"List Bullet"`; item numerado → `"List Number"`; tabela 2x2 → `len(word.tables) == 1` e texto da célula (1,1) correto.
  - `test_append_docling_unknown_level_warns`: cabeçalho sem nível → evento `warn` emitido e estilo `"Heading 2"`.
  - `test_append_docling_empty_table_falls_back_to_paragraphs`: tabela sem grid não levanta e o texto aparece como parágrafos.
  - **Integração** (`tests/test_to_docx_integration.py`, `@unittest.skipUnless(os.environ.get("RUN_SLOW") == "1", ...)`): `test_ocr_png_roundtrip` — PNG da página 1 do exemplo → `convert_with_docling` → texto do DOCX contém `"PRESENT PERFECT"` e as palavras de `"Choose the correct"` (insensível a caixa); `test_multipage_tiff_all_pages` — TIFF de 2 frames (página 1 e 2 renderizadas) → DOCX contém uma palavra exclusiva de cada página (Review Focus 5).
- [ ] **Step 2:** `python -m unittest tests.test_to_docx -v` → FAIL nos novos.
- [ ] **Step 3:** implementar `append_docling`, `convert_with_docling` e o ajuste do `get_converter`.
- [ ] **Step 4:** PASS nos rápidos; rodar **uma vez** `RUN_SLOW=1 python -m unittest tests.test_to_docx_integration -v`, colar a saída no relatório. Se o `ImageFormatOption` rejeitar `PdfPipelineOptions`, reportar o erro exato em vez de contornar.
- [ ] **Step 5:** commit `feat: docling-to-word builder with real heading styles`.

---

### Task 4: `convert_to_docx`, nomes e integração no lote

**Files:** Modify `engines/to_docx.py`, `batch.py`, `tests/test_to_docx.py`, `tests/test_batch.py`.

**Interfaces — Consumes:** Tasks 1–3. **Produces:**
- `unique_docx_path(dest_dir: str, src: str, claimed: dict) -> str`: `<stem>.docx` em `dest_dir`; se `claimed` já tem esse alvo para **outra** origem, `<stem>-2.docx`, `-3`…; mesma origem reaproveita o próprio alvo; trunca o stem para o caminho completo ficar ≤ 240 caracteres; registra `claimed[alvo] = src`. `# ponytail:` só enxerga colisões da mesma execução; um DOCX de execução anterior com outra origem é sobrescrito, como o `.md` hoje.
- `convert_to_docx(src: str, target: str, cfg: dict, emit, converter=None) -> dict`: nunca levanta. Retorna `{"success": bool, "output": target|None, "error": str|None, "engine": "layout"|"ocr", "warnings": list}`. Emite `{"type": "engine", "engine": ...}` logo após rotear. Grava em arquivo temporário vizinho e faz `os.replace` para o alvo (nunca deixa DOCX pela metade). Erros viram mensagem com o caminho (`PermissionError` cita o alvo).
- `batch.convert_batch(paths, md_dir=None, ..., flow=FLOW_MD)`: com `flow="docx"` o diretório de saída é `cfg["docx_path"]` (ou `md_dir` do `--out`), a validação usa `flow_accepts` (falha: `"Formato nao suportado neste fluxo: <ext>"`), o alvo vem de `unique_docx_path` (um `claimed` por chamada) e vai em `file_cfg["docx_target"]`; no modo sem pool chama `convert_to_docx` direto num subprocesso (`_run_one` ganha o ramo), no pool o `_pool_worker` chama `convert_to_docx` quando `file_cfg.get("flow") == "docx"` com o converter OCR já cacheado. `write_output` para DOCX só repassa o `outcome` (o worker já gravou).
- Log de retomada: `_record_conversion(log_path, path, flow=FLOW_MD)` grava o campo `"flow"`; `_load_resume_log(log_path, flow=FLOW_MD)` só considera registros cujo `flow` (ausente = `"md"`) coincide.
- CLI: `--to {md,docx}` (default `md`); `--out` vale para o fluxo escolhido; `expand_inputs(args.inputs, flow=args.to)`. Códigos de saída e `--json` inalterados.

- [ ] **Step 1: testes que falham**
  - `test_unique_docx_path_collision`: `a.pdf` e `a.png` na mesma execução → `a.docx` e `a-2.docx`; reprocessar `a.pdf` com o mesmo `claimed` → `a.docx`.
  - `test_unique_docx_path_long_unicode_name`: stem de 300 caracteres com acento e espaços → `len(path) <= 240`, termina em `.docx`, sem levantar (Review Focus 4).
  - `test_convert_to_docx_layout_writes_file`: exemplo → `success`, `engine == "layout"`, arquivo abre no `python-docx`, nenhum `*.tmp` sobrando.
  - `test_convert_to_docx_encrypted_pdf_fails_with_message` (PDF cifrado gerado com PyMuPDF `save(encryption=...)`) e `..._corrupt_pdf_...` → `success False`, `error` não vazio, não levanta (Review Focus 1).
  - `test_convert_to_docx_locked_target`: abrir o alvo em modo exclusivo (ou patch de `os.replace` levantando `PermissionError`) → `success False`, `error` contém o caminho, o original e qualquer DOCX anterior intactos (Review Focus 3).
  - `test_convert_batch_docx_flow_rejects_docx_input` : `.docx` e `.pptx` no fluxo docx → entrada com `success False` e "neste fluxo", demais arquivos processam.
  - `test_convert_batch_docx_flow_end_to_end` (Docling mockado via `patch` em `convert_with_docling`; PDF digital real para o motor layout): saída em `docx_path`, árvore espelhada com pasta, `file_done` emitido.
  - `test_resume_log_is_per_flow`: converter `a.pdf` em `md` com `resume=True` e depois em `docx` com `resume=True` → o segundo **não** é pulado; registro antigo sem campo `flow` continua válido para `md`.
  - `test_cli_to_docx_flag`: `main(["--to", "docx", "--out", d, pdf])` → exit 0 e `.docx` em `d`; sem `--to`, comportamento de hoje.
- [ ] **Step 2:** `python -m unittest tests.test_to_docx tests.test_batch -v` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** PASS e `run_tests.ps1` completo verde.
- [ ] **Step 5:** commit `feat: pdf/image to docx flow in batch API and CLI`.

---

### Task 5: "Adicionar na Fila" (arquivo ou pasta)

**Files:** Modify `main.py`, `tests/test_main_window.py`.

**Interfaces — Produces:** `MainWindow.add_files()` (diálogo `QFileDialog.getOpenFileNames`, filtro por fluxo ativo mais "Todos (*.*)"), `MainWindow.add_folder()` (existente), e `self.btn_add` = `QPushButton("Adicionar na Fila")` com `QMenu` de duas ações: "Arquivos…" e "Pasta…". `btn_add_folder` deixa de existir. Arquivo escolhido que `flow_accepts` recusa é ignorado e contado numa linha `warn` do log. Nesta task o fluxo ativo é sempre `FLOW_MD` (o seletor chega na Task 7); ler o fluxo de `self.flow` com default `FLOW_MD`.

- [ ] **Step 1: testes que falham** (padrão de `test_main_window.py`; `QFileDialog` patchado)
  - `test_add_files_enqueues_chosen_files`: patch de `getOpenFileNames` devolvendo 2 PDFs → `queue_table.file_paths()` tem os 2, sem raiz (`root_for` é `None`).
  - `test_add_files_skips_unsupported_with_warning`: devolvendo um PDF e um `.txt` → só o PDF entra e o log tem uma linha `warn` mencionando 1 ignorado.
  - `test_add_menu_has_two_actions`: `btn_add.menu().actions()` com textos `Arquivos…` e `Pasta…`; `hasattr(window, "btn_add_folder")` é False.
  - `test_add_menu_folder_action_calls_add_folder`: acionar "Pasta…" chama `add_folder`.
- [ ] **Step 2:** `python -m unittest tests.test_main_window -v` → FAIL.
- [ ] **Step 3:** implementar; o ramo "Pasta…" reaproveita `add_folder` sem mudar sua lógica.
- [ ] **Step 4:** PASS e suíte verde.
- [ ] **Step 5:** commit `feat: Adicionar na Fila button with file or folder menu`.

---

### Task 6: Fila e painel por fluxo

**Files:** Modify `queue_table.py`, `settings_panel.py`, `tests/test_queue_table.py`, `tests/test_settings_panel.py`.

**Interfaces — Produces:**
- `supported_paths(urls, flow=FLOW_MD)`: arquivo avulso entra só se `flow_accepts(flow, path)`; pasta expande com `expand_inputs([pasta], flow)`.
- `QueueTable.set_flow(flow)`: `EMPTY_MESSAGE` por fluxo (md: o texto atual; docx: `"Arraste PDF ou imagens — ou uma pasta inteira — aqui"`), coluna 2 `"Motor"` visível só em docx (`setColumnHidden`), repaint. `QueueTable.set_engine(row: int, engine: str)` grava `"Layout"`/`"OCR"` na coluna 2. A fila mantém os itens ao trocar de fluxo.
- `SettingsPanel.set_flow(flow)`: mostra/oculta por visibilidade (sem duplicar widgets, Device e Threads são únicos): grupo Paths-md e `chk_formula` só em md; grupo Paths-docx (`docx_path_display`, `btn_docx_path`, rótulo `Figuras: ficam dentro do .docx, sem pasta separada`), grupo `Motor` (as duas rotas do mockup, texto informativo) e o rótulo `Device e Threads valem so para o motor OCR.` só em docx. `docx_path` entra em `_apply_config`, `_collect_config` e `_connect_signals`, com o mesmo `_pick_directory`/`_is_writable_dir`.

- [ ] **Step 1: testes que falham**
  - `test_supported_paths_respects_flow`: `.png` com `flow="md"` → ignorado; com `flow="docx"` → entra; `.pptx` com `flow="docx"` → ignorado.
  - `test_queue_flow_switch_keeps_rows_and_swaps_empty_message`: adicionar 1 arquivo, `set_flow("docx")` → `rowCount() == 1`, coluna Motor visível; esvaziar uma fila nova → `EMPTY_MESSAGE` do docx.
  - `test_set_engine_writes_cell`: `set_engine(0, "OCR")` → `item(0, 2).text() == "OCR"`.
  - `test_settings_set_flow_toggles_groups`: `set_flow("docx")` → `chk_formula.isHidden()` e o grupo Motor visível; `set_flow("md")` inverte; Device/Threads sempre visíveis (`isHidden()` False nos dois).
  - `test_settings_docx_path_persists`: escolher pasta (patch do diálogo) → `load_config()["docx_path"]` igual; reabrir o painel hidrata o campo.
- [ ] **Step 2:** `python -m unittest tests.test_queue_table tests.test_settings_panel -v` → FAIL.
- [ ] **Step 3:** implementar. A coluna Motor nasce no construtor (3 colunas), oculta por padrão.
- [ ] **Step 4:** PASS e suíte verde.
- [ ] **Step 5:** commit `feat: flow-aware queue table and settings panel`.

---

### Task 7: Seletor de fluxo e execução ponta a ponta na GUI

**Files:** Modify `main.py`, `pipeline.py`, `theme.py`, `tests/test_main_window.py`, `tests/test_pipeline.py`, `tests/test_theme.py`.

**Interfaces — Produces:**
- `ExtractionRunner.start(file_path, config_override=None, flow=FLOW_MD)`: valida com `flow_accepts` (falha: `"Formato nao suportado neste fluxo"` via `finished`), repassa `flow` em `file_cfg` e, no fluxo docx, `docx_target` calculado pelo chamador. O evento `engine` passa direto por `event_received`.
- `MainWindow.flow` (default `FLOW_MD`) e `MainWindow.set_flow(flow)`: dois `QPushButton` checkáveis `seg_md` / `seg_docx` num `QButtonGroup` exclusivo, `objectName`/propriedade para a QSS, rótulos `Markdown` e `PDF → DOCX`, linha-dica ao lado (textos do mockup). `set_flow` propaga para `queue_table.set_flow`, `settings_panel.set_flow`, e ajusta o filtro do diálogo de `add_files`. Desabilitado enquanto `runner.is_running()`.
- `_start_next`: no fluxo docx, destino = `docx_path` (+ espelhamento por `_destination`), alvo via `unique_docx_path` com um `claimed` da janela; linha cujo `flow_accepts` falha → status `Failed` + log `warn "ignorado neste fluxo"` e segue; `_on_event` trata `engine` com `queue_table.set_engine(self._current_row, ...)`; `_on_finished` no fluxo docx **não** chama `_save_markdown` (o worker já gravou) e loga `Salvo em <output>`; retomada usa o log por fluxo (Task 4).
- `theme.py`: QSS do seletor segmentado usando só tokens existentes (fundo `surface`, borda `border`, marcado = `accent`/`accent_ink`, foco `focus`), uma regra por estado `default/hover/focus/checked/disabled`.

- [ ] **Step 1: testes que falham**
  - `test_runner_rejects_wrong_flow_file`: `start(docx_file, flow="docx")` → `finished` com `success False` e "neste fluxo", sem iniciar worker.
  - `test_runner_forwards_flow_in_task_cfg`: com a fila de tarefas substituída por dublê, `start(pdf, cfg, flow="docx")` põe `file_cfg["flow"] == "docx"` na tupla.
  - `test_segmented_control_switches_flow`: clicar `seg_docx` → `window.flow == "docx"`, `queue_table` com Motor visível, `settings_panel.chk_formula.isHidden()`; clicar `seg_md` volta.
  - `test_switch_disabled_while_running`: com `runner._busy = True`, ambos os botões `isEnabled()` False.
  - `test_docx_flow_skips_incompatible_rows`: fila com 1 PDF e 1 `.pptx`, fluxo docx, `runner.start` dublado → o `.pptx` vira `Failed` com `warn` no log e o PDF é iniciado.
  - `test_engine_event_fills_motor_cell`: `_on_event({"type": "engine", "engine": "ocr"})` com `_current_row = 0` → célula `OCR`.
  - `test_docx_finish_does_not_write_markdown`: `_on_finished({"success": True, "output": caminho})` no fluxo docx → nenhum `.md` criado e log com "Salvo em".
  - `test_theme_has_segmented_rules`: a QSS contém regra `:checked` do seletor e nenhum hex fora de `TOKENS`.
- [ ] **Step 2:** `python -m unittest tests.test_main_window tests.test_pipeline tests.test_theme -v` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** PASS e `run_tests.ps1` completo verde.
- [ ] **Step 5:** commit `feat: flow switch wired through GUI and runner`.

---

### Task 8: Documentação e verificação visual

**Files:** Modify `DESIGN.md`, `docs/BATCH-API.md`, `docs/ARCHITECTURE.md`, `GEMINI.md`, `README.md`.

- [ ] **Step 1:** `DESIGN.md`: componente "Seletor de fluxo" (segmentado, tokens usados), botão "Adicionar na Fila" com menu, coluna Motor e grupo Motor; atualizar a linha de formatos aceitos e o texto de estado vazio. `docs/BATCH-API.md`: `--to docx`, `docx_path`, nomes `-2`, log de retomada por fluxo, eventos `engine`. `docs/ARCHITECTURE.md` e `GEMINI.md`/`README.md`: dois fluxos e dois motores (frases curtas, pt-BR).
- [ ] **Step 2:** script descartável fora do repo que abre a `MainWindow` offscreen (`QT_QPA_PLATFORM=offscreen`), preenche a fila com 3 arquivos de exemplo e grava `window.grab().save(...)` para: fluxo md, fluxo docx, menu Adicionar aberto. **Abrir os três PNG e descrever o que se vê** antes de declarar pronto; comparar com o mockup (diferença conhecida e aceita: a coluna Motor preenche ao iniciar o arquivo, não ao enfileirar, para não ler PDFs inteiros na thread da GUI).
- [ ] **Step 3:** conversão real, uma vez, pelo CLI: `python batch.py --to docx --out <pasta temporária> "tests/Present Perfect x Present Perfect Continuous.pdf"`; pedir ao Eduardo que abra o `.docx` no Word e confirme fonte, tamanho e posição (não há renderizador de Word aqui; a checagem automática cobre texto e fontes, não posição).
- [ ] **Step 4:** `run_tests.ps1` completo; commit `docs: document docx flow and add-to-queue`. Depois, `/update-brain`.
