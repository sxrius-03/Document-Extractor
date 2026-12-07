# PDF/Image → DOCX Flow + "Adicionar na Fila" Implementation Plan

> **For agents:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to execute this plan task by task. Steps use checkboxes (`- [ ]`).

**Goal:** add to Document Extractor a second flow, PDF/image → editable DOCX, chosen by a UI selector, and replace "Adicionar pasta" with "Adicionar na Fila" (files or folder).

**Architecture:** new Qt-free module `engines/to_docx.py` with two engines behind a per-file router: `pdf2docx` for PDFs with text on every page (layout fidelity) and Docling + `python-docx` for scanned/image input (heading hierarchy). `batch.py` gains the `flow` parameter and the `--to docx` flag; the GUI only toggles panel visibility and passes the flow along.

**Stack:** Python (PyQt6 6.11, Docling, PyMuPDF 1.27.2.3, python-docx 1.2.0, pypdfium2), `pdf2docx==0.5.13` (new), `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-01-pdf-to-docx-design.md` (includes the section "Claude's decisions after the builder review"). Approved mockup: https://claude.ai/artifact/6SbrcmbGwbRm6397mcdS2v

## Global Constraints

- `config_schema.py`, `batch.py` and `engines/to_docx.py` **do not import Qt**.
- Nothing hardcoded: paths come from config (`docx_path`); a new dependency with a fixed version in `requirements.txt`.
- Worker contract: events `{"type": "log"|"progress"|"result"}`; `result` is the only terminator. The new `{"type": "engine", "engine": "layout"|"ocr"}` event is informational.
- The Markdown flow cannot change behavior (a folder with images in the Markdown flow keeps ignoring the images).
- A new config key must enter `DEFAULT_CONFIG` (a key outside the schema is discarded by `load_config`) and `SettingsPanel._collect_config`.
- TDD: failing test first. Suite: `powershell -File run_tests.ps1` (offscreen, no display).
- Theme: `DESIGN.md` is the source; no new color. Any `DESIGN.md` rule that stops describing the code changes in the same commit.
- UI text and messages in pt-BR without accents inside code literals (repo convention); `.ps1` without accents or em dash.

## Review Focus

Each line becomes a test in the indicated task.

1. Password-protected/corrupt PDF in the DOCX flow → `Failed` with a message, the queue continues (Task 4).
2. 0-byte file or garbage renamed to `.png` → "Formato nao suportado", never becomes a valid `Queued` row (Task 1 and 4).
3. Destination `.docx` open in Word (`PermissionError`) → `Failed` naming the path, original intact (Task 4).
4. Name with accents, spaces and a long path (>240 chars) → DOCX written without blowing the Windows limit (Task 4).
5. Multi-page TIFF → all pages in the DOCX (Task 3, slow integration test).

## File Map

| File | Responsibility |
|---|---|
| `config_schema.py` (mod) | `image` type, `flow_accepts`, `docx_path` |
| `engines/to_docx.py` (new) | router, layout engine, Docling→Word builder, `convert_to_docx` |
| `batch.py` (mod) | `flow` in `convert_batch`/`expand_inputs`/`_pool_worker`, `--to`, per-flow resume log |
| `pipeline.py` (mod) | `ExtractionRunner.start(..., flow)` |
| `queue_table.py` (mod) | Engine column, empty text per flow, drop filter per flow |
| `settings_panel.py` (mod) | `docx_path`, Engine group, `set_flow` |
| `main.py` (mod) | flow selector, Add to Queue menu, `_start_next` per flow |
| `theme.py`, `DESIGN.md`, `docs/BATCH-API.md`, `requirements.txt` (mod) | selector style, documentation, dependency |
| `tests/test_to_docx.py` (new), other `tests/test_*.py` (mod) | tests |

---

### Task 0: Spike: does `pdf2docx` run with the installed PyMuPDF?

