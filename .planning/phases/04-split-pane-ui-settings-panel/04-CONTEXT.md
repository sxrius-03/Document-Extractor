# Phase 4: Split-Pane UI & Settings Panel - Context

**Gathered:** 2026-07-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Build the main `QSplitter` horizontal layout inside `MainWindow`, replacing the Phase 3 placeholder. The left panel hosts a `QScrollArea` containing the full settings panel (paths, processing, OCR) organized into `QGroupBox` sections. The right panel holds a static placeholder label. Native `QFileDialog` folder selectors run on the main thread for `md_path` and `img_path`. Settings auto-save to `config.json` on every widget change signal.

**In scope:** QSplitter layout, settings panel (GUI-01, GUI-03, GUI-04), QFileDialog integration, config load/save.
**Out of scope:** File queue / drag-and-drop (Phase 5), real-time log streaming (Phase 5), QSS styling (Phase 6), tests (Phase 7).

</domain>

<decisions>
## Implementation Decisions

### Splitter Layout
- **D-01:** Fixed 40/60 left/right ratio enforced via `QSplitter.setStretchFactor(0, 2)` / `setStretchFactor(1, 3)` (or equivalent integer pair). No collapse handles (`setCollapsible(i, False)` on both panels).
- **D-02:** No `setMinimumWidth` constraints on either panel — the fixed stretch ratio is sufficient.

### Settings Panel Organization
- **D-03:** Left panel is wrapped in a `QScrollArea` (vertically scrollable). Content widget inside uses a `QVBoxLayout` containing three `QGroupBox` sections in order: **"📁 Paths"**, **"⚙️ Processing"**, **"🔍 OCR"**.
- **D-04:** Each `QGroupBox` uses its native titled-border style (no custom `QFrame` separators needed).
- **D-05:** **Paths group** contains: `md_path` label + display field + "Browse" button, `img_path` label + display field + "Browse" button.
- **D-06:** **Processing group** contains: Device selector (3 `QRadioButton`s: "Auto" / "CPU" / "GPU", arranged side-by-side in a `QHBoxLayout`), Thread count `QSpinBox`.
- **D-07:** **OCR group** contains: OCR enable `QCheckBox`, Tesseract executable path label + display field + "Browse" button, OCR language `QLineEdit` (default: `por`).

### Device Selector
- **D-08:** Use `QButtonGroup` + 3 `QRadioButton` widgets ("Auto" / "CPU" / "GPU") laid out horizontally inside the Processing `QGroupBox`. Maps to the `device` field in `config.json` as `"auto"` / `"cpu"` / `"gpu"`.

### Config Persistence
- **D-09:** Auto-save on every widget change — connect all signals (`toggled`, `valueChanged`, `currentIndexChanged` / `buttonClicked`, `textChanged`) to a single `_save_config()` slot that reads all widget states and writes `config.json` atomically. No explicit Save button.
- **D-10:** Config is loaded from `config.json` on `MainWindow.__init__`, populating all widgets before connecting signals (prevents spurious save on startup).

### Right Panel Placeholder
- **D-11:** Right panel is a `QWidget` with a centered `QLabel` displaying `"Drop files to start extraction"`. This widget will be replaced/extended in Phase 5 when the file queue and log stream are wired up.

### Folder Selection
- **D-12:** `QFileDialog.getExistingDirectory(self, ...)` called directly on the main thread via a QPushButton `clicked` signal — no threading needed (Qt dialogs are main-thread safe). After selection, update the path display label and call `_save_config()`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Planning Docs
- `.planning/PROJECT.md` — Core specifications and milestone goal for v2.0
- `.planning/REQUIREMENTS.md` — Active requirements for Phase 4: GUI-01, GUI-03, GUI-04
- `.planning/ROADMAP.md` — Phase 4 success criteria and plan list

### Existing Implementation
- `main.py` — Phase 3 shell: `MainWindow(QMainWindow)`, Fusion style, 1024×768. Phase 4 replaces the central placeholder with the QSplitter.
- `config.json` — Current schema: `{"device": "gpu", "md_path": "...", "img_path": "", "num_threads": 1}`. Phase 4 must preserve this schema and add any new OCR fields.

### Engine (for reference only — not modified in Phase 4)
- `engines/parser.py` — Contains `parser_worker` multiprocessing process. Phase 5 integrates this; Phase 4 must not couple to it.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `main.py` (`MainWindow.__init__`): The base window, icon resolution, and `app.setStyle("Fusion")` are already in place. Phase 4 replaces the `QVBoxLayout` + placeholder labels with the `QSplitter`.
- `config.json`: Schema is the authoritative source; Phase 4 adds OCR-related keys (`ocr_enabled`, `tesseract_path`, `ocr_language`) on first load if missing.

### Established Patterns
- **Isolated multiprocessing for heavy work**: `engines/parser.py` runs Docling in a `multiprocessing.Process`. Phase 4 doesn't touch this but must not introduce any threading in the settings panel that could conflict.
- **Windows path resolution**: `os.path.dirname(os.path.abspath(__file__))` pattern from Phase 3 should be extended for `config.json` location.

### Integration Points
- `MainWindow.setCentralWidget(...)`: Phase 4 replaces the provisional `QWidget` with the `QSplitter`.
- `config.json` I/O: Phase 4 owns the load/save logic; Phase 5 will read device/thread settings from it when spawning the parser worker.

</code_context>

<specifics>
## Specific Ideas

- The right panel placeholder text is specifically: `"Drop files to start extraction"` — Phase 5 will build on top of this `QWidget` container.
- Device radio buttons must be side-by-side (`QHBoxLayout`), not stacked vertically.
- No Save button anywhere in Phase 4 — the auto-save model is the final design.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 4-Split-Pane UI & Settings Panel*
*Context gathered: 2026-07-05*
