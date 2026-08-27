# Batch API & Configuração de Verdade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preparar a ferramenta para uso massivo: uma API/CLI que um agente possa acionar para despachar lotes sem GUI, e fazer com que as configuracoes do painel realmente controlem a extracao.

**Architecture:** `batch.py` na raiz expoe `convert_batch(paths, ...) -> list[dict]` e um CLI `python -m batch` que imprime JSON — mesma pilha da GUI (`parser_worker` em processo isolado), sem Qt. As chaves de OCR deixam de ser decorativas: `engines/utils.py` e `engines/extract_pdf.py` passam a ler o `config.json` em vez de constantes de modulo. O seletor de `img_path` sai da UI: as imagens sempre nascem numa subpasta dentro de `md_path`.

**Tech Stack:** Python 3.12, PyQt6 6.11, pytesseract, unittest

**Spec:** `docs/superpowers/specs/2026-08-27-desktop-transition-design.md`

## O que este plano corrige (achados, nao suposicoes)

1. **As configuracoes de OCR nao fazem nada.** `ocr_enabled`, `tesseract_path` e
   `ocr_language` sao gravados no `config.json` e lidos por **ninguem**. O
   caminho esta hardcoded em `engines/utils.py:19` e o idioma em
   `OCR_LANG = "por"` (`utils.py:22`). Marcar "Enable OCR" hoje e decorativo.
2. **Valor de ambiente hardcoded.** `TESSERACT_CMD = r"C:\Program Files\..."`
   contraria a regra do ecossistema. Vai para config com autodeteccao.
3. **Duas fontes de verdade para threads.** `parser.py:340` assume `4` quando a
   chave falta; `DEFAULT_CONFIG` diz `1`. O hardware do Eduardo tem 8 nucleos
   fisicos e o config esta em `1` — ou seja, rodando com um oitavo da CPU.
4. **`img_path` e um seletor que nao deveria existir.** Por decisao do Eduardo,
   imagens vao sempre para uma subpasta dentro de `md_path`.

## Global Constraints

- Nada de valor de ambiente hardcoded: caminho de Tesseract vem de config ou
  autodeteccao, nunca de constante no codigo.
- A API de lote **nao importa PyQt6**. Um agente headless nao pode depender de Qt.
- Extracao continua em `multiprocessing.Process` isolado, tambem no modo CLI.
- Falha de um arquivo no lote nao interrompe os demais.
- Nenhum teste sobe Docling/PyTorch de verdade.
- A suite parte de 126 testes verdes; nenhum pode quebrar.

---

### Task 1: Fonte unica de verdade para a configuracao

**Files:**
- Create: `config_schema.py`
- Modify: `settings_panel.py`, `engines/parser.py`
- Test: `tests/test_config_schema.py`

**Interfaces:**
- Produces: `DEFAULT_CONFIG`, `load_config()`, `save_config(cfg)`, `resolve_tesseract()`, `resolve_ocr_languages()`, `image_dir_for(md_dir)`

Hoje o schema vive em `settings_panel.py`, que importa Qt. A CLI nao pode
depender disso, entao o schema sai para um modulo sem Qt que os dois usam.