**Files:** no repo file changes, except `requirements.txt` if it passes. Disposable script in the scratchpad.

**Interfaces:** Produces: go/no-go decision. If **no-go, STOP and report to Eduardo** with the exact error (spec: do not swap the engine or pin a version on your own).

- [ ] **Step 1:** find the interpreter the app uses (`run.bat`) and install `pdf2docx==0.5.13` into it. Record the Python and PyMuPDF versions before and after (the install must not downgrade PyMuPDF; if it tries, abort).
- [ ] **Step 2:** convert `tests/Present Perfect x Present Perfect Continuous.pdf` with `pdf2docx.Converter(...).convert(out)` and check with `python-docx`: (a) the normalized text (words) of the DOCX equals that of the PDF; (b) every span (family, size) pair of the PDF (`Aptos`/`Arial` 12 pt) appears in some DOCX run.
- [ ] **Step 3:** passed → add `pdf2docx==0.5.13` (and the new transitive dependencies pip installed, pinned) to `requirements.txt` and commit `chore: add pdf2docx`. Failed → stop and report.

---

### Task 1: File types, flows and config

**Files:** Modify `config_schema.py`, `batch.py` (`expand_inputs`), `tests/test_file_kind.py`, `tests/test_config_schema.py`, `tests/test_batch.py`.

**Interfaces — Produces:**
- `IMAGE_EXTENSIONS: frozenset[str]` = `{".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}`; added to `SUPPORTED_EXTENSIONS` and to `KIND_BY_EXTENSION` with type `"image"`.
- `detect_kind(path) -> str|None` recognizes `"image"` by signature (PNG, JPEG, TIFF `II*\0`/`MM\0*`, BMP `BM`, WEBP `RIFF…WEBP`), reading 12 bytes.
- `FLOW_MD = "md"`, `FLOW_DOCX = "docx"`; `flow_accepts(flow: str, path: str) -> bool` (md: `pdf|docx|pptx|samsung`; docx: `pdf|image`; kind `None` → False).
- `DEFAULT_CONFIG["docx_path"] = ""`.
- `expand_inputs(patterns, flow=FLOW_MD)`: the folder filter becomes `flow_accepts(flow, caminho)`.

- [ ] **Step 1: failing tests**
  - `test_detect_kind_image_by_signature`: minimal PNG/JPEG/TIFF/BMP/WEBP bytes in files with no extension → `"image"`.
  - `test_garbage_named_png_is_none`: 64 random bytes in `x.png` and an empty file `y.jpg` → `detect_kind(...) is None` (Review Focus 2).
  - `test_flow_accepts_matrix`: `flow_accepts("docx", pdf)` and `(…, png)` True; `("docx", docx_file)` and `("docx", pptx_file)` False; `("md", png)` False; `("md", pdf)` True.
  - `test_default_config_has_docx_path`: `DEFAULT_CONFIG["docx_path"] == ""` and `load_config()` preserves a saved `docx_path`.
  - `test_expand_inputs_md_ignores_images`: folder with `a.pdf` and `b.png`: `expand_inputs([pasta])` returns only `a.pdf`; `expand_inputs([pasta], flow="docx")` returns both.
- [ ] **Step 2:** run `python -m unittest tests.test_file_kind tests.test_config_schema tests.test_batch -v`; expect FAIL (name not defined).
- [ ] **Step 3:** implement per Interfaces. `_ZIP_MARKERS`/current order do not change.
- [ ] **Step 4:** same command; expect PASS and the whole suite (`run_tests.ps1`) without regression.
- [ ] **Step 5:** commit `feat: image kind, flow_accepts and docx_path config`.

---

### Task 2: Router and layout engine (`pdf2docx`)

**Files:** Create `engines/to_docx.py`, `tests/test_to_docx.py`.

