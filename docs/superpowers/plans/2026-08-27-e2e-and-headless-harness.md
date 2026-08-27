# E2E Flow & Headless Test Harness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **CONCLUIDO em 27-08-2026.** 126 testes verdes.

**Goal:** Fechar a divida de teste do painel de configuracao, padronizar a execucao headless da suite e cobrir o fluxo ponta a ponta que nenhuma task individual consegue cobrir sozinha.

**Architecture:** A antiga "Fase 7: Testing & Validation" do GSD nao sobrevive inteira (D-6 da spec): num fluxo TDD cada task ja nasce com o proprio teste, entao uma fase de testes no fim seria redundante. Sobram tres coisas legitimas — a divida deixada pelo painel de configuracao (escrito antes do TDD), o arnes que faz a suite rodar sem display, e a verificacao de que as pecas ligadas entre si produzem arquivo em disco.

**Tech Stack:** Python 3.12, PyQt6 6.11, unittest

**Spec:** `docs/superpowers/specs/2026-08-27-desktop-transition-design.md`

## Global Constraints

- A suite roda sem display: `QT_QPA_PLATFORM=offscreen`.
- Nenhum teste sobe Docling/PyTorch de verdade — modelo pesado sempre mockado.
- Nenhum teste escreve fora de um diretorio temporario.
- Uma unica `QApplication` por processo de teste; instanciar a segunda aborta o processo.

---

### Task 1: Cobrir o `SettingsPanel` (divida da Fase 4)

**Files:**
- Create: `tests/test_settings_panel.py`

**Interfaces:**
- Consumes: `settings_panel.SettingsPanel`, `load_merged_config`, `_is_writable_dir`

O painel foi verificado por script manual e nunca ganhou teste. Estes sao os
tres comportamentos que, se quebrarem, quebram calados: o no-op de startup, o
round-trip das 7 chaves e o fail-closed da validacao de pasta.

- [x] **Step 1: Escrever os testes que falham**

```python
# tests/test_settings_panel.py
import json
import os
import unittest
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

import engines.parser as parser
from settings_panel import SettingsPanel, load_merged_config, _is_writable_dir

_app = QApplication.instance() or QApplication([])


class TestWritableDir(unittest.TestCase):
    def test_existing_dir_is_writable(self):
        self.assertTrue(_is_writable_dir("."))

    def test_missing_dir_is_not_writable(self):
        self.assertFalse(_is_writable_dir("./nao_existe_mesmo"))

    def test_protected_dir_is_rejected_fast(self):
        import time
        start = time.time()
        result = _is_writable_dir(r"C:\Windows\System32\config")
        self.assertFalse(result)
        # tempfile levava >30s aqui; a sonda de tentativa unica e instantanea
        self.assertLess(time.time() - start, 1.0)

    def test_probe_file_is_cleaned_up(self):
        _is_writable_dir(".")
        self.assertFalse(os.path.exists(".document_extractor_write_test"))


class TestSettingsPanelConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.join(os.environ["TEMP"], "de_test_config.json")
        with open(self.tmp, "w") as f:
            json.dump({"device": "gpu", "md_path": "C:/x"}, f)
        self.patcher = patch.object(parser, "CONFIG_PATH", self.tmp)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if os.path.exists(self.tmp):
            os.remove(self.tmp)

    def test_merge_fills_missing_keys_without_overwriting(self):
        cfg = load_merged_config()
        self.assertEqual(cfg["device"], "gpu")
        self.assertEqual(cfg["ocr_language"], "por")
        self.assertEqual(len(cfg), 7)

    def test_startup_does_not_rewrite_the_file(self):
        before = os.path.getmtime(self.tmp)
        SettingsPanel()
        self.assertEqual(os.path.getmtime(self.tmp), before)

    def test_changing_a_widget_persists_immediately(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(json.load(open(self.tmp))["device"], "cpu")

    def test_round_trip_restores_every_key(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        panel.spin_threads.setValue(3)
        panel.chk_ocr.setChecked(True)
        panel.ocr_language.setText("eng")

        restored = SettingsPanel()
        self.assertEqual(restored.device_group.checkedId(), 1)
        self.assertEqual(restored.spin_threads.value(), 3)
        self.assertTrue(restored.chk_ocr.isChecked())
        self.assertEqual(restored.ocr_language.text(), "eng")

    def test_unrelated_keys_survive_a_save(self):
        panel = SettingsPanel()
        panel.rb_cpu.click()
        self.assertEqual(json.load(open(self.tmp))["md_path"], "C:/x")


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar e ver o estado real**

Run: `python -m unittest tests.test_settings_panel -v`
Expected: passam — o codigo ja existe e esta correto. Estes testes travam o
comportamento contra regressao; nao ha implementacao nova nesta task.

Se algum falhar, o bug e no `settings_panel.py` e o teste acabou de pagar por si.

- [x] **Step 3: Provar que os testes conseguem falhar**

Quebrar de proposito: mover `self._connect_signals()` para **antes** de
`self._apply_config(...)` em `SettingsPanel.__init__`.

Run: `python -m unittest tests.test_settings_panel -v`
Expected: `test_startup_does_not_rewrite_the_file` FALHA.

Reverter a quebra. Um teste que nunca foi visto falhando nao e evidencia.

- [x] **Step 4: Commit**

```bash
git add tests/test_settings_panel.py
git commit -m "test(settings): cover startup no-op, round-trip and write validation"
```

---

### Task 2: Arnes headless da suite

**Files:**
- Create: `tests/__init__.py` (ja existe — modificar), `run_tests.ps1`
- Modify: `docs/TESTING.md`

**Interfaces:**
- Produces: entrada unica de execucao da suite, sem display

Hoje cada arquivo de teste seta `QT_QPA_PLATFORM` por conta propria com
`setdefault`. Funciona, mas depende de todo arquivo futuro lembrar. Centralizar
no `tests/__init__.py` faz valer para quem chegar depois.

- [x] **Step 1: Escrever o teste que falha**

```python
# tests/test_harness.py
import os
import unittest


