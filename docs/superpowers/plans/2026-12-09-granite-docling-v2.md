# Granite Docling V2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the modular Docling pipeline (layout + OCR + TableFormer + formula enrichment) with the Granite Docling V2 VLM pipeline for PDF and image inputs, with model size following the resolved device.

**Architecture:** One builder (`build_vlm_options`) constructs `VlmPipelineOptions` with an explicit v2 preset and a fail-closed repo-id guard. All three converter call sites (GUI parser, batch pool workers, DOCX-flow OCR route) consume it. Downstream stages (page chunking, figure crops, markdown repairs, formula fallback, Samsung recursion) stay untouched.

**Tech Stack:** Python 3.12, docling 2.x (newest carrying `granite_docling_v2_*` presets), transformers >= 5.23.0, torch cu128 (unchanged), PyQt6 (unchanged), unittest suite via `run_tests.ps1`.

**Spec:** `docs/superpowers/specs/2026-12-09-granite-docling-v2-design.md`

## Global Constraints

- CUDA resolves preset `granite_docling_v2_2b` (repo `ibm-granite/granite-docling-v2-2b`); CPU resolves `granite_docling_v2_500m` (repo `ibm-granite/granite-docling-v2-500m`). Config key `vlm_model` overrides; empty string means device selection.
- The builder never uses the SDK default preset (`granite_docling` 258M v1). Resolved `model_spec.default_repo_id` must match the expected v2 repo or the builder raises `ValueError` before any conversion.
- Engine pinned to Transformers (`TransformersVlmEngineOptions`). No MLX, no vLLM in this plan.
- `force_backend_text` stays off (pure VLM).
- `formula_enrichment` config key and the settings-panel checkbox are deleted. Batch CLI flags `--formula` and `--ocr` are deleted with their resolvers in `batch.py`.
- Chunked conversion over 20 pages, figure extraction/injection, `clean_markdown` repairs, negation restore, formula fallback, Samsung recursion, simulation fallback: behavior unchanged.
- transformers floor is 5.23.0. docling floor is the first 2.x release carrying both v2 presets; Task 1 probe proves the floor before any code task starts.
- Commits: `tipo(escopo): resultado no imperativo`, lowercase (project convention). Branch `feat/granite-docling-v2` already exists with the spec commit.

---

## File Structure

- `engines/parser.py`: `build_pipeline_options` replaced by `build_vlm_options` + `vlm_model_label` + `_warn_if_partial`; `parse_document` wiring, chunk size source, empty-text warning wording.
- `config_schema.py`: `DEFAULT_CONFIG` loses `formula_enrichment`, gains `vlm_model`.
- `settings_panel.py`: formula checkbox, its signal wiring and flow-visibility lines removed; OCR hint label reworded to VLM.
- `batch.py`: `_resolve_formula_flag`, `_resolve_ocr_flag`, `FORMULA_AUTO`, `OCR_AUTO`, CLI `--formula`/`--ocr` flags and overrides entries deleted; `_pool_worker.get_converter` rebuilt on `build_vlm_options`; `file_cfg` construction simplified.
- `pipeline.py`: stops importing the deleted resolvers; `file_cfg` matches batch.
- `engines/to_docx.py`: `convert_with_docling` builds VLM options for PDF and IMAGE, pipeline class `VlmPipeline`.
- `requirements.txt`: pin lines for docling family and transformers updated to installed versions.
- `tests/test_vlm_wiring.py` (new): builder preset/guard/engine tests, panel-without-formula tests.
- `tests/test_formula_wiring.py`: deleted in Task 2 (coverage moves to `test_vlm_wiring.py`).
- `tests/test_parser.py`: docling mocks updated for the VLM builder surface.
- `tests/test_batch.py`: pool worker test patched to the new builder; extra cfg keys removed.
- `tests/test_to_docx_integration.py`: `CFG` cleaned.
- `tests/test_vlm_integration.py` (new, `RUN_SLOW=1` gated): markdown conversion and picture probes on the fixture PDF.
- Docs: `README.md`, `GEMINI.md`, `docs/ARCHITECTURE.md`, `docs/BATCH-API.md`, brain-repo `CEREBRO/document-extractor.md`.

---

### Task 1: Dependency upgrade and preset probe

**Files:**
- Modify: `requirements.txt:16-20` (docling pins), `requirements.txt:94` (transformers pin)

**Interfaces:**
- Produces: installed docling with both v2 presets, transformers >= 5.23.0, verified API attribute names that Tasks 2-5 code against: `VlmConvertOptions.from_preset(name, engine_options=...)`, `options.model_spec.default_repo_id`, `options.model_spec.extra_generation_config`, `VlmPipelineOptions(vlm_options=, accelerator_options=, generate_page_images=)`, `TransformersVlmEngineOptions` import path, `VlmPipeline` import path.

- [ ] **Step 1: Upgrade the environment**

Run: `pip install -U docling "transformers>=5.23.0"`
Expected: install succeeds, torch cu128 lines untouched by the resolver where possible.

- [ ] **Step 2: Probe presets and repo ids**