**Interfaces — Produces:**
- `ROUTE_LAYOUT = "layout"`, `ROUTE_OCR = "ocr"`.
- `route_for(path: str) -> str`: image → `ROUTE_OCR`; PDF → `ROUTE_LAYOUT` if **every** page has at least 1 non-blank text character (pypdfium2), otherwise `ROUTE_OCR`. An error opening the PDF propagates the exception. `# ponytail:` a legitimate blank page sends the file to OCR; refine by counting image objects if it happens.
- `convert_layout(src: str, dest: str, emit) -> None`: `pdf2docx.Converter(src).convert(dest)`; closes the converter in `finally`; emits `log info` at start and end (per-file progress, spec).

- [ ] **Step 1: failing tests** (fixtures: the sample PDF in `tests/`; synthetic scanned PDF = page 1 rendered via pypdfium2 to PNG and rewrapped as an image-only PDF, generated in `setUp` in a temporary folder)
  - `test_route_digital_pdf_is_layout`: sample PDF → `"layout"`.
  - `test_route_image_pdf_is_ocr`: image-only PDF → `"ocr"`; PNG → `"ocr"`.
  - `test_route_hybrid_pdf_is_ocr`: PDF with digital page 1 + image-only page 2 → `"ocr"` (spec: a hybrid goes entirely to Docling).
  - `test_convert_layout_keeps_text_and_fonts`: convert the sample; normalized DOCX words == those of the PDF; every `(font family, size)` of the PDF spans appears in the DOCX runs (same check as the spike, now locked in a test).
- [ ] **Step 2:** `python -m unittest tests.test_to_docx -v` → FAIL.
- [ ] **Step 3:** implement. Import `pdf2docx` inside `convert_layout` (module importable without the lib).
- [ ] **Step 4:** PASS.
- [ ] **Step 5:** commit `feat: to_docx router and pdf2docx layout engine`.

---

### Task 3: Docling → Word (hierarchy)

**Files:** Modify `engines/to_docx.py`, `batch.py` (`_pool_worker.get_converter`), `tests/test_to_docx.py`; Create `tests/test_to_docx_integration.py`.

**Interfaces — Produces:**
- `append_docling(word, doc, emit) -> None`: `word` is `docx.Document`, `doc` is `DoclingDocument`. Walks `doc.iterate_items()` in reading order. `TitleItem` → `Title` style; `SectionHeaderItem` with `level` L → `add_heading(texto, min(L, 9))`; `ListItem` → `List Number` if `enumerated` else `List Bullet`; `TableItem` → Word table from `item.data.grid` (cells with `.text`), and without grid → one paragraph per text line; `PictureItem` → `item.get_image(doc)` inline, width ≤ the page's usable width; other texts → paragraph; page break when `prov[0].page_no` changes. Uncertain heading level (item without `level`) → `emit(type="log", level="warn", ...)` and uses Heading 2.
- `convert_with_docling(src: str, cfg: dict, emit, converter=None) -> docx.Document`: creates `docx.Document()`; `converter` default = `DocumentConverter` with `InputFormat.PDF: PdfFormatOption` **and** `InputFormat.IMAGE: ImageFormatOption`, both with `build_pipeline_options(dict(cfg, ocr=True), device)`; a PDF with >20 pages is converted in blocks of `chunk_size` (`page_range`) calling `append_docling` per block, with `emit(type="progress", current=fim, total=paginas)` and `gc.collect()` between blocks (same reason as `parse_document`: bad_alloc).
- `_pool_worker.get_converter` also registers `InputFormat.IMAGE` (`ImageFormatOption`): without it an image does not convert in the pool.