class TestHarness(unittest.TestCase):
    def test_qt_runs_offscreen(self):
        self.assertEqual(os.environ.get("QT_QPA_PLATFORM"), "offscreen")
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_harness -v`
Expected: FAIL — `None != 'offscreen'` quando o arquivo roda sozinho

- [x] **Step 3: Implementar**

```python
# tests/__init__.py
import os

# Toda a suite roda sem display. Definido aqui para que qualquer arquivo de
# teste novo herde, em vez de depender de lembrar do setdefault local.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
```

```powershell
# run_tests.ps1
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
exit $LASTEXITCODE
```

Sem acento nem em-dash no `.ps1`: `powershell.exe` nao-interativo corrompe
esses bytes e quebra o parser com erro que nao tem relacao com a logica.

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_harness -v`
Expected: OK

- [x] **Step 5: Rodar a suite inteira pela entrada nova**

Run: `powershell -File .\run_tests.ps1`
Expected: tudo verde, exit code 0

- [x] **Step 6: Commit**

```bash
git add tests/__init__.py tests/test_harness.py run_tests.ps1 docs/TESTING.md
git commit -m "test: centralize headless Qt harness and add run_tests entry point"
```

---

### Task 3: Fluxo ponta a ponta com worker falso

**Files:**
- Create: `tests/test_e2e_flow.py`

**Interfaces:**
- Consumes: `MainWindow`, `ExtractionRunner`

O que nenhuma task anterior cobre: drop → fila → processo → eventos → console →
progresso → resultado, tudo ligado. O Docling nao entra; o que se prova e que
as pecas se encaixam.

- [x] **Step 1: Escrever o teste que falha**

```python
# tests/test_e2e_flow.py
import unittest
from multiprocessing import Queue
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication

from main import MainWindow

_app = QApplication.instance() or QApplication([])


class TestEndToEndFlow(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()

    def test_full_event_sequence_updates_the_ui(self):
        q = Queue()
        q.put({"type": "log", "level": "info", "message": "Iniciando a.pdf"})
        q.put({"type": "progress", "current": 20, "total": 40})
        q.put({"type": "log", "level": "warn", "message": "Caiu para CPU"})
        q.put({"type": "result", "success": True, "text": "# doc"})

        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        self.window.runner._queue = q
        self.window.runner._drain()

        text = self.window.log_console.toPlainText()
        self.assertIn("Iniciando a.pdf", text)
        self.assertIn("Caiu para CPU", text)
        self.assertEqual(self.window.progress_bar.value(), 50)
        self.assertIn("concluida", text)

    def test_worker_failure_surfaces_the_real_message(self):
        q = Queue()
        q.put({"type": "result", "success": False,
               "error": "Worker crashed: std::bad_alloc"})
        self.window.runner._queue = q
        self.window.runner._drain()
        self.assertIn("std::bad_alloc", self.window.log_console.toPlainText())

    def test_queue_row_reaches_done_after_a_successful_result(self):
        self.window.queue_table.add_files(["C:/docs/a.pdf"])
        q = Queue()
        q.put({"type": "result", "success": True, "text": "# doc"})
        self.window.runner._queue = q
        self.window.runner._drain()
        self.assertEqual(self.window.queue_table.item(0, 1).text(), "Done")


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Rodar e ver falhar**

Run: `python -m unittest tests.test_e2e_flow -v`
Expected: `test_queue_row_reaches_done_after_a_successful_result` FALHA —
`_on_finished` escreve no console mas nunca atualiza o status da linha

- [x] **Step 3: Implementar o elo que falta**

Em `MainWindow._on_finished`, marcar a linha correspondente:

```python
    def _on_finished(self, result):
        level = "info" if result.get("success") else "error"
        message = ("Extracao concluida" if result.get("success")
                   else result.get("error", "Falhou"))
        self.log_console.append_event(
            {"type": "log", "level": level, "message": message})
        if self._current_row is not None:
            self.queue_table.set_status(
                self._current_row, "Done" if result.get("success") else "Failed")
            self._current_row = None