Run:
```python
python -c "from docling.datamodel.pipeline_options import VlmConvertOptions; [print(p, VlmConvertOptions.from_preset(p).model_spec.default_repo_id) for p in ('granite_docling_v2_500m','granite_docling_v2_2b')]"
```
Expected:
```
granite_docling_v2_500m ibm-granite/granite-docling-v2-500m
granite_docling_v2_2b ibm-granite/granite-docling-v2-2b
```
If the command raises KeyError, the installed docling is below the preset floor: run `pip install -U docling` again and repeat. Record the installed docling version from the probe output of step 3 in the commit message body.

- [ ] **Step 3: Probe option fields and import paths**

Run:
```python
python -c "from docling.datamodel.pipeline_options import VlmPipelineOptions; print(sorted(VlmPipelineOptions.model_fields))"
python -c "from docling.datamodel.vlm_engine_options import TransformersVlmEngineOptions; from docling.pipeline.vlm_pipeline import VlmPipeline; print('imports ok')"
python -c "import importlib.metadata as m; [print(p, m.version(p)) for p in ('docling','docling-core','docling-ibm-models','docling-parse','docling-slim','transformers')]"
```
Expected: `accelerator_options` and `generate_page_images` present in fields; `imports ok` printed; version list printed. If any name differs, stop and update the code blocks in Tasks 2-5 to the actual API before proceeding. Do not guess.

- [ ] **Step 4: Check the environment and update pins**

Run: `pip check`
Expected: `No broken requirements found.`

Edit `requirements.txt` pin lines for `docling`, `docling-core`, `docling-ibm-models`, `docling-parse`, `docling-slim` (lines 16-20) and `transformers` (line 94) to the step 3 versions. Leave every other line untouched.

- [ ] **Step 5: Run the suite (deps only, behavior unchanged)**

Run: `.\run_tests.ps1`
Expected: exit 0. The new docling must not break the current modular code during this task.

- [ ] **Step 6: Commit**

```bash
git add requirements.txt
git commit -m "deps(docling): bump docling e transformers para granite docling v2" -m "docling <versao do probe>, transformers >=5.23.0. Presets granite_docling_v2_500m/2b verificados."
```

---

### Task 2: VLM options builder, schema key, panel cleanup

**Files:**
- Create: `tests/test_vlm_wiring.py`
- Delete: `tests/test_formula_wiring.py`
- Modify: `engines/parser.py:367-420` (builder replacement), `config_schema.py:117-125`, `settings_panel.py:158-163,165-166,183,194,205,213`

**Interfaces:**
- Consumes: verified API names from Task 1.
- Produces: `build_vlm_options(config, resolved_device) -> VlmPipelineOptions`; `vlm_model_label(opts) -> str` returning the repo id; module constants `VLM_PRESETS = {"cuda": "granite_docling_v2_2b", "cpu": "granite_docling_v2_500m"}` and `VLM_REPOS = {"granite_docling_v2_2b": "ibm-granite/granite-docling-v2-2b", "granite_docling_v2_500m": "ibm-granite/granite-docling-v2-500m"}`. `DEFAULT_CONFIG["vlm_model"] == ""`, no `formula_enrichment` key anywhere.

- [ ] **Step 1: Write the failing builder tests**

Create `tests/test_vlm_wiring.py` with fakes installed per-test via `patch.dict(sys.modules, ...)` (the builder imports docling inside the function, so per-test fakes are effective and restore cleanly; `tests/test_parser.py` swaps docling mocks at import time, so this file must not rely on real docling being importable):