- [ ] **Step 1: failing tests** (fast, no models: `DoclingDocument` built by hand with `add_heading`, `add_text`, `add_list_item`, `add_table`)
  - `test_append_docling_heading_levels`: doc with H1 "Unit 3", H2 "Grammar", a paragraph → in the DOCX, `paragraph.style.name` is `"Heading 1"`, `"Heading 2"`, `"Normal"` and the texts match.
  - `test_append_docling_lists_and_table`: 2 bullet items → `"List Bullet"`; numbered item → `"List Number"`; 2x2 table → `len(word.tables) == 1` and cell (1,1) text correct.
  - `test_append_docling_unknown_level_warns`: heading without level → `warn` event emitted and `"Heading 2"` style.
  - `test_append_docling_empty_table_falls_back_to_paragraphs`: a table without grid does not raise and the text appears as paragraphs.
  - **Integration** (`tests/test_to_docx_integration.py`, `@unittest.skipUnless(os.environ.get("RUN_SLOW") == "1", ...)`): `test_ocr_png_roundtrip` — PNG of page 1 of the sample → `convert_with_docling` → DOCX text contains `"PRESENT PERFECT"` and the words of `"Choose the correct"` (case-insensitive); `test_multipage_tiff_all_pages` — 2-frame TIFF (pages 1 and 2 rendered) → DOCX contains a word exclusive to each page (Review Focus 5).
- [ ] **Step 2:** `python -m unittest tests.test_to_docx -v` → FAIL on the new ones.
- [ ] **Step 3:** implement `append_docling`, `convert_with_docling` and the `get_converter` adjustment.
- [ ] **Step 4:** PASS on the fast ones; run **once** `RUN_SLOW=1 python -m unittest tests.test_to_docx_integration -v`, paste the output into the report. If `ImageFormatOption` rejects `PdfPipelineOptions`, report the exact error instead of working around it.
- [ ] **Step 5:** commit `feat: docling-to-word builder with real heading styles`.

---

### Task 4: `convert_to_docx`, names and batch integration

**Files:** Modify `engines/to_docx.py`, `batch.py`, `tests/test_to_docx.py`, `tests/test_batch.py`.

**Interfaces — Consumes:** Tasks 1–3. **Produces:**
- `unique_docx_path(dest_dir: str, src: str, claimed: dict) -> str`: `<stem>.docx` in `dest_dir`; if `claimed` already has that target for **another** source, `<stem>-2.docx`, `-3`…; the same source reuses its own target; truncates the stem so the full path stays ≤ 240 characters; records `claimed[alvo] = src`. `# ponytail:` it only sees collisions from the same run; a DOCX from a previous run with another source is overwritten, like the `.md` today.
- `convert_to_docx(src: str, target: str, cfg: dict, emit, converter=None) -> dict`: never raises. Returns `{"success": bool, "output": target|None, "error": str|None, "engine": "layout"|"ocr", "warnings": list}`. Emits `{"type": "engine", "engine": ...}` right after routing. Writes to a neighboring temporary file and does `os.replace` to the target (never leaves a half-written DOCX). Errors become a message with the path (`PermissionError` names the target).
- `batch.convert_batch(paths, md_dir=None, ..., flow=FLOW_MD)`: with `flow="docx"` the output directory is `cfg["docx_path"]` (or `md_dir` from `--out`), validation uses `flow_accepts` (failure: `"Formato nao suportado neste fluxo: <ext>"`), the target comes from `unique_docx_path` (one `claimed` per call) and goes into `file_cfg["docx_target"]`; in no-pool mode it calls `convert_to_docx` directly in a subprocess (`_run_one` gains the branch), in the pool `_pool_worker` calls `convert_to_docx` when `file_cfg.get("flow") == "docx"` with the OCR converter already cached. `write_output` for DOCX only passes the `outcome` through (the worker already wrote it).
- Resume log: `_record_conversion(log_path, path, flow=FLOW_MD)` writes the `"flow"` field; `_load_resume_log(log_path, flow=FLOW_MD)` only considers records whose `flow` (absent = `"md"`) matches.
- CLI: `--to {md,docx}` (default `md`); `--out` applies to the chosen flow; `expand_inputs(args.inputs, flow=args.to)`. Exit codes and `--json` unchanged.

