# Document Extractor — v2.0 Desktop Transition (Design Doc)

**Created:** 2026-08-27 (migrated from GSD `.planning/`)
**Status:** In progress: Phases 3 and 4 delivered, 5 to 7 pending

## What this is

**Local desktop** utility for layout analysis and OCR extraction of documents
(PDF first, also DOCX and PPTX), built on IBM Docling.
It converts documents into high-fidelity Markdown and crops the embedded
figures, using the machine's own CPU or GPU.

> History: until Phase 3 this was a **Flask web** app running on
> `127.0.0.1:5000`. Flask was removed; the "web-based" description that survived
> in the GSD `PROJECT.md` was outdated and died with this migration.

## Core Value

Extract faithful Markdown structure and cropped figures from local documents using
the machine's full computing power (CPU/GPU) **without crashing the application**.

## Technical context

- **Platform:** Windows-first. Native paths, UTF-8/Unicode encoding, Qt windows.
- **Stack:** Python 3.12, PyQt6 6.11, IBM Docling 2.95, PyTorch cu128, pytesseract + EasyOCR.
- **Three-layer concurrency:** Qt main thread (GUI) + monitoring daemon
  thread + `multiprocessing.Process` for the heavy models.
- **Hardware:** the layout/table models consume a lot of VRAM. Out-of-process
  isolation is not an optimization, it is a survival requirement.

## Global constraints

They apply to **every** plan derived from this spec:

- All heavy processing (Docling/PyTorch) runs in an isolated
  `multiprocessing.Process`. Never in the GUI process.
- Never call `join()` or `queue.get(block=True)` on the GUI thread.
- No Qt object crosses the `multiprocessing` boundary: it is not picklable.
- No `pywin32` for dialog/execution/path: use the native Qt API.
- Single entry point: `python main.py`.
- Path resolution supports a frozen binary (`sys.frozen`), for PyInstaller.
- Code in PEP 8, `snake_case`; planning documents in English.
- Dates in `dd-mm-yyyy` and BRL currency with a decimal comma in the UI.

## Target architecture

```
main.py                 window, QSplitter, panel composition
settings_panel.py       left panel: Paths / Processing / OCR + auto-save
engines/parser.py       parse_document, parser_worker, load/save_config
engines/utils.py        figure cropping + OCR shared with the CLI
engines/extract_*.py    per-format extractors (pdf, docx, pptx)
```

Layout: horizontal `QSplitter` 40/60. Left = configuration + file
queue. Right = progress + log console.

## Requirements

IDs preserved from GSD tracking: the "Plan" column replaces the old "Phase".

### Delivered

| ID | Requirement | Plan |
|----|-----------|-------|
| CORE-09 | Remove Flask/routes/templates/static; single desktop entry point | `2026-07-04-web-cleanup-pyqt6-base-setup` |
| GUI-01 | Split-pane `QSplitter` (left config+queue / right progress+logs) | `2026-08-27-split-pane-ui-settings-panel` |
| GUI-03 | Folder selection via `QFileDialog.getExistingDirectory` on the main thread | `2026-08-27-split-pane-ui-settings-panel` |
| GUI-04 | Panel exposes device (CPU/GPU/Auto), threads and OCR (toggle, exe, language) | `2026-08-27-split-pane-ui-settings-panel` |

v1 requirements (CONF-01..03, IMG-01..04, TEST-01..03, CORE-01..08) were
delivered in milestone v1.0 and are closed. CORE-01 (Flask server) was
**invalidated** by CORE-09.

### Pending

| ID | Requirement | Plan |
|----|-----------|-------|
| GUI-02 | Queue in `QTableWidget` with drag-and-drop of `.pdf`/`.docx`/`.pptx` | `2026-08-27-drag-drop-queue-and-pipeline` |
| CORE-10 | Extraction in `multiprocessing.Process` monitored by non-blocking polling | `2026-08-27-drag-drop-queue-and-pipeline` |
| GUI-05 | Real-time log in a read-only `QPlainTextEdit`, colored by level, with scroll-lock | `2026-08-27-drag-drop-queue-and-pipeline` |
| DES-01 | Cohesive QSS guided by the `impeccable` design system | `2026-08-27-design-system-and-styling` |
| TEST-04 | Automated coverage of the PyQt6 GUI (dialogs, drag-and-drop, monitor) | distributed: see "Decision: TDD dissolves the testing phase" |