```python
"""Granite Docling V2 wiring: preset por device, guarda de repo, engine pinado."""

import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

REPO_BY_PRESET = {
    "granite_docling_v2_2b": "ibm-granite/granite-docling-v2-2b",
    "granite_docling_v2_500m": "ibm-granite/granite-docling-v2-500m",
    "granite_docling": "ibm-granite/granite-docling-258M",
}


class FakeSpec:
    def __init__(self, repo_id):
        self.default_repo_id = repo_id
        self.extra_generation_config = {}


class FakeVlmConvertOptions:
    @classmethod
    def from_preset(cls, preset, engine_options=None):
        inst = cls()
        inst.model_spec = FakeSpec(REPO_BY_PRESET[preset])
        inst.engine_options = engine_options
        return inst


class FakeAcceleratorOptions:
    def __init__(self, device=None, num_threads=None):
        self.device = device
        self.num_threads = num_threads


class FakeVlmPipelineOptions:
    def __init__(self, vlm_options=None, accelerator_options=None,
                 generate_page_images=False):
        self.vlm_options = vlm_options
        self.accelerator_options = accelerator_options
        self.generate_page_images = generate_page_images


def _fake_docling_modules():
    acc = types.ModuleType("docling.datamodel.accelerator_options")
    acc.AcceleratorDevice = types.SimpleNamespace(CUDA="cuda", CPU="cpu")
    acc.AcceleratorOptions = FakeAcceleratorOptions
    po = types.ModuleType("docling.datamodel.pipeline_options")
    po.VlmConvertOptions = FakeVlmConvertOptions
    po.VlmPipelineOptions = FakeVlmPipelineOptions
    eo = types.ModuleType("docling.datamodel.vlm_engine_options")
    eo.TransformersVlmEngineOptions = object
    return {
        "docling.datamodel.accelerator_options": acc,
        "docling.datamodel.pipeline_options": po,
        "docling.datamodel.vlm_engine_options": eo,
    }


class TestBuildVlmOptions(unittest.TestCase):
    def _build(self, config, device):
        from engines.parser import build_vlm_options
        with patch.dict(sys.modules, _fake_docling_modules()):
            return build_vlm_options(config, device)

    def test_cuda_picks_2b_repo(self):
        from engines.parser import vlm_model_label
        opts = self._build({}, "cuda")
        self.assertEqual(vlm_model_label(opts),
                         "ibm-granite/granite-docling-v2-2b")

    def test_cpu_picks_500m_repo(self):
        from engines.parser import vlm_model_label
        opts = self._build({}, "cpu")
        self.assertEqual(vlm_model_label(opts),
                         "ibm-granite/granite-docling-v2-500m")

    def test_config_override_wins_over_device(self):
        from engines.parser import vlm_model_label
        opts = self._build({"vlm_model": "granite_docling_v2_500m"}, "cuda")
        self.assertEqual(vlm_model_label(opts),
                         "ibm-granite/granite-docling-v2-500m")

    def test_non_v2_preset_fails_closed(self):
        with self.assertRaises(ValueError):
            self._build({"vlm_model": "granite_docling"}, "cuda")

    def test_threads_and_device_reach_the_accelerator(self):
        opts = self._build({"num_threads": 3}, "cpu")
        self.assertEqual(opts.accelerator_options.num_threads, 3)
        self.assertEqual(opts.accelerator_options.device, "cpu")

    def test_page_images_generated_for_figure_crops(self):
        opts = self._build({}, "cuda")
        self.assertTrue(opts.generate_page_images)

    def test_500m_gets_density_router(self):
        opts = self._build({}, "cpu")
        extra = opts.vlm_options.model_spec.extra_generation_config
        self.assertEqual(extra.get("extra_processor_kwargs"),
                         {"fine_route": "auto"})


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `python -m unittest tests.test_vlm_wiring -v`
Expected: FAIL with `ImportError: cannot import name 'build_vlm_options'`.

- [ ] **Step 3: Replace the builder in `engines/parser.py`**

Delete `build_pipeline_options` (lines 367-420, docstring included) and insert:

```python
VLM_PRESETS = {
    "cuda": "granite_docling_v2_2b",
    "cpu": "granite_docling_v2_500m",
}
VLM_REPOS = {
    "granite_docling_v2_2b": "ibm-granite/granite-docling-v2-2b",
    "granite_docling_v2_500m": "ibm-granite/granite-docling-v2-500m",
}


def vlm_model_label(opts):
    """Repo id do modelo VLM resolvido: prova no log de qual modelo rodou."""
    return opts.vlm_options.model_spec.default_repo_id


def build_vlm_options(config, resolved_device):
    """Monta as opcoes do pipeline VLM (Granite Docling V2) a partir do config.

    Preset explicito sempre: o default do SDK continua o granite_docling
    258M (v1), e rodar o modelo errado em silencio e o erro que esta
    funcao existe para impedir. Repo divergente levanta antes de qualquer
    conversao. Tamanho segue o device resolvido; `vlm_model` no config
    vence os dois.
    """
    silence_third_party_noise()
    from docling.datamodel.accelerator_options import (
        AcceleratorDevice, AcceleratorOptions,
    )
    from docling.datamodel.pipeline_options import (
        VlmConvertOptions, VlmPipelineOptions,
    )
    from docling.datamodel.vlm_engine_options import (
        TransformersVlmEngineOptions,
    )
    from config_schema import DEFAULT_CONFIG as _SCHEMA

    config = config or {}
    preset = (config.get("vlm_model")
              or VLM_PRESETS.get(resolved_device, "granite_docling_v2_500m"))
    vlm_options = VlmConvertOptions.from_preset(
        preset, engine_options=TransformersVlmEngineOptions())
    expected_repo = VLM_REPOS.get(preset)
    repo_id = vlm_options.model_spec.default_repo_id
    if expected_repo is None or repo_id != expected_repo:
        raise ValueError(
            f"Preset VLM {preset!r} resolveu para {repo_id!r}, esperado "
            f"{expected_repo!r}. Recusado: so Granite Docling V2 roda aqui.")
    if preset == "granite_docling_v2_500m":
        # roteador de densidade do proprio modelo: pagina densa vai pro
        # caminho fino, pagina comum fica no grosso (mais rapido)
        vlm_options.model_spec.extra_generation_config[
            "extra_processor_kwargs"] = {"fine_route": "auto"}
    acc_device = (AcceleratorDevice.CUDA if resolved_device == "cuda"
                  else AcceleratorDevice.CPU)
    return VlmPipelineOptions(
        vlm_options=vlm_options,
        accelerator_options=AcceleratorOptions(
            device=acc_device,
            num_threads=int(config.get("num_threads",
                                       _SCHEMA["num_threads"]))),
        generate_page_images=True,
    )
```

Note: `parse_document`, `batch.py` and `to_docx.py` still call the deleted `build_pipeline_options` after this step. The suite stays red until Tasks 3-5 land; run only `tests.test_vlm_wiring` in this task. (Tasks 3-5 follow in the same PR sequence; do not merge between tasks.)

- [ ] **Step 4: Schema key**

In `config_schema.py` `DEFAULT_CONFIG`, replace the `formula_enrichment` entry and its comment (lines 122-124) with:

```python
    # preset VLM vazio = o device decide (cuda: 2B, cpu: 500M).
    "vlm_model": "",