- [ ] **Step 1: failing tests**
  - `test_unique_docx_path_collision`: `a.pdf` and `a.png` in the same run → `a.docx` and `a-2.docx`; reprocess `a.pdf` with the same `claimed` → `a.docx`.
  - `test_unique_docx_path_long_unicode_name`: 300-character stem with accents and spaces → `len(path) <= 240`, ends in `.docx`, does not raise (Review Focus 4).
  - `test_convert_to_docx_layout_writes_file`: sample → `success`, `engine == "layout"`, file opens in `python-docx`, no leftover `*.tmp`.
  - `test_convert_to_docx_encrypted_pdf_fails_with_message` (encrypted PDF generated with PyMuPDF `save(encryption=...)`) and `..._corrupt_pdf_...` → `success False`, non-empty `error`, does not raise (Review Focus 1).
  - `test_convert_to_docx_locked_target`: open the target in exclusive mode (or patch `os.replace` raising `PermissionError`) → `success False`, `error` contains the path, the original and any previous DOCX intact (Review Focus 3).
  - `test_convert_batch_docx_flow_rejects_docx_input` : `.docx` and `.pptx` in the docx flow → entry with `success False` and "neste fluxo", the other files process.
  - `test_convert_batch_docx_flow_end_to_end` (Docling mocked via `patch` on `convert_with_docling`; real digital PDF for the layout engine): output in `docx_path`, tree mirrored with folder, `file_done` emitted.
  - `test_resume_log_is_per_flow`: convert `a.pdf` in `md` with `resume=True` and then in `docx` with `resume=True` → the second is **not** skipped; an old record without a `flow` field stays valid for `md`.
  - `test_cli_to_docx_flag`: `main(["--to", "docx", "--out", d, pdf])` → exit 0 and `.docx` in `d`; without `--to`, today's behavior.
- [ ] **Step 2:** `python -m unittest tests.test_to_docx tests.test_batch -v` → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** PASS and full `run_tests.ps1` green.
- [ ] **Step 5:** commit `feat: pdf/image to docx flow in batch API and CLI`.

---

### Task 5: "Adicionar na Fila" (file or folder)

**Files:** Modify `main.py`, `tests/test_main_window.py`.

**Interfaces — Produces:** `MainWindow.add_files()` (dialog `QFileDialog.getOpenFileNames`, filter by active flow plus "Todos (*.*)"), `MainWindow.add_folder()` (existing), and `self.btn_add` = `QPushButton("Adicionar na Fila")` with a `QMenu` of two actions: "Arquivos…" and "Pasta…". `btn_add_folder` ceases to exist. A chosen file that `flow_accepts` refuses is ignored and counted in a `warn` log line. In this task the active flow is always `FLOW_MD` (the selector arrives in Task 7); read the flow from `self.flow` with default `FLOW_MD`.

- [ ] **Step 1: failing tests** (pattern of `test_main_window.py`; `QFileDialog` patched)
  - `test_add_files_enqueues_chosen_files`: patch of `getOpenFileNames` returning 2 PDFs → `queue_table.file_paths()` has both, with no root (`root_for` is `None`).
  - `test_add_files_skips_unsupported_with_warning`: returning one PDF and one `.txt` → only the PDF enters and the log has a `warn` line mentioning 1 ignored.
  - `test_add_menu_has_two_actions`: `btn_add.menu().actions()` with texts `Arquivos…` and `Pasta…`; `hasattr(window, "btn_add_folder")` is False.
  - `test_add_menu_folder_action_calls_add_folder`: triggering "Pasta…" calls `add_folder`.
- [ ] **Step 2:** `python -m unittest tests.test_main_window -v` → FAIL.
- [ ] **Step 3:** implement; the "Pasta…" branch reuses `add_folder` without changing its logic.
- [ ] **Step 4:** PASS and suite green.
- [ ] **Step 5:** commit `feat: Adicionar na Fila button with file or folder menu`.

---

### Task 6: Queue and panel per flow