```

`self._current_row` e inicializado como `None` no `__init__` e setado por quem
dispara a extracao de cada linha.

- [x] **Step 4: Rodar e ver passar**

Run: `python -m unittest tests.test_e2e_flow -v`
Expected: 3 tests, OK

- [x] **Step 5: Rodar a suite inteira**

Run: `powershell -File .\run_tests.ps1`
Expected: tudo verde

- [x] **Step 6: Verificacao manual com documento real**

Run: `python main.py`, arrastar um PDF de verdade com mais de 20 paginas
Expected: linha vira "Done", `.md` aparece no `md_path`, figuras recortadas
aparecem em `[img_path]/[nome]_extracted/`, janela responsiva o tempo todo

- [x] **Step 7: Commit**

```bash
git add main.py tests/test_e2e_flow.py
git commit -m "test(e2e): cover the full drop-to-result flow and finish the row status"
```

---

## Verification Criteria

1. `powershell -File .\run_tests.ps1` verde, sem display, exit code 0.
2. Cada teste de seguranca/comportamento desta suite ja foi visto **falhando** ao quebrar o codigo de proposito.
3. Nenhum teste sobe Docling ou PyTorch de verdade.
4. Fluxo manual com PDF real produz `.md` e figuras em disco.

## Must Haves

1. Divida do `SettingsPanel` fechada com teste de regressao. (TEST-04)
2. Execucao headless padronizada, herdada por arquivo de teste futuro.
3. Fluxo ponta a ponta coberto com worker falso.
4. Status da linha da fila chega a "Done"/"Failed" — elo que so o teste e2e pega.

---

## Desvios da execucao

**1. Task 1 passou de primeira.** Os testes do `SettingsPanel` nao precisaram
de implementacao nenhuma — o codigo da Fase 4 ja estava correto. O valor da
task foi travar o comportamento contra regressao, nao consertar bug.

**2. Task 3 nao precisou do "elo que falta".** O plano previa que
`test_queue_row_reaches_done` falharia e que `_on_finished` teria de aprender
a marcar a linha. A Fase 5 ja tinha feito isso na sua Task 7 (a que fechou a
lacuna do gatilho). A task virou so guarda.

**3. `docs/TESTING.md` estava mais desatualizado que o previsto.** Dizia "14
tests" e listava como planejado para a Fase 7 exatamente o que ja tinha sido
entregue. Reescrito com todos os arquivos de teste e com a tabela de quebras
deliberadas.

## Evidencia — os testes foram vistos falhando

Suite verde e o piso. Cada guarda foi provada quebrando o codigo de proposito:

| Quebra | Falhas |
|---|---|
| `_connect_signals()` acima de `_apply_config()` | `test_startup_does_not_rewrite_the_file` |
| `os.access` no lugar da sonda de escrita | `test_protected_dir_is_rejected_fast` |
| Remover a chamada de `_save_markdown` | 2 testes de e2e |
| Falha interrompendo o lote | 1 teste de e2e |
| Gravar markdown tambem em falha | 2 testes de e2e |

## Pendente

- **O caminho real do Docling continua sem teste automatizado.** Verificado a
  mao contra um PDF de 8 paginas (21s em CUDA, 5 figuras). Nenhum teste sobe
  modelo de verdade, por design.
- **Parsing em chunks (PDF > 20 paginas) nunca foi exercitado**, nem a mao nem
  na suite. E o ramo onde vivem os `emit(progress)` por chunk e a limpeza de
  cache CUDA.