```

- [ ] **Step 5: Panel cleanup**

In `settings_panel.py`:
- Delete lines 158-163 (comment, `chk_formula` creation, tooltip, layout add).
- Line 165: change label text to `"Device e Threads valem para o motor VLM."` (variable name `lbl_ocr_hint` stays).
- Delete line 183 (`self.chk_formula.setChecked(...)`).
- Delete line 194 (`self.chk_formula.toggled.connect(...)`).
- Delete line 205 (`"formula_enrichment": ...` entry in `_collect_config`).
- Delete line 213 (`self.chk_formula.setVisible(not is_docx)` in `set_flow`).
- Remove `QCheckBox` from the imports if no other widget uses it (grep first: `grep -n QCheckBox settings_panel.py`).

Append panel tests to `tests/test_vlm_wiring.py` (reusing the offscreen Qt + temp CONFIG_PATH pattern from the deleted `test_formula_wiring.py`):

```python
class TestPanelHasNoFormulaToggle(unittest.TestCase):
    """O toggle de formula morre com o pipeline modular: o VLM sempre
    decodifica formulas, nao ha o que desligar."""

    def setUp(self):
        import os, shutil, tempfile
        from unittest.mock import patch
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])

        tmp = tempfile.mkdtemp(prefix="de_panel_")
        self.addCleanup(shutil.rmtree, tmp, True)
        import config_schema, engines.parser as parser
        for target in (patch.object(config_schema, "CONFIG_PATH",
                                    os.path.join(tmp, "config.json")),
                       patch.object(parser, "CONFIG_PATH",
                                    os.path.join(tmp, "config.json"))):
            target.start()
            self.addCleanup(target.stop)

        from settings_panel import SettingsPanel
        self.panel = SettingsPanel()

    def test_panel_has_no_formula_checkbox(self):
        self.assertFalse(hasattr(self.panel, "chk_formula"))

    def test_collected_config_has_no_formula_key(self):
        self.assertNotIn("formula_enrichment",
                         self.panel._collect_config())
```

- [ ] **Step 6: Delete the old wiring test file**

Run: `git rm tests/test_formula_wiring.py` (coverage moved to `test_vlm_wiring.py` in steps 1 and 5).

- [ ] **Step 7: Run the new tests**

Run: `$env:QT_QPA_PLATFORM="offscreen"; python -m unittest tests.test_vlm_wiring -v`
Expected: all tests PASS (builder tests against fakes, panel tests against real Qt offscreen).

- [ ] **Step 8: Commit**

```bash
git add engines/parser.py config_schema.py settings_panel.py tests/test_vlm_wiring.py tests/test_formula_wiring.py
git commit -m "feat(parser): builder VLM com guarda de repo do granite docling v2"
```
(`git rm` in step 6 already staged the deletion; the `git add` on the deleted path is harmless.)

---

### Task 3: Parser wiring (parse_document on VlmPipeline)

**Files:**
- Modify: `engines/parser.py` (imports inside `parse_document`, converter construction ~line 562-577, chunk-size read ~line 598, empty-text warning ~lines 665-673), `tests/test_parser.py:18-46` (mocks)

**Interfaces:**
- Consumes: `build_vlm_options`, `vlm_model_label` from Task 2.
- Produces: `_warn_if_partial(result, emit, warnings_list)` helper in `engines/parser.py`; `parse_document` builds `DocumentConverter` with `PdfFormatOption(pipeline_cls=VlmPipeline, pipeline_options=opts)` and emits one `{"type": "log", "level": "info", "message": "Modelo VLM: <repo>"}` event per conversion when it builds the converter itself.

- [ ] **Step 1: Update the docling mocks in `tests/test_parser.py`**

Replace the mock block (lines 18-46) classes and `sys.modules` assignments with VLM counterparts. `MockPdfPipelineOptions` is deleted. New classes:

```python
class MockVlmConvertOptions:
    REPOS = {
        "granite_docling_v2_2b": "ibm-granite/granite-docling-v2-2b",
        "granite_docling_v2_500m": "ibm-granite/granite-docling-v2-500m",
    }

    @classmethod
    def from_preset(cls, preset, engine_options=None):
        inst = cls()
        inst.model_spec = type("Spec", (), {
            "default_repo_id": cls.REPOS[preset],
            "extra_generation_config": {},
        })()
        return inst


class MockVlmPipelineOptions:
    def __init__(self, vlm_options=None, accelerator_options=None,
                 generate_page_images=False):
        self.vlm_options = vlm_options
        self.accelerator_options = accelerator_options
        self.generate_page_images = generate_page_images
```

And the module assignments become:

```python
sys.modules['docling.datamodel.pipeline_options'].VlmConvertOptions = MockVlmConvertOptions
sys.modules['docling.datamodel.pipeline_options'].VlmPipelineOptions = MockVlmPipelineOptions
sys.modules['docling.datamodel.vlm_engine_options'] = MagicMock()
sys.modules['docling.datamodel.vlm_engine_options'].TransformersVlmEngineOptions = object
sys.modules['docling.pipeline'] = MagicMock()
sys.modules['docling.pipeline.vlm_pipeline'] = MagicMock()
sys.modules['docling.pipeline.vlm_pipeline'].VlmPipeline = object
```

`MockPdfFormatOption` gains the `pipeline_cls` kwarg:

```python
class MockPdfFormatOption:
    def __init__(self, pipeline_options=None, pipeline_cls=None):
        self.pipeline_options = pipeline_options
        self.pipeline_cls = pipeline_cls
