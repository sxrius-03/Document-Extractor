# Design: Granite Docling V2 replaces the modular PDF pipeline

Date: 2026-12-09. Decisions: Eduardo. Status: approved design, pending spec review.

## Context

The app already pins `docling==2.95.0` (requirements.txt). Installed
environment: docling 2.93.0, transformers 5.8.0, RTX 5060 Ti 16GB.

The target of this revamp is IBM Granite Docling V2, the vision-language
model family published 2026-11-30 (`ibm-granite/granite-docling-v2-500m`,
494M params, and `ibm-granite/granite-docling-v2-2b`, 2.2B params). Both
models read a rendered page image in one pass and emit DocLang markup with
element types, bounding boxes, reading order, tables and formulas. Docling
parses DocLang into the same `DoclingDocument` the app consumes today.

Evidence gathered before this design:

- Installed docling 2.93.0 has no `granite_docling_v2_500m` preset:
  `VlmConvertOptions.from_preset("granite_docling_v2_500m")` raises KeyError.
  Available presets stop at `granite_docling` (258M, v1).
- Official Docling example for Granite Docling v2 500M requires
  transformers 5.23.0 or later (native
  `GraniteDoclingForConditionalGeneration` architecture). Installed
  transformers is 5.8.0.
- Official model catalog lists both v2 presets with Transformers support.
  The 2B preset allows 16384 new tokens per page. The 500M preset has a
  coarse path (64 image tokens/tile) and a fine path (256 tokens/tile)
  with an in-model density router (`fine_route`).
- The SDK default VLM preset stays `granite_docling` (258M v1). A bare
  `VlmPipelineOptions()` therefore runs the old model. The builder in this
  design always selects a v2 preset explicitly.
- Hybrid mode (`force_backend_text=True`) documentation describes DocTags
  response format. Granite v2 emits DocLang. Hybrid behavior with v2
  presets is unverified.

Current modular pipeline surface:

- `engines/parser.py::build_pipeline_options` builds `PdfPipelineOptions`
  (accelerator, layout/table/OCR batch sizes, `do_table_structure`,
  `do_ocr` with `EasyOcrOptions`, `generate_picture_images`,
  `images_scale`, `do_formula_enrichment`).
- `engines/parser.py::parse_document` chunks PDFs over 20 pages through
  `converter.convert(page_range=...)`, crops figures, repairs markdown.
- `batch.py::_pool_worker.get_converter` caches up to 4 converters keyed
  by `(formula_enrichment, ocr)`.
- `engines/to_docx.py::convert_with_docling` reuses the same options for
  PDF and image inputs in the DOCX flow OCR route.
- `config_schema.DEFAULT_CONFIG` carries `formula_enrichment`; the
  settings panel exposes a "Formulas em LaTeX" checkbox.
- `engines/extract_docx.py` and `engines/extract_pptx.py` are standalone
  scripts with their own default `DocumentConverter`. The GUI/batch path
  reaches DOCX/PPTX through `parse_document` with format defaults.

## Decisions

1. Replace the modular pipeline with the VLM pipeline for PDF and image
   inputs. Layout, OCR, table structure and formula enrichment stop being
   separate stages.
2. Model size follows the resolved device: CUDA selects
   `granite_docling_v2_2b`, CPU selects `granite_docling_v2_500m`. A new
   config key `vlm_model` overrides the preset name. Empty string means
   device selection.
3. The 2B model runs on CPU through the Transformers engine. No official
   CPU timing exists; independent reports describe CPU loading succeeding
   with slow generation. GPU runs the 2B model on the 16GB card.
4. Pure VLM conversion. `force_backend_text` stays off. Downstream repairs
   stay in place as safety nets: negation restore from PDF raw text,
   `clean_markdown`, formula fallback.
5. The VLM must resolve to a v2 model, verifiably:
   - the builder passes an explicit preset name to
     `VlmConvertOptions.from_preset`, never the SDK default;
   - the builder checks `model_spec.default_repo_id` against
     `ibm-granite/granite-docling-v2-2b` and
     `ibm-granite/granite-docling-v2-500m` and raises on mismatch;
   - the worker log emits one line naming the resolved repo id when a
     converter is built;
   - a unit test asserts the repo id for CUDA, CPU and override cases.
6. Engine pinned to Transformers (`TransformersVlmEngineOptions`).
   Windows has no MLX. In-process vLLM stays out of scope.

## Design

### Dependencies

- docling: 2.95.0 to the newest 2.x release carrying the
  `granite_docling_v2_*` presets. The exact floor gets verified at install
  time by importing the preset; requirements pins record the installed
  versions after the upgrade.
- transformers: 5.8.0 to 5.23.0 or newer.
- torch cu128 stays. PyQt6 stays.
- requirements.txt: pin lines for docling, docling-core,
  docling-ibm-models, docling-parse, docling-slim and transformers update
  to the installed versions. The remaining freeze lines stay untouched.
  `pip check` must pass after the upgrade.

### Converter builder

`build_pipeline_options` becomes `build_vlm_options(config,
resolved_device)` in `engines/parser.py`. It returns
`VlmPipelineOptions`:

- `vlm_options`: `VlmConvertOptions.from_preset(preset,
  engine_options=TransformersVlmEngineOptions())`, preset from decision 2.
