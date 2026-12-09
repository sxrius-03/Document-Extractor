# Batch API & Real Configuration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prepare the tool for massive use: an API/CLI an agent can drive to dispatch batches without a GUI, and make the panel settings actually control extraction.

**Architecture:** `batch.py` at the root exposes `convert_batch(paths, ...) -> list[dict]` and a CLI `python -m batch` that prints JSON, the same stack as the GUI (`parser_worker` in an isolated process), without Qt. The OCR keys stop being decorative: `engines/utils.py` and `engines/extract_pdf.py` now read `config.json` instead of module constants. The `img_path` selector leaves the UI: images always land in a subfolder inside `md_path`.

**Tech Stack:** Python 3.12, PyQt6 6.11, pytesseract, unittest

**Spec:** `docs/superpowers/specs/2026-08-27-desktop-transition-design.md`

## What this plan fixes (findings, not assumptions)

1. **The OCR settings do nothing.** `ocr_enabled`, `tesseract_path` and
   `ocr_language` are written to `config.json` and read by **nobody**. The
   path is hardcoded in `engines/utils.py:19` and the language in
   `OCR_LANG = "por"` (`utils.py:22`). Checking "Enable OCR" today is decorative.
2. **Hardcoded environment value.** `TESSERACT_CMD = r"C:\Program Files\..."`
   violates the ecosystem rule. It moves to config with autodetection.
3. **Two sources of truth for threads.** `parser.py:340` assumes `4` when the
   key is missing; `DEFAULT_CONFIG` says `1`. Eduardo's hardware has 8 physical
   cores and the config is at `1`, that is, running on one eighth of the CPU.
4. **`img_path` is a selector that should not exist.** By Eduardo's decision,
   images always go to a subfolder inside `md_path`.

## Global Constraints

- No hardcoded environment value: the Tesseract path comes from config or
  autodetection, never from a constant in the code.
- The batch API **does not import PyQt6**. A headless agent cannot depend on Qt.
- Extraction stays in an isolated `multiprocessing.Process`, also in CLI mode.
- Failure of one file in the batch does not interrupt the others.
- No test actually loads Docling/PyTorch.
- The suite starts from 126 green tests; none may break.

---

### Task 1: Single source of truth for configuration

**Files:**
- Create: `config_schema.py`
- Modify: `settings_panel.py`, `engines/parser.py`
- Test: `tests/test_config_schema.py`

**Interfaces:**
- Produces: `DEFAULT_CONFIG`, `load_config()`, `save_config(cfg)`, `resolve_tesseract()`, `resolve_ocr_languages()`, `image_dir_for(md_dir)`

Today the schema lives in `settings_panel.py`, which imports Qt. The CLI cannot
depend on that, so the schema moves to a Qt-free module that both use.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_config_schema.py
import os, tempfile, unittest
from unittest.mock import patch
import config_schema
from config_schema import (
    DEFAULT_CONFIG, image_dir_for, resolve_ocr_languages, resolve_tesseract,
)


class TestSchema(unittest.TestCase):
    def test_threads_default_matches_physical_cores(self):
        self.assertEqual(DEFAULT_CONFIG["num_threads"], config_schema.default_threads())

    def test_default_threads_never_exceeds_logical_cpus(self):
        self.assertLessEqual(config_schema.default_threads(), os.cpu_count())

    def test_default_threads_is_at_least_one(self):
        self.assertGreaterEqual(config_schema.default_threads(), 1)


class TestTesseract(unittest.TestCase):
    def test_configured_path_wins_when_it_exists(self):
        with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as f:
            fake = f.name
        self.addCleanup(os.remove, fake)
        self.assertEqual(resolve_tesseract({"tesseract_path": fake}), fake)

    def test_falls_back_to_autodetect_when_configured_path_is_gone(self):
        with patch.object(config_schema, "_autodetect_tesseract",
                          return_value="C:/found/tesseract.exe"):
            found = resolve_tesseract({"tesseract_path": "C:/nao/existe.exe"})
        self.assertEqual(found, "C:/found/tesseract.exe")

    def test_returns_none_when_nothing_is_found(self):
        with patch.object(config_schema, "_autodetect_tesseract", return_value=None):
            self.assertIsNone(resolve_tesseract({"tesseract_path": ""}))