```

- [ ] **Step 2: Run parser tests to see the current failure**

Run: `python -m unittest tests.test_parser -v`
Expected: FAIL/ERROR in tests that reach converter construction (`build_pipeline_options` no longer exists).

- [ ] **Step 3: Rewire `parse_document`**

In the try block imports (currently lines 529-532), add the VlmPipeline import:

```python
        from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.base_models import InputFormat
        from docling.pipeline.vlm_pipeline import VlmPipeline
```

Replace the options/converter construction (currently lines 562-577):

```python
        pipeline_opts = build_vlm_options(config, resolved_device)
        emit(type="log", level="info",
             message=f"Modelo VLM: {vlm_model_label(pipeline_opts)}")
        if converter is None:
            converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(
                        pipeline_cls=VlmPipeline,
                        pipeline_options=pipeline_opts)
                }
            )
```

(The `AcceleratorDevice`/`AcceleratorOptions`/`PdfPipelineOptions` imports in that block become unused; delete those two import lines.)

Chunk size: replace `chunk_size = getattr(pipeline_opts, "_extra_chunk_size", 20)` with:

```python
                chunk_size = int(config.get("chunk_size", 20))
```

Partial-success warning: add this helper above `build_vlm_options` and call it after every `converter.convert(...)` result assignment in the PDF branch (chunked and single-shot):

```python
def _warn_if_partial(result, emit, warnings_list):
    """Pagina que estourou o limite de tokens sai parcial no pipeline VLM:
    o documento volta, mas o fim da pagina pode faltar. Aviso com o status
    real, nunca silencio."""
    status = getattr(result, "status", None)
    if status is not None and "partial" in str(status).lower():
        message = f"Conversao parcial (status {status}): alguma pagina pode estar truncada."
        warnings_list.append(message)
        emit(type="log", level="warn", message=message)
```

Call sites: after `chunk_res = converter.convert(file_path, page_range=(start, end))` add `_warn_if_partial(chunk_res, emit, warnings_list)`; after `result = converter.convert(file_path)` in the single-shot branch add `_warn_if_partial(result, emit, warnings_list)`.

Empty-text warning: replace the current message text (lines 669-672) with:

```python
            warnings_list.append(
                "A conversao nao produziu nenhum texto: o modelo VLM nao "
                "leu conteudo destas paginas.")
```

- [ ] **Step 4: Run parser tests**

Run: `python -m unittest tests.test_parser -v`
Expected: PASS (mock converter returns documents without `status`; `_warn_if_partial` no-ops).

- [ ] **Step 5: Add a partial-status unit test**

Append to `tests/test_parser.py` (inside `TestParserIntegration` or a new class using the same mocks; the mock converter needs a `status` attribute, set it on the returned object):

```python
    def test_partial_status_becomes_a_warning(self):
        # converter mock devolve status parcial: o aviso carrega o status
        # real e a conversao continua com sucesso
        import engines.parser as parser_module
        seen = []
        parser_module._warn_if_partial(
            type("R", (), {"status": "ConversionStatus.PARTIAL_SUCCESS"})(),
            lambda **event: seen.append(event), [])
        self.assertEqual(seen[0]["level"], "warn")
        self.assertIn("PARTIAL_SUCCESS", seen[0]["message"])
```

Run: `python -m unittest tests.test_parser -v` Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add engines/parser.py tests/test_parser.py
git commit -m "feat(parser): parse_document roda no pipeline VLM do granite docling v2"
```

---

### Task 4: Batch pool and CLI flag removal

**Files:**
- Modify: `batch.py:32-33` (constants), `batch.py:162-181` (resolvers), `batch.py:323-331` (file_cfg), `batch.py:361-419` (pool worker), `batch.py` `--formula`/`--ocr` CLI args and overrides (lines ~593-613), `pipeline.py:9,86-92`, `tests/test_batch.py:602-632`, `tests/test_pipeline.py:101`

**Interfaces:**
- Consumes: `build_vlm_options`, `vlm_model_label` from Task 2.
- Produces: `_pool_worker.get_converter(file_cfg) -> DocumentConverter` (single-argument signature; cache keyed by resolved repo id); no module-level `_resolve_formula_flag`, `_resolve_ocr_flag`, `FORMULA_AUTO`, `OCR_AUTO` in `batch.py`.

- [ ] **Step 1: Update the pool worker test first**

In `tests/test_batch.py` `test_pool_worker_converts_a_docx_flow_task`:
- cfg line becomes `cfg = dict(load_config(), flow="docx", docx_target=target)`
- patch target becomes `patch("engines.parser.build_vlm_options", return_value=MagicMock())`
- fake modules dict gains the vlm modules the new `get_converter` imports:

```python
        fake_docling = {"docling.datamodel.base_models": MagicMock(),
                        "docling.document_converter": MagicMock(),
                        "docling.pipeline.vlm_pipeline": MagicMock()}
```

Run: `python -m unittest tests.test_batch.TestDocxFlow.test_pool_worker_converts_a_docx_flow_task -v`
Expected: FAIL (pool still calls `build_pipeline_options` / old `get_converter` signature).

