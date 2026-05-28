# Phase 1: Config Path Selector & Testing Setup - Context

**Gathered:** 2026-05-27
**Status:** Ready for planning

<domain>
## Phase Boundary

Implement a robust Windows-compatible multi-threaded Tkinter folder picker within Flask, and restore/build the automated testing suite for config/UI interactions.

</domain>

<decisions>
## Implementation Decisions

### Tkinter Dialog Threading Architecture
- **D-01**: Execute the Tkinter folder dialog inside an isolated child subprocess (`multiprocessing.Process`) rather than a Flask routing thread.
- **D-02**: The subprocess must initialize the Tkinter loop `tk.Tk()`, hide the root window, apply topmost window attributes to force the dialog in front of the browser, invoke `filedialog.askdirectory()`, return the selected folder path through a `multiprocessing.Queue`, and terminate cleanly to release all GUI thread handles.

### Path Selection Validation Policy
- **D-03**: Implement active immediate write validation when a path is selected via `/api/select-folder`.
- **D-04**: The backend must attempt to write and delete a small temporary test file (`.extract_test_write`) in the chosen directory. If writing fails due to permission errors or invalid formats, the endpoint must return `{"success": false, "error": "..."}` with an appropriate HTTP error, preventing the path from being saved.

### Automated Testing Mocking Pattern
- **D-05**: Utilize lightweight mocking via `unittest.mock` to completely isolate the test suite from physical Tkinter/Windows popup interactions and heavy deep learning libraries.
- **D-06**: Restore `tests/test_config.py` by mocking the `check_docling` and `check_torch` lazy-loading check functions, ensuring tests run in milliseconds in headless CI/CD environments.

### the agent's Discretion
- Exact styling of error alerts in the configuration UI.
- Naming of temporary testing files used during path validations.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements & Conventions
- `.planning/REQUIREMENTS.md` — Scoped requirements CONF-01 to CONF-03 and TEST-01 to TEST-03.
- `.planning/codebase/CONVENTIONS.md` §REST-API — Standard routing formats and defensive error handling standards.

### Testing & Architectural Concerns
- `.planning/codebase/TESTING.md` — Restoring config tests patterns and the 5-step test expansion plan.
- `.planning/codebase/CONCERNS.md` §4 — Threading stability risks when calling Tkinter `tk.Tk()` from Flask request threads.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `app.py:select_folder` — Existing native Tkinter topmost call, which will be refactored into a multiprocessing worker.
- `engines/parser.py:load_config` — Persists and loads paths to and from `config.json`.

### Established Patterns
- Lazy-loading checks in `engines/parser.py` (e.g. `check_docling()`) must be mocked correctly in `tests/` to prevent heavy imports from failing the environment checks.

### Integration Points
- `/api/select-folder` and `/api/config` endpoints in `app.py` connecting the configuration panel UI in `static/js/main.js`.

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 01-config-path-selector-testing-setup*
*Context gathered: 2026-05-27*