class TestOcrLanguages(unittest.TestCase):
    def test_auto_joins_every_installed_language(self):
        with patch.object(config_schema, "installed_languages",
                          return_value=["eng", "osd", "por"]):
            self.assertEqual(resolve_ocr_languages({"ocr_language": "auto"}), "por+eng")

    def test_auto_puts_portuguese_first(self):
        with patch.object(config_schema, "installed_languages",
                          return_value=["eng", "por"]):
            self.assertTrue(resolve_ocr_languages({"ocr_language": "auto"}).startswith("por"))

    def test_osd_is_never_an_ocr_language(self):
        with patch.object(config_schema, "installed_languages",
                          return_value=["osd", "eng"]):
            self.assertNotIn("osd", resolve_ocr_languages({"ocr_language": "auto"}))

    def test_explicit_language_is_respected(self):
        self.assertEqual(resolve_ocr_languages({"ocr_language": "eng"}), "eng")

    def test_auto_with_nothing_installed_falls_back_to_por(self):
        with patch.object(config_schema, "installed_languages", return_value=[]):
            self.assertEqual(resolve_ocr_languages({"ocr_language": "auto"}), "por")


class TestImageDir(unittest.TestCase):
    def test_images_live_in_a_subfolder_of_the_markdown_dir(self):
        self.assertEqual(image_dir_for("C:/out"), os.path.join("C:/out", "imagens"))
```

- [ ] **Step 2: Run and watch it fail**

Run: `python -m unittest tests.test_config_schema -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'config_schema'`

- [ ] **Step 3: Implement**

```python
# config_schema.py
"""Configuration schema and resolution. No Qt: the batch CLI uses this module.

No hardcoded environment value: the Tesseract path comes from config or
autodetection, never from a constant in the code.
"""
import json
import os
import shutil

IMAGE_SUBDIR = "imagens"

_TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.join(os.path.expanduser("~"), "AppData", "Local", "Tesseract-OCR",
                 "tesseract.exe"),
]