**Files:** Modify `queue_table.py`, `settings_panel.py`, `tests/test_queue_table.py`, `tests/test_settings_panel.py`.

**Interfaces — Produces:**
- `supported_paths(urls, flow=FLOW_MD)`: a standalone file enters only if `flow_accepts(flow, path)`; a folder expands with `expand_inputs([pasta], flow)`.
- `QueueTable.set_flow(flow)`: `EMPTY_MESSAGE` per flow (md: the current text; docx: `"Arraste PDF ou imagens — ou uma pasta inteira — aqui"`), column 2 `"Motor"` visible only in docx (`setColumnHidden`), repaint. `QueueTable.set_engine(row: int, engine: str)` writes `"Layout"`/`"OCR"` into column 2. The queue keeps its items when switching flow.
- `SettingsPanel.set_flow(flow)`: shows/hides by visibility (without duplicating widgets, Device and Threads are unique): Paths-md group and `chk_formula` only in md; Paths-docx group (`docx_path_display`, `btn_docx_path`, label `Figuras: ficam dentro do .docx, sem pasta separada`), `Motor` group (the two routes from the mockup, informational text) and the label `Device e Threads valem so para o motor OCR.` only in docx. `docx_path` enters `_apply_config`, `_collect_config` and `_connect_signals`, with the same `_pick_directory`/`_is_writable_dir`.

- [ ] **Step 1: failing tests**
  - `test_supported_paths_respects_flow`: `.png` with `flow="md"` → ignored; with `flow="docx"` → enters; `.pptx` with `flow="docx"` → ignored.
  - `test_queue_flow_switch_keeps_rows_and_swaps_empty_message`: add 1 file, `set_flow("docx")` → `rowCount() == 1`, Engine column visible; empty a new queue → the docx `EMPTY_MESSAGE`.
  - `test_set_engine_writes_cell`: `set_engine(0, "OCR")` → `item(0, 2).text() == "OCR"`.
  - `test_settings_set_flow_toggles_groups`: `set_flow("docx")` → `chk_formula.isHidden()` and the Motor group visible; `set_flow("md")` inverts; Device/Threads always visible (`isHidden()` False on both).
  - `test_settings_docx_path_persists`: pick a folder (dialog patch) → `load_config()["docx_path"]` equal; reopening the panel hydrates the field.
- [ ] **Step 2:** `python -m unittest tests.test_queue_table tests.test_settings_panel -v` → FAIL.
- [ ] **Step 3:** implement. The Engine column is born in the constructor (3 columns), hidden by default.
- [ ] **Step 4:** PASS and suite green.
- [ ] **Step 5:** commit `feat: flow-aware queue table and settings panel`.

---

### Task 7: Flow selector and end-to-end execution in the GUI

**Files:** Modify `main.py`, `pipeline.py`, `theme.py`, `tests/test_main_window.py`, `tests/test_pipeline.py`, `tests/test_theme.py`.

**Interfaces — Produces:**
- `ExtractionRunner.start(file_path, config_override=None, flow=FLOW_MD)`: validates with `flow_accepts` (failure: `"Formato nao suportado neste fluxo"` via `finished`), passes `flow` on in `file_cfg` and, in the docx flow, `docx_target` computed by the caller. The `engine` event passes straight through `event_received`.
- `MainWindow.flow` (default `FLOW_MD`) and `MainWindow.set_flow(flow)`: two checkable `QPushButton`s `seg_md` / `seg_docx` in an exclusive `QButtonGroup`, `objectName`/property for the QSS, labels `Markdown` and `PDF → DOCX`, hint line beside them (mockup texts). `set_flow` propagates to `queue_table.set_flow`, `settings_panel.set_flow`, and adjusts the `add_files` dialog filter. Disabled while `runner.is_running()`.
- `_start_next`: in the docx flow, destination = `docx_path` (+ mirroring via `_destination`), target via `unique_docx_path` with a window-level `claimed`; a row whose `flow_accepts` fails → `Failed` status + `warn "ignorado neste fluxo"` log and it moves on; `_on_event` handles `engine` with `queue_table.set_engine(self._current_row, ...)`; `_on_finished` in the docx flow does **not** call `_save_markdown` (the worker already wrote it) and logs `Salvo em <output>`; resume uses the per-flow log (Task 4).
- `theme.py`: QSS for the segmented selector using only existing tokens (background `surface`, border `border`, checked = `accent`/`accent_ink`, focus `focus`), one rule per state `default/hover/focus/checked/disabled`.