- Repo id guard from decision 5 runs inside the builder.
- `accelerator_options`: device from the existing resolution (auto/gpu/cpu
  config plus CUDA probe), `num_threads` from config. CPU runs the 500M
  preset by default under this mapping.
- `generate_page_images=True`, feeding figure crops and DOCX pictures.
- 500M only: `extra_processor_kwargs` sets `fine_route` to `"auto"` so the
  model density router picks coarse or fine per page. Transformers engine
  supports the router.

Callers:

- `parse_document`: `DocumentConverter(format_options={InputFormat.PDF:
  PdfFormatOption(pipeline_cls=VlmPipeline, pipeline_options=opts)})`.
- `batch.py::_pool_worker`: the converter cache key collapses to the
  resolved preset. One converter per worker. The log line from decision 5
  fires on first build in each worker.
- `engines/to_docx.py::convert_with_docling`: PDF and IMAGE format options
  both use `pipeline_cls=VlmPipeline`. The layout route (pdf2docx) stays
  unchanged.
- `engines/extract_docx.py` / `extract_pptx.py`: unchanged.

### Config and GUI

- `DEFAULT_CONFIG`: `formula_enrichment` removed, `vlm_model: ""` added.
- `load_config` already drops keys outside the schema, so existing
  `config.json` files lose `formula_enrichment` on next load with no
  migration code.
- Overrides read only by the old builder (`ocr`, `layout_batch_size`,
  `table_batch_size`, `ocr_batch_size`, `images_scale`) stop being read.
  `chunk_size` keeps its role in page chunking.
- Settings panel: the formula checkbox and its save/load wiring are
  removed. The OCR hint label text updates to the VLM engine. Device and
  threads controls stay.

### Downstream behavior

Unchanged stages, in order: chunked conversion over 20 pages with
`page_range`, figure extraction and injection, `clean_markdown` repairs,
negation restore from the PDF text layer, formula fallback, Samsung Notes
recursion (embedded PDF re-enters `parse_document`), simulation fallback
when docling is absent.

Two adjustments:

- The empty-text warning message changes. The VLM reads scanned pages, so
  the current wording ("este app nao faz OCR de pagina") becomes wrong.
  The empty check itself stays.
- Conversion status handling: the VLM pipeline reports
  `PARTIAL_SUCCESS` when output hits the token limit without EOS. The
  document still returns; a warning with the real status text joins the
  warnings list.

### Probes during implementation

Each item below is verified by a slow integration run before code relies
on it:

1. VLM pictures carry `pil_image` after `generate_page_images=True`
   (figure crops in `extract_figures`, DOCX pictures in `append_docling`).
2. Markdown export emits the `<!-- image -->` placeholder that
   `inject_figures` matches.
3. `ImageFormatOption(pipeline_cls=VlmPipeline)` converts image inputs.
4. Formula fallback no-ops on VLM-produced LaTeX (valid formulas pass
   through untouched).
5. `page_range` chunking assembles pages in order under the VLM pipeline.

A failed probe changes the affected component design and gets recorded in
the implementation plan before proceeding.

## Tests

- `tests/test_formula_wiring.py` is replaced by
  `tests/test_vlm_wiring.py`: preset by device (CUDA to 2B repo, CPU to
  500M repo), `vlm_model` override wins, repo id guard raises on a wrong
  preset, engine pinned to Transformers, `generate_page_images` on.
  Mock-based, following the current suite style.
- Parser test mocks update for the new builder import surface.
- Config and settings tests drop `formula_enrichment` expectations.
- Slow integration (`RUN_SLOW=1`): existing DOCX roundtrip tests move to
  the VLM converter; one markdown test converts the fixture PDF through
  `parse_document` and asserts expected text plus at least one cropped
  figure file when the fixture has a picture.
- Full test suite green is the merge gate.

## Delivery

Branch `feat/granite-docling-v2` in this repository. Commits per layer:
dependency upgrade, builder and caller wiring, config and GUI cleanup,
tests and docs. Draft PR against the default branch, diffs kept under the
project ceiling per commit where practical.

End verification, with evidence pasted in the PR:

1. `RUN_SLOW=1` integration tests on GPU (first run downloads the 2B
   weights, about 5GB; the log line from decision 5 shows the repo id).
2. One born-digital math PDF and one scanned PDF converted through
   `batch.py`; `audit_markdown.py` scan on the output.
3. GUI smoke: settings panel without the formula checkbox, one file
   through the queue, log line naming the v2 model.

Docs updated in the same PR: README, GEMINI.md stack line,
`docs/ARCHITECTURE.md` pipeline description, CEREBRO entry.

## Skipped

- vLLM serving (in-process or server mode): add when Transformers
  throughput becomes the measured problem.
- Hybrid `force_backend_text`: revisit if born-digital text fidelity
  regresses in verification and the probe shows DocLang support.
- Deleting `engines/extract_docx.py` / `extract_pptx.py`: standalone
  scripts, no cost to the running app.
- Docker packaging: the project has no Docker setup today.

## Risks

- Born-digital fidelity: the VLM reads page images, so PDF text layer
  extraction errors get replaced by model reading errors (accents,
  hallucinated words). Verification step 2 measures this on real files
  before merge.
- Speed on large PDFs: autoregressive generation per page replaces
  parallel stage models. Chunking and worker isolation stay; measured
  pages/sec lands in the PR.
- Download size and first-run time for the 2B weights on the GPU path.