- [ ] **Step 2: Delete resolvers and constants in `batch.py`**

Delete lines 32-33 (`FORMULA_AUTO`, `OCR_AUTO`) and lines 162-181 (`_resolve_formula_flag`, `_resolve_ocr_flag` with docstrings). Before deleting, run `grep -rn "_resolve_formula_flag\|_resolve_ocr_flag\|FORMULA_AUTO\|OCR_AUTO" --include="*.py" .` and confirm the only callers are `batch.py` itself and `pipeline.py` (step 5 handles pipeline).

- [ ] **Step 3: Remove CLI flags and overrides**

Delete the `--formula` argument block and the `--ocr` argument block in `main()` (the `--ocr` block is lines 593-598; `--formula` sits directly above it). In the overrides dict (lines 607-613), delete the `"formula_enrichment"` and `"ocr"` entries. Keep `"device"` and `"num_threads"`.

Check for other flag references: `grep -rn '\-\-formula\|\-\-ocr' tests/ docs/BATCH-API.md CLI.md`; update docs in Task 7 and fix any test that passes the flags.

- [ ] **Step 4: Simplify `file_cfg` construction**

Replace lines 323-331 with:

```python
        if flow == FLOW_DOCX:
            file_cfg = dict(cfg, flow=flow, docx_target=target)
        else:
            file_cfg = dict(cfg, flow=flow, md_path=destination)
```

- [ ] **Step 5: Rebuild `_pool_worker.get_converter`**

Replace the docstring lines about "ate 4 DocumentConverter (combinacao formula/ocr)" and the `get_converter` definition (lines 361-394 region) with:

```python
def _pool_worker(task_queue, result_queue, worker_id):
    """Processo persistente: consome (path, index, destination, file_cfg) da
    fila ate receber None (pilula de veneno). Mantem um DocumentConverter
    VLM vivo entre arquivos, o que elimina o cold-start de ~10s por
    arquivo medido no benchmark."""
    import queue as _queue_mod

    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import (
        DocumentConverter, ImageFormatOption, PdfFormatOption,
    )
    from docling.pipeline.vlm_pipeline import VlmPipeline

    from engines.parser import (
        build_vlm_options, get_hardware_status, parse_document, vlm_model_label,
    )

    hw = get_hardware_status(use_cache=True)
    resolved_device = "cuda" if hw["cuda_available"] else "cpu"

    converters = {}

    def get_converter(file_cfg):
        opts = build_vlm_options(file_cfg, resolved_device)
        key = vlm_model_label(opts)
        if key not in converters:
            converters[key] = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(
                        pipeline_cls=VlmPipeline, pipeline_options=opts),
                    InputFormat.IMAGE: ImageFormatOption(
                        pipeline_cls=VlmPipeline, pipeline_options=opts)})
            # de novo depois da construcao: e so agora que transformers/torch
            # terminam de importar de verdade, e o import completo costuma
            # resetar o nivel de log da lib
            from engines.parser import silence_third_party_noise
            silence_third_party_noise()
            result_queue.put({"type": "log", "level": "info",
                              "message": f"Modelo VLM: {key}",
                              "worker": worker_id})
        return converters[key]
```

And the call site (was line 412) becomes `conv = get_converter(file_cfg)`. Delete the stale comment above it about the OCR converter being built for the layout route; replace with nothing (the layout route ignores the converter, cost is once per worker).

- [ ] **Step 6: Update `pipeline.py`**

- Line 9: `from batch import _pool_worker` (drop the resolver imports).
- Lines 86-92 replaced by:

```python
        file_cfg = dict(cfg, flow=flow)
```

- [ ] **Step 7: Update `tests/test_pipeline.py`**

Line 101 cfg dict: remove `"formula_enrichment": False` entry.

- [ ] **Step 8: Run batch and pipeline tests**

Run: `python -m unittest tests.test_batch tests.test_pipeline -v`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add batch.py pipeline.py tests/test_batch.py tests/test_pipeline.py
git commit -m "feat(batch): pool VLM unico por worker e fim das flags --formula/--ocr"
```

---

### Task 5: DOCX-flow OCR route on VLM

**Files:**
- Modify: `engines/to_docx.py:155-198`, `tests/test_to_docx_integration.py:23`

**Interfaces:**
- Consumes: `build_vlm_options`, `vlm_model_label` from Task 2.
- Produces: `convert_with_docling(src, cfg, emit, converter=None)` unchanged signature; PDF and IMAGE format options both `pipeline_cls=VlmPipeline`; chunk size from `cfg["chunk_size"]` default 20.

- [ ] **Step 1: Clean the slow-test CFG**

In `tests/test_to_docx_integration.py` line 23, replace `CFG = {"formula_enrichment": False}` with `CFG = {}`.

- [ ] **Step 2: Rewire `convert_with_docling`**

Replace the imports and options block (lines 162-180) with:

```python
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import (
        DocumentConverter, ImageFormatOption, PdfFormatOption,
    )
    from docling.pipeline.vlm_pipeline import VlmPipeline

    from config_schema import detect_kind
    from engines.parser import (
        build_vlm_options, get_hardware_status, silence_third_party_noise,
        vlm_model_label,
    )

    cuda = get_hardware_status(use_cache=True)["cuda_available"]
    device = "cuda" if cuda and cfg.get("device", "auto") != "cpu" else "cpu"
    opts = build_vlm_options(cfg, device)
    emit(type="log", level="info",
         message=f"Modelo VLM: {vlm_model_label(opts)}")
    if converter is None:
        converter = DocumentConverter(format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline, pipeline_options=opts),
            InputFormat.IMAGE: ImageFormatOption(
                pipeline_cls=VlmPipeline, pipeline_options=opts),
        })