- [ ] **Step 1: failing tests**
  - `test_runner_rejects_wrong_flow_file`: `start(docx_file, flow="docx")` → `finished` with `success False` and "neste fluxo", without starting a worker.
  - `test_runner_forwards_flow_in_task_cfg`: with the task queue replaced by a double, `start(pdf, cfg, flow="docx")` puts `file_cfg["flow"] == "docx"` in the tuple.
  - `test_segmented_control_switches_flow`: click `seg_docx` → `window.flow == "docx"`, `queue_table` with Engine visible, `settings_panel.chk_formula.isHidden()`; clicking `seg_md` goes back.
  - `test_switch_disabled_while_running`: with `runner._busy = True`, both buttons `isEnabled()` False.
  - `test_docx_flow_skips_incompatible_rows`: queue with 1 PDF and 1 `.pptx`, docx flow, `runner.start` doubled → the `.pptx` becomes `Failed` with a `warn` in the log and the PDF starts.
  - `test_engine_event_fills_motor_cell`: `_on_event({"type": "engine", "engine": "ocr"})` with `_current_row = 0` → `OCR` cell.
  - `test_docx_finish_does_not_write_markdown`: `_on_finished({"success": True, "output": caminho})` in the docx flow → no `.md` created and a log with "Salvo em".
  - `test_theme_has_segmented_rules`: the QSS contains a `:checked` rule for the selector and no hex outside `TOKENS`.
- [ ] **Step 2:** `python -m unittest tests.test_main_window tests.test_pipeline tests.test_theme -v` → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** PASS and full `run_tests.ps1` green.
- [ ] **Step 5:** commit `feat: flow switch wired through GUI and runner`.

---

### Task 8: Documentation and visual verification

**Files:** Modify `DESIGN.md`, `docs/BATCH-API.md`, `docs/ARCHITECTURE.md`, `GEMINI.md`, `README.md`.

- [ ] **Step 1:** `DESIGN.md`: "Flow selector" component (segmented, tokens used), "Adicionar na Fila" button with menu, Engine column and Engine group; update the accepted formats line and the empty-state text. `docs/BATCH-API.md`: `--to docx`, `docx_path`, `-2` names, per-flow resume log, `engine` events. `docs/ARCHITECTURE.md` and `GEMINI.md`/`README.md`: two flows and two engines (short sentences, English).
- [ ] **Step 2:** disposable script outside the repo that opens the `MainWindow` offscreen (`QT_QPA_PLATFORM=offscreen`), fills the queue with 3 sample files and saves `window.grab().save(...)` for: md flow, docx flow, Add menu open. **Open the three PNGs and describe what you see** before declaring it ready; compare with the mockup (known and accepted difference: the Engine column fills when the file starts, not when it is queued, to avoid reading whole PDFs on the GUI thread).
- [ ] **Step 3:** real conversion, once, through the CLI: `python batch.py --to docx --out <pasta temporária> "tests/Present Perfect x Present Perfect Continuous.pdf"`; ask Eduardo to open the `.docx` in Word and confirm font, size and position (there is no Word renderer here; the automatic check covers text and fonts, not position).
- [ ] **Step 4:** full `run_tests.ps1`; commit `docs: document docx flow and add-to-queue`. Afterwards, `/update-brain`.