def default_threads():
    """Physical cores, not logical: above that is SMT, which under inference
    load usually yields little and sometimes gets in the way."""
    logical = os.cpu_count() or 2
    return max(1, logical // 2)


DEFAULT_CONFIG = {
    "device": "auto",
    "md_path": "",
    "num_threads": default_threads(),
    "ocr_enabled": False,
    "tesseract_path": "",
    "ocr_language": "auto",
}

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            stored = json.load(f)
    except (OSError, ValueError):
        stored = {}
    return {**DEFAULT_CONFIG, **stored}


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        return True
    except OSError:
        return False


def _autodetect_tesseract():
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _TESSERACT_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return None


def resolve_tesseract(cfg):
    """The configured path wins as long as it still exists. A saved path that
    vanished (Tesseract uninstalled) falls back to autodetection instead of
    breaking."""
    configured = (cfg or {}).get("tesseract_path") or ""
    if configured and os.path.isfile(configured):
        return configured
    return _autodetect_tesseract()


def installed_languages():
    """Reads the installed .traineddata files."""
    exe = _autodetect_tesseract()
    roots = [os.path.join(os.path.expanduser("~"), ".tessdata")]
    if exe:
        roots.append(os.path.join(os.path.dirname(exe), "tessdata"))
    seen = []
    for root in roots:
        try:
            entries = os.listdir(root)
        except OSError:
            continue
        for name in entries:
            if name.endswith(".traineddata"):
                lang = name[: -len(".traineddata")]
                if lang not in seen:
                    seen.append(lang)
    return seen


def resolve_ocr_languages(cfg):
    """"auto" does not exist in Tesseract: what exists is passing several
    languages in a single pass and letting the engine decide per word. We build
    that list from what is installed, with Portuguese first."""
    configured = (cfg or {}).get("ocr_language", "auto").strip() or "auto"
    if configured != "auto":
        return configured
    langs = [l for l in installed_languages() if l != "osd"]
    if not langs:
        return "por"
    langs.sort(key=lambda l: (l != "por", l != "eng", l))
    return "+".join(langs)


def image_dir_for(md_dir):
    """Images always land in a subfolder of the Markdown destination."""
    return os.path.join(md_dir, IMAGE_SUBDIR)
```

- [ ] **Step 4: Run and watch it pass**

Run: `python -m unittest tests.test_config_schema -v`
Expected: 13 tests, OK

- [ ] **Step 5: Repoint `settings_panel.py` and `engines/parser.py` to the schema**

`settings_panel.DEFAULT_CONFIG` and `load_merged_config` now delegate to
`config_schema`, keeping the names existing tests use.
`parser.py:340` now reads `config_schema.DEFAULT_CONFIG["num_threads"]` instead
of the literal `4`.

- [ ] **Step 6: Run the whole suite**

Run: `powershell -File .\run_tests.ps1`
Expected: the previous 126 stay green

- [ ] **Step 7: Commit**

---

### Task 2: Wire the OCR settings into extraction

**Files:**
- Modify: `engines/utils.py`, `engines/extract_pdf.py`
- Test: `tests/test_ocr_wiring.py`

**Interfaces:**
- Consumes: `config_schema.resolve_tesseract`, `resolve_ocr_languages`
- Produces: `engines.utils.configure_ocr(cfg) -> bool`

The point of the plan: today the panel writes and nobody reads.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ocr_wiring.py
import unittest
from unittest.mock import patch
import engines.utils as utils


class TestOcrWiring(unittest.TestCase):
    def test_configure_ocr_uses_the_configured_path(self):
        with patch("config_schema.resolve_tesseract", return_value="C:/t/tesseract.exe"):
            utils.configure_ocr({"ocr_enabled": True})
        self.assertEqual(utils.tesseract_cmd(), "C:/t/tesseract.exe")

    def test_ocr_disabled_reports_unavailable(self):
        self.assertFalse(utils.configure_ocr({"ocr_enabled": False}))

    def test_missing_tesseract_reports_unavailable_instead_of_crashing(self):
        with patch("config_schema.resolve_tesseract", return_value=None):
            self.assertFalse(utils.configure_ocr({"ocr_enabled": True}))

    def test_language_comes_from_the_config(self):
        with patch("config_schema.resolve_tesseract", return_value="C:/t/tesseract.exe"), \
             patch("config_schema.resolve_ocr_languages", return_value="por+eng"):
            utils.configure_ocr({"ocr_enabled": True})
        self.assertEqual(utils.ocr_language(), "por+eng")

    def test_no_hardcoded_tesseract_path_remains(self):
        import inspect
        source = inspect.getsource(utils)
        self.assertNotIn(r"C:\Program Files\Tesseract-OCR", source)
```

- [ ] **Step 2: Run and watch it fail**

Expected: FAIL: `configure_ocr` does not exist, and the last test flags the
hardcoded path still present.

- [ ] **Step 3: Implement**

Replace the `TESSERACT_CMD` and `OCR_LANG` constants with module state
fed by `configure_ocr(cfg)`, with `tesseract_cmd()` and `ocr_language()`
as readers. Every `pytesseract.image_to_string(..., lang=OCR_LANG)` call
now uses `ocr_language()`. `parse_document` calls `configure_ocr(config)`
once, at the start, and emits `log/warn` when OCR was on but
Tesseract was not found: silence here is what makes the user think
OCR ran.

- [ ] **Step 4: Run and watch it pass**

- [ ] **Step 5: Prove that the test catches regression**

Put the literal `C:\Program Files\Tesseract-OCR\tesseract.exe` back into the module.
Expected: `test_no_hardcoded_tesseract_path_remains` FAILS.

- [ ] **Step 6: Commit**

---

### Task 3: Images in a Markdown subfolder, selector removed

**Files:**
- Modify: `engines/parser.py`, `settings_panel.py`, `config_schema.py`
- Test: `tests/test_settings_panel.py`, `tests/test_config_schema.py`

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_settings_panel.py
def test_image_path_selector_is_gone(self):
    panel = SettingsPanel()
    self.assertFalse(hasattr(panel, "img_path_display"))
    self.assertFalse(hasattr(panel, "btn_img_path"))

def test_saved_config_has_no_img_path_key(self):
    panel = SettingsPanel()
    panel.rb_cpu.click()
    self.assertNotIn("img_path", self._saved())
```

- [ ] **Step 2: Run and watch it fail**

- [ ] **Step 3: Implement**

Remove the two widgets from the Paths group, drop `img_path` from the schema, and make
`parse_document` derive the destination with `image_dir_for(md_dir)`. An old config
that still has `img_path` is simply ignored: the merge does not propagate a key
outside the schema.

- [ ] **Step 4: Run and watch it pass; check the window with a screenshot**

- [ ] **Step 5: Commit**

---

### Task 4: Batch API and CLI for the agent

**Files:**
- Create: `batch.py`
- Test: `tests/test_batch.py`

**Interfaces:**
- Produces: `convert_batch(paths, md_dir=None, on_event=None) -> list[dict]`,
  `main(argv) -> int`

No Qt: a headless agent cannot depend on PyQt6 being installed or on a display.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_batch.py
import io, json, os, shutil, tempfile, unittest
from unittest.mock import patch
import batch


class TestConvertBatch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_batch_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_does_not_import_qt(self):
        import inspect
        self.assertNotIn("PyQt6", inspect.getsource(batch))

    def test_writes_one_markdown_per_input(self):
        with patch.object(batch, "_run_one",
                          side_effect=lambda p, **k: {"success": True, "text": "# " + os.path.basename(p)}):
            results = batch.convert_batch(["a.pdf", "b.pdf"], md_dir=self.dir)
        self.assertEqual(len(results), 2)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.md", "b.md"])

    def test_a_failure_does_not_stop_the_batch(self):
        def flaky(path, **k):
            if "b" in path:
                return {"success": False, "error": "boom"}
            return {"success": True, "text": "# ok"}
        with patch.object(batch, "_run_one", side_effect=flaky):
            results = batch.convert_batch(["a.pdf", "b.pdf", "c.pdf"], md_dir=self.dir)
        self.assertEqual([r["success"] for r in results], [True, False, True])
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.md", "c.md"])

    def test_result_carries_the_output_path(self):
        with patch.object(batch, "_run_one",
                          return_value={"success": True, "text": "# t"}):
            results = batch.convert_batch(["a.pdf"], md_dir=self.dir)
        self.assertEqual(results[0]["output"], os.path.join(self.dir, "a.md"))

    def test_failed_result_keeps_the_real_error(self):
        with patch.object(batch, "_run_one",
                          return_value={"success": False, "error": "std::bad_alloc"}):
            results = batch.convert_batch(["a.pdf"], md_dir=self.dir)
        self.assertIn("bad_alloc", results[0]["error"])
        self.assertIsNone(results[0]["output"])

    def test_unsupported_extension_is_rejected_without_running(self):
        with patch.object(batch, "_run_one") as run:
            results = batch.convert_batch(["notas.txt"], md_dir=self.dir)
        run.assert_not_called()
        self.assertFalse(results[0]["success"])


class TestCli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_cli_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_json_output_is_machine_readable(self):
        with patch.object(batch, "convert_batch",
                          return_value=[{"input": "a.pdf", "success": True,
                                         "output": "a.md", "error": None}]):
            buf = io.StringIO()
            code = batch.main(["a.pdf", "--out", self.dir, "--json"], stdout=buf)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())[0]["success"], True)

    def test_exit_code_is_nonzero_when_a_file_fails(self):
        with patch.object(batch, "convert_batch",
                          return_value=[{"input": "a.pdf", "success": False,
                                         "output": None, "error": "boom"}]):
            code = batch.main(["a.pdf", "--out", self.dir, "--json"],
                              stdout=io.StringIO())
        self.assertEqual(code, 1)
```

- [ ] **Step 2: Run and watch it fail**

- [ ] **Step 3: Implement**

`_run_one(path, **kwargs)` runs `parser_worker` in a `multiprocessing.Process`
with a queue, draining until the `{"type": "result"}`: the same stack as the GUI, without Qt.
`convert_batch` iterates, writes `<nome>.md` to `md_dir` (default: `md_path` from
config) and returns a list of dicts with `input`, `success`, `output`, `error`.
`main(argv, stdout)` parses with `argparse` (`--out`, `--json`,
`--device`, `--threads`, `--ocr/--no-ocr`, `--lang`), expands globs, and exits with
code 1 if any file failed.

- [ ] **Step 4: Run and watch it pass**

- [ ] **Step 5: Run against a real PDF, end to end**

Run: `python -m batch "caminho\para\artigo.pdf" --out <temp> --json`
Expected: JSON with `success: true` and the `.md` on disk. This is the only step
that actually exercises Docling; without it the API was never proven.

- [ ] **Step 6: Commit**

---

### Task 5: Make configuration readable in the window itself

**Files:**
- Modify: `settings_panel.py`
- Test: `tests/test_settings_panel.py`

Eduardo asked "what would threads be?". If the answer only exists in chat,
the next person (or him three months from now) asks again.

- [x] **Step 1: Write the failing test**

```python
def test_threads_control_explains_itself(self):
    panel = SettingsPanel()
    tip = panel.spin_threads.toolTip().lower()
    self.assertIn("nucleo", tip)

def test_threads_maximum_is_the_logical_cpu_count(self):
    panel = SettingsPanel()
    self.assertEqual(panel.spin_threads.maximum(), os.cpu_count())

def test_ocr_language_offers_auto(self):
    panel = SettingsPanel()
    self.assertIn("auto", [panel.ocr_language.itemText(i).lower()
                           for i in range(panel.ocr_language.count())])

def test_tesseract_path_autofills_when_empty(self):
    panel = SettingsPanel()
    self.assertTrue(panel.tesseract_display.text())
```

- [x] **Step 2: Run and watch it fail**

- [x] **Step 3: Implement**

- ~~tooltip on `spin_threads`~~: waived by Eduardo ("disregard the
  tooltip"). The default is born on the physical cores, and the explanation is in
  `docs/BATCH-API.md`.
- `ocr_language` becomes a `QComboBox` with "Automatico" first and the
  installed languages after it (`installed_languages()`), instead of a free field where
  typing `pt` (which does not exist; the right one is `por`) fails silently.
- `tesseract_display` is born filled with `resolve_tesseract()` when
  config is empty, and the value is persisted: "leave it saved by default".

- [x] **Step 4: Run and watch it pass; screenshot of the window**

- [x] **Step 5: Commit**

---

## Verification Criteria

1. `powershell -File .\run_tests.ps1` green.
2. `python -m batch <pdf> --out <dir> --json` produces `.md` and valid JSON, **with
   no PyQt6 imported** anywhere in the path.
3. Checking/unchecking OCR in the GUI changes the real extraction behavior.
4. No hardcoded Tesseract path remains in the code.
5. The window no longer has an image folder selector.
6. A new `config.json` is born with `num_threads` equal to the physical cores.

## Must Haves

1. An agent drives a batch through Python/CLI without Qt and without a display.
2. OCR configuration stops being decorative.
3. Zero hardcoded environment value.
4. Images derived from `md_path`, with no selector.
5. OCR language automatic from what is installed.