```

Replace the chunk-size read (line 184) `chunk = int(getattr(opts, "_extra_chunk_size", MAX_PAGES_WHOLE))` with:

```python
        chunk = int(cfg.get("chunk_size", MAX_PAGES_WHOLE))
```

- [ ] **Step 3: Run unit tests touching to_docx**

Run: `python -m unittest tests.test_to_docx -v`
Expected: PASS (`append_docling` unit tests use real `docling_core` documents and do not touch the builder).

- [ ] **Step 4: Commit**

```bash
git add engines/to_docx.py tests/test_to_docx_integration.py
git commit -m "feat(docx): rota OCR do fluxo docx roda no granite docling v2"
```

---

### Task 6: Slow integration tests and probes

**Files:**
- Create: `tests/test_vlm_integration.py`

**Interfaces:**
- Consumes: `parse_document` (Task 3), `convert_with_docling` (Task 5), fixture `tests/Present Perfect x Present Perfect Continuous.pdf` (2 pages, text-only).
- Produces: probe evidence for spec items 1-5 recorded in the test run output.

- [ ] **Step 1: Write the slow tests**

```python
"""Integracao do pipeline VLM com modelo real. Lenta (baixa os pesos do
Granite Docling V2 na primeira vez). So roda com RUN_SLOW=1:

    $env:RUN_SLOW="1"; python -m unittest tests.test_vlm_integration -v

Probes do spec (2026-12-09): pictures com pil_image, placeholder de
imagem no markdown, pagina parcial sem quebra.
"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

SAMPLE_PDF = os.path.join(os.path.dirname(__file__),
                          "Present Perfect x Present Perfect Continuous.pdf")


@unittest.skipUnless(os.environ.get("RUN_SLOW") == "1", "lenta: defina RUN_SLOW=1")
class TestVlmMarkdownIntegration(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_vlm_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_pdf_to_markdown_text(self):
        from engines.parser import parse_document

        result = parse_document(SAMPLE_PDF, config_override={
            "device": "auto", "md_path": self.dir})
        self.assertTrue(result["success"], result.get("error"))
        self.assertIn("present perfect", result["text"].lower())
        self.assertIn("choose the correct", result["text"].lower())

    def test_pictures_carry_images_when_present(self):
        # probe 1 do spec: figura do DoclingDocument precisa de pil_image
        # para o recorte em disco; o fixture pode nao ter figura, entao a
        # assercao e condicional ao documento ter pictures
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.pipeline.vlm_pipeline import VlmPipeline
        from engines.parser import build_vlm_options, get_hardware_status

        cuda = get_hardware_status(use_cache=True)["cuda_available"]
        device = "cuda" if cuda else "cpu"
        converter = DocumentConverter(format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline,
                pipeline_options=build_vlm_options({}, device))})
        doc = converter.convert(SAMPLE_PDF).document
        for pic in doc.pictures:
            self.assertIsNotNone(pic.image.pil_image)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run slow tests**

Run: `$env:RUN_SLOW="1"; python -m unittest tests.test_vlm_integration tests.test_to_docx_integration -v`
Expected: PASS on GPU. First run downloads the 2B weights (about 5GB); the log must show `Modelo VLM: ibm-granite/granite-docling-v2-2b`. Paste the output into the PR description (Task 8).

Failure handling per probe:
- Probe 1 fails (picture without `pil_image`): figure crops silently vanish in `extract_figures`. Stop, record the doc shape (print `[(type(p.image), getattr(p.image, "pil_image", None)) for p in doc.pictures]`), and fix `extract_figures` or the options (`generate_page_images`) before proceeding. This is a spec-probe deviation: note it in the PR.
- Probe 2 (placeholder): after the markdown test, check the output text for a leftover `<!-- image -->`. Run: `python -c` snippet converting the fixture and printing whether the placeholder survives `inject_figures` when pictures exist. Leftover placeholder with pictures present = deviation, same handling.
- Probe 3 (IMAGE format): covered by `test_ocr_png_roundtrip` in `test_to_docx_integration`.
- Probe 5 (page_range): covered by chunked conversion in Task 8 verification on a >20-page file.

- [ ] **Step 3: Commit**

```bash
git add tests/test_vlm_integration.py
git commit -m "test(vlm): integracao lenta do pipeline granite docling v2"
```

---

### Task 7: Docs

**Files:**
- Modify: `README.md:21,44,82`, `GEMINI.md:20`, `docs/ARCHITECTURE.md:41-50,65-70,102,160`, `docs/BATCH-API.md` (flag references), `CLI.md` (flag references if present)

- [ ] **Step 1: README**

- Line 21: replace the OCR engine bullet text `OCR (Docling, scans and images)` with `VLM (Granite Docling V2, scans and images)`.
- Line 44: extend the Docling requirement line with the transformers floor: `Docling 2.x com presets granite_docling_v2 (pip install docling "transformers>=5.23.0")`.
- Line 82 (`num_threads` row): change description from `Docling pipeline thread count` to `Motor VLM: threads do accelerator no device CPU`.

- [ ] **Step 2: GEMINI.md stack line**

Line 20: replace `IBM Docling Engine (v2.95.0, docling-core, docling-ibm-models, docling-parse)` with the installed versions from Task 1 step 3 and the engine name `Granite Docling V2 (VLM pipeline)`.

- [ ] **Step 3: ARCHITECTURE.md**

Update the tree annotations (lines 41-50) and motor descriptions (lines 65-70, 160): modular stages (layout/TableFormer/EasyOCR/formula enrichment) become one VLM stage; `convert_with_docling()` comment becomes `VLM Granite Docling V2, blocos de 20 paginas`; line 160 rationale becomes `equations come from the VLM as LaTeX inside DocLang`.

- [ ] **Step 4: BATCH-API.md and CLI.md**

Remove `--formula` and `--ocr` flag documentation and any `formula_enrichment`/`ocr` config key references. Note the breaking change in the BATCH-API changelog area if one exists; otherwise add one line under the flags section: `Flags --formula/--ocr removidas: o pipeline VLM decodifica formulas e le scans por padrao.`

- [ ] **Step 5: Brain-repo CEREBRO entry**

From `D:\Programação` (brain repo, work happens on its `main` per repo rules): update `CEREBRO/document-extractor.md` Tech Stack line to name Granite Docling V2 and remove the docling-first wording. Commit: `docs(Document-Extractor): registra granite docling v2 no cerebro`.

- [ ] **Step 6: Commit (project repo)**

```bash
git add README.md GEMINI.md docs/ARCHITECTURE.md docs/BATCH-API.md CLI.md
git commit -m "docs: atualiza stack e contrato para o pipeline VLM"
```

---

### Task 8: Full verification and draft PR

**Files:** none (verification only)

- [ ] **Step 1: Full suite**

Run: `.\run_tests.ps1`
Expected: exit 0, zero failures. Paste the tail (test count) into the PR body.

- [ ] **Step 2: Slow suite**

Run: `$env:RUN_SLOW="1"; python -m unittest tests.test_vlm_integration tests.test_to_docx_integration -v`
Expected: PASS with `Modelo VLM: ibm-granite/granite-docling-v2-2b` visible in output.

- [ ] **Step 3: Grep for leftovers**

Run: `grep -rn "build_pipeline_options\|formula_enrichment\|PdfPipelineOptions\|do_formula_enrichment" --include="*.py" .` (exclude `.worktrees/`)
Expected: no hits outside `docs/` history files and the spec/plan documents.

- [ ] **Step 4: Real-file batch conversion**

Ask Eduardo for the paths (one born-digital math PDF, one scanned PDF, one >20-page PDF). Then:

Run: `python -m batch "<math.pdf>" "<scanned.pdf>" --out <tmpdir> --progress-file <tmpdir>/progress.ndjson`
Run: `python audit_markdown.py <tmpdir>`
Expected: exit 0 conversions; audit output pasted in the PR. `acento-solto` and `latex-nao-decodificada` counts get compared against the pre-VLM baseline if one exists from earlier audits; installed-without-baseline counts get reported as-is.

- [ ] **Step 5: GUI smoke**

Run: `python main.py`
Checklist: settings panel has no formula checkbox; device/threads controls present; queue converts the fixture PDF; log shows `Modelo VLM: ibm-granite/granite-docling-v2-2b`; markdown output opens with figures linked when present.

- [ ] **Step 6: Push and open draft PR**

Run:
```bash
git push -u origin feat/granite-docling-v2
gh pr create --draft --base master --title "feat: substitui pipeline modular pelo Granite Docling V2" --fill
```
PR body must contain: spec link, Task 6 probe outputs, Task 8 step 1-5 evidence, pages/sec measured on the >20-page file, and the breaking-change note for `--formula`/`--ocr`. Link the PR in chat with the tool available in the harness.

---

## Self-Review

**Spec coverage:** dependencies (Task 1); builder with explicit preset, repo guard, log line, device mapping, fine_route (Task 2); parser wiring, chunking intact, partial warning, empty-text reword (Task 3); pool collapse, CLI flag removal (Task 4, spec section "Config and GUI" plus BATCH-API contract); DOCX OCR route (Task 5); probes 1-3 and 5 (Task 6, Task 8 step 4), probe 4 via unchanged formula-fallback unit tests staying green in Task 8 step 1; config/GUI cleanup (Task 2); docs (Task 7); verification and PR (Task 8). Skipped items from the spec (vLLM, hybrid, Docker, standalone extract scripts) have no task, by design.

**Placeholder scan:** clean; every code step carries concrete code; the one contingency (Task 1 API mismatch) names the exact probe commands and the stop rule.

**Type consistency:** `build_vlm_options(config, resolved_device)`, `vlm_model_label(opts)`, `VLM_PRESETS`, `VLM_REPOS`, `_warn_if_partial(result, emit, warnings_list)`, `get_converter(file_cfg)` used identically across Tasks 2-6. Known mid-sequence red window: after Task 2 the suite is red until Tasks 3-5 land; the plan states this in Task 2 step 3 and forbids merging between tasks.