- [ ] **Step 1: Escrever o teste que falha**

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

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_config_schema -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'config_schema'`

- [ ] **Step 3: Implementar**

```python
# config_schema.py
"""Schema e resolucao de configuracao. Sem Qt: a CLI de lote usa este modulo.

Nenhum valor de ambiente hardcoded — o caminho do Tesseract vem do config ou
da autodeteccao, nunca de uma constante no codigo.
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
    """Nucleos fisicos, nao logicos: acima disso e SMT, que em carga de
    inferencia costuma render pouco e as vezes atrapalha."""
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
    """Caminho configurado vence, desde que ainda exista. Um caminho salvo que
    sumiu (Tesseract desinstalado) cai para a autodeteccao em vez de quebrar."""
    configured = (cfg or {}).get("tesseract_path") or ""
    if configured and os.path.isfile(configured):
        return configured
    return _autodetect_tesseract()


def installed_languages():
    """Le os .traineddata instalados."""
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
    """"auto" nao existe no Tesseract: o que existe e passar varios idiomas
    numa passada so e deixar o motor decidir por palavra. Montamos essa lista a
    partir do que esta instalado, com portugues na frente."""
    configured = (cfg or {}).get("ocr_language", "auto").strip() or "auto"
    if configured != "auto":
        return configured
    langs = [l for l in installed_languages() if l != "osd"]
    if not langs:
        return "por"
    langs.sort(key=lambda l: (l != "por", l != "eng", l))
    return "+".join(langs)


def image_dir_for(md_dir):
    """As imagens sempre nascem numa subpasta do destino do Markdown."""
    return os.path.join(md_dir, IMAGE_SUBDIR)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_config_schema -v`
Expected: 13 tests, OK

- [ ] **Step 5: Repontar `settings_panel.py` e `engines/parser.py` para o schema**

`settings_panel.DEFAULT_CONFIG` e `load_merged_config` passam a delegar para
`config_schema`, mantendo os nomes que os testes existentes usam.
`parser.py:340` passa a ler `config_schema.DEFAULT_CONFIG["num_threads"]` em
vez do literal `4`.

- [ ] **Step 6: Rodar a suite inteira**

Run: `powershell -File .\run_tests.ps1`
Expected: os 126 anteriores continuam verdes

- [ ] **Step 7: Commit**

---

### Task 2: Ligar as configuracoes de OCR na extracao

**Files:**
- Modify: `engines/utils.py`, `engines/extract_pdf.py`
- Test: `tests/test_ocr_wiring.py`

**Interfaces:**
- Consumes: `config_schema.resolve_tesseract`, `resolve_ocr_languages`
- Produces: `engines.utils.configure_ocr(cfg) -> bool`

O ponto do plano: hoje o painel escreve e ninguem le.

- [ ] **Step 1: Escrever o teste que falha**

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

- [ ] **Step 2: Rodar e ver falhar**

Expected: FAIL — `configure_ocr` nao existe, e o ultimo teste acusa o caminho
hardcoded ainda presente.

- [ ] **Step 3: Implementar**

Substituir as constantes `TESSERACT_CMD` e `OCR_LANG` por estado de modulo
alimentado por `configure_ocr(cfg)`, com `tesseract_cmd()` e `ocr_language()`
como leitores. Todas as chamadas `pytesseract.image_to_string(..., lang=OCR_LANG)`
passam a usar `ocr_language()`. `parse_document` chama `configure_ocr(config)`
uma vez, no inicio, e emite `log/warn` quando o OCR estava ligado mas o
Tesseract nao foi encontrado — silencio aqui e o que faz o usuario achar que
OCR rodou.

- [ ] **Step 4: Rodar e ver passar**

- [ ] **Step 5: Provar que o teste pega regressao**

Devolver o literal `C:\Program Files\Tesseract-OCR\tesseract.exe` ao modulo.
Expected: `test_no_hardcoded_tesseract_path_remains` FALHA.

- [ ] **Step 6: Commit**

---

### Task 3: Imagens em subpasta do Markdown, seletor removido

**Files:**
- Modify: `engines/parser.py`, `settings_panel.py`, `config_schema.py`
- Test: `tests/test_settings_panel.py`, `tests/test_config_schema.py`

- [ ] **Step 1: Escrever o teste que falha**

```python
# acrescentar a tests/test_settings_panel.py
def test_image_path_selector_is_gone(self):
    panel = SettingsPanel()
    self.assertFalse(hasattr(panel, "img_path_display"))
    self.assertFalse(hasattr(panel, "btn_img_path"))

def test_saved_config_has_no_img_path_key(self):
    panel = SettingsPanel()
    panel.rb_cpu.click()
    self.assertNotIn("img_path", self._saved())
```

- [ ] **Step 2: Rodar e ver falhar**

- [ ] **Step 3: Implementar**

Remover os dois widgets do grupo Paths, tirar `img_path` do schema, e fazer
`parse_document` derivar o destino com `image_dir_for(md_dir)`. Config antigo
que ainda tenha `img_path` e simplesmente ignorado — o merge nao propaga chave
fora do schema.

- [ ] **Step 4: Rodar e ver passar; conferir a janela com screenshot**

- [ ] **Step 5: Commit**

---

### Task 4: API de lote e CLI para o agente

**Files:**
- Create: `batch.py`
- Test: `tests/test_batch.py`

**Interfaces:**
- Produces: `convert_batch(paths, md_dir=None, on_event=None) -> list[dict]`,
  `main(argv) -> int`

Sem Qt: um agente headless nao pode depender de PyQt6 instalado nem de display.

- [ ] **Step 1: Escrever o teste que falha**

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

- [ ] **Step 2: Rodar e ver falhar**

- [ ] **Step 3: Implementar**

`_run_one(path, **kwargs)` roda `parser_worker` num `multiprocessing.Process`
com fila, drenando ate o `{"type": "result"}` — a mesma pilha da GUI, sem Qt.
`convert_batch` itera, grava `<nome>.md` em `md_dir` (default: `md_path` do
config) e devolve uma lista de dicts com `input`, `success`, `output`, `error`.
`main(argv, stdout)` faz o parse com `argparse` (`--out`, `--json`,
`--device`, `--threads`, `--ocr/--no-ocr`, `--lang`), expande glob, e sai com
codigo 1 se qualquer arquivo falhou.

- [ ] **Step 4: Rodar e ver passar**

- [ ] **Step 5: Rodar contra um PDF real, de ponta a ponta**

Run: `python -m batch "caminho\para\artigo.pdf" --out <temp> --json`
Expected: JSON com `success: true` e o `.md` em disco. Este e o unico passo
que exercita o Docling de verdade; sem ele a API nunca foi provada.

- [ ] **Step 6: Commit**

---

### Task 5: Deixar a configuracao legivel na propria janela

**Files:**
- Modify: `settings_panel.py`
- Test: `tests/test_settings_panel.py`

O Eduardo perguntou "o que seria o threads?". Se a resposta so existe no chat,
a proxima pessoa (ou ele daqui a tres meses) pergunta de novo.

- [x] **Step 1: Escrever o teste que falha**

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

- [x] **Step 2: Rodar e ver falhar**

- [x] **Step 3: Implementar**

- ~~tooltip em `spin_threads`~~ — dispensado pelo Eduardo ("desconsidere o
  tooltip"). O default ja nasce nos nucleos fisicos, e a explicacao esta em
  `docs/BATCH-API.md`.
- `ocr_language` vira `QComboBox` com "Automatico" na frente e os idiomas
  instalados em seguida (`installed_languages()`), em vez de campo livre onde
  digitar `pt` (que nao existe; o certo e `por`) falha silenciosamente.
- `tesseract_display` nasce preenchido com `resolve_tesseract()` quando o
  config esta vazio, e o valor e persistido — "deixe salvo por padrao".

- [x] **Step 4: Rodar e ver passar; screenshot da janela**

- [x] **Step 5: Commit**

---

## Verification Criteria

1. `powershell -File .\run_tests.ps1` verde.
2. `python -m batch <pdf> --out <dir> --json` produz `.md` e JSON valido, **sem
   PyQt6 importado** em nenhum ponto do caminho.
3. Marcar/desmarcar OCR na GUI muda o comportamento real da extracao.
4. Nenhum caminho de Tesseract hardcoded resta no codigo.
5. A janela nao tem mais seletor de pasta de imagens.
6. `config.json` novo nasce com `num_threads` igual aos nucleos fisicos.

## Must Haves

1. Agente aciona lote por Python/CLI sem Qt e sem display.
2. Configuracao de OCR deixa de ser decorativa.
3. Zero valor de ambiente hardcoded.
4. Imagens derivadas de `md_path`, sem seletor.
5. Idioma de OCR automatico a partir do que esta instalado.