### Out of scope

| Item | Reason |
|------|--------|
| Markdown/image preview in the UI | Avoids a WebEngine dependency; keeps the app light |
| Typing a path into a text field | Explicit user choice: native selector only |
| Cloud storage | Local utility, privacy-focused |
| Task database | An in-memory dictionary is enough for local execution |
| Flask server / web routes | Replaced by the PyQt6 app |
| Tkinter topmost wrappers | Replaced by `QFileDialog`, native and safe on the main thread |

## Design decisions

### D-1: `QSplitter` 40/60 with explicit size seeding

`setStretchFactor` alone does **not** produce the initial ratio: it governs only
redistribution on resize; the first layout comes from the panels' `sizeHint`
(measured: 54/46). The ratio is seeded with `setSizes([w*0.4, w*0.6])` after the
stretch factors. Both panels are `setCollapsible(False)`.

### D-2: Configuration auto-save, no Save button

Every change signal feeds a single `_save_config()` slot that writes the
full 7-key schema. Connections happen **after** the initial widget
hydration, otherwise startup would rewrite `config.json` by itself.

### D-3: Writable-folder validation by real write, single attempt

`os.access(path, os.W_OK)` returns `True` on Windows for directories whose ACL
denies writing. And `tempfile.TemporaryFile(dir=path)` is worse: it reads the
`PermissionError` as a name collision and retries up to `TMP_MAX` (~10 thousand times),
measured hanging >30s on `C:\Windows\System32\config`, which would freeze the GUI.
The check is a single `os.open(probe, O_CREAT|O_EXCL|O_WRONLY)`.

### D-4: The worker queue protocol must change for GUI-05

**Current state:** `parser_worker(file_path, queue)` calls `parse_document` and
puts **a single result dict** on the queue, at the end. There is no progress or
log streaming.

**Consequence:** GUI-05 ("real-time logs") is not just plugging in a widget: the
worker must emit tagged messages throughout execution:

```python
{"type": "log",      "level": "info|warn|error", "message": str}
{"type": "progress", "current": int, "total": int}
{"type": "result",   "success": bool, ...}   # the dict that already exists today
```

The consumer reads with `queue.get_nowait()` in a `QTimer` and treats `Empty` as
"nothing new", never as an error. `{"type": "result"}` is the only terminator.

### D-5: Polling with `QTimer`, not a blocking `QThread`

The GSD ROADMAP said "QThread polling loop". A ~100ms `QTimer` on the GUI
thread reading `queue.get_nowait()` delivers the same result with no thread at all,
no risk of touching a widget outside the main thread and no blocking `join()`.
Less code, same guarantee. `CORE-10` stays satisfied: the real requirement
is "isolated process + responsive GUI", not "a QThread, necessarily".

### D-6: TDD dissolves the testing phase

GSD had a separate **Phase 7: Testing & Validation** at the end of the queue. In
the superpowers model each task already starts with the failing test, so a testing
phase at the end is either redundant or a confession that the previous ones did not
test. `TEST-04` is now fulfilled inside the plans that create the code.

A legitimate remainder is left that does **not** fit in an individual task: end-to-end
verification of the full flow (drag N files, process, check the
`.md` and the figures on disk) and the headless harness (`QT_QPA_PLATFORM=offscreen`).
That lives in the plan `2026-08-27-e2e-and-headless-harness`.

**Known debt:** `SettingsPanel` (Phase 4) was verified by a manual
script, with no automated test. The e2e/harness plan has the task that closes this.

## Phase history (GSD) → plans

| GSD Phase | superpowers Plan | Status |
|----------|-------------------|--------|
| 1. Config Path Selector & Testing Setup | — (v1.0, pre-migration) | Complete 28-05-2026 |
| 2. Unified Image/Figure Cropping & OCR | — (v1.0, pre-migration) | Complete 28-05-2026 |
| 3. Web Cleanup & PyQt6 Base Setup | `2026-07-04-web-cleanup-pyqt6-base-setup` | Complete 04-07-2026 |
| 4. Split-Pane UI & Settings Panel | `2026-08-27-split-pane-ui-settings-panel` | Complete 27-08-2026 |
| 5. Drag-and-Drop Queue & Pipeline | `2026-08-27-drag-drop-queue-and-pipeline` | Pending |
| 6. Design System & Styling | `2026-08-27-design-system-and-styling` | Pending |
| 7. Testing & Validation | `2026-08-27-e2e-and-headless-harness` (reduced, see D-6) | Pending |

## Known pitfalls

Raised in the 03-07-2026 research and confirmed in execution:

1. **Freezing the Qt event loop.** Any call >50ms on the GUI thread
   starves the loop and Windows marks the window as "(Not responding)". Treacherous
   symptom: the terminal shows progress, the GUI bar stays frozen until the end.
2. **`pywin32` fragility in packaging.** `ImportError: DLL load failed`
   when running outside the IDE. Avoided by using only the native Qt API.
3. **Pickle failure in `multiprocessing`.** `TypeError: cannot pickle
   'PyQt6.QtCore.QObject'`. Cross the boundary only with primitive types.
4. **OOM/`std::bad_alloc` on large PDFs.** Mitigated by parsing in chunks of
   20 pages with GC and CUDA cache clearing between chunks.
5. **Silent `tempfile` retry on Windows.** See D-3.

## References

- `docs/ARCHITECTURE.md`, `docs/CONFIGURATION.md`, `docs/DEVELOPMENT.md`,
  `docs/GETTING-STARTED.md`, `docs/TESTING.md`: user/dev documentation.
- `docs/superpowers/history/`: CONTEXT, SUMMARY and discussion logs of phases
  3 and 4, preserved in the GSD migration.


---

## Samsung Notes (.sdocx / .spd): requirements confirmed 27-08-2026

Investigated by a subagent; format confirmed by Windows registry,
the installed app manifest and magic bytes.

**`.sdocx` is a ZIP container** (`PK`) with:

```
note.note              metadata
pageIdInfo.dat         page UUIDs
<uuid>.page            layers, objects and strokes per page
media/N@pdf_*.pdf      the ORIGINAL PDF, intact
media/N@files_*.jpg    inserted images
```

**`.spd`** is Samsung Notes' editable PDF version (confirmed by
Eduardo). The `.spdf` that appeared in the original request does not exist: there is none
on the machine and the app manifest registers `.spd`.

### Conversion rules

1. **Embedded PDF is the main path.** Present in 49 of 100 real notes.
   Hand it to the existing Docling pipeline that already yields text, tables and
   figure cropping without a new parser.
2. **Typed text boxes are kept.** They live in `.page` as UTF-16LE
   with an int32 character-count prefix.
3. **Pencil strokes are not converted, but they do not vanish.** In their place, at
   the **position where they appear**, the Markdown receives the marker `<parte desenhada>`.
   Eduardo's decision: he needs to know there was something there.
4. Handwriting never goes through OCR.

### Open items

- ~~`parse_document` needs `output_base`~~ **done 27-08-2026**:
  `parse_document(..., output_base=None)` + `_resolve_md_dir()` in
  `engines/parser.py`. The config `md_path` still wins; `output_base` is a
  fallback and only the recursion into the embedded PDF uses it. Verified end to end:
  `python -m batch cs.sdocx --out X` left the figures in `X/imagens/`.
- There are 474 real notes (2.5 GB) already unpacked in
  `...\SamsungNotes_wyx1vj98g3asy\LocalState\wdoc\<uuid>\`, with the same
  ZIP entry layout. A ready test corpus is probably a faster
  batch conversion path than exporting note by note.
- ~~Prototype in `scratchpad/extract_sdocx.py`~~ **replaced 27-08-2026**
  by `engines/samsung_notes.py` (zip slip, zip bomb and missing signature
  guards kept and seen firing) + `tests/test_samsung_notes.py`.
  The position of `<parte desenhada>` is that of the OBJECT inside the `.page`: each object
  starts with an ASCII UUID, and page order comes from `pageIdInfo.dat`, not
  from the file name in the ZIP. Consecutive strokes collapse into a single marker.
- No real `.spd` was exercised: there is none on the machine. The reader treats
  `.spd` as the same ZIP container and fails closed, with a message, if it is not.
