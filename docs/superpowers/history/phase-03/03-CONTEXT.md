# Phase 3: Web Cleanup & PyQt6 Base Setup - Context

**Gathered:** 2026-07-03
**Status:** Ready for planning

<domain>
## Phase Boundary

This phase cleans the project of legacy web server dependencies (Flask, templates, static directories, uploads cache) and sets up a clean, single-point PyQt6 desktop entry point (`main.py`) that initializes a basic, blank PyQt6 desktop window launcher.

</domain>

<decisions>
## Implementation Decisions

### Entry Point File Structure
- **D-01:** Create a new `main.py` as the clean PyQt6 application entry point.
- **D-02:** Delete the old Flask `app.py` entry point entirely.

### Web Assets Cleanup Policy
- **D-03:** Delete the `templates/` and `static/` folders immediately to keep the workspace clean and avoid IDE confusion, relying on git history for backups.

### File Processing Mode
- **D-04:** Process documents in-place from their original folders.
- **D-05:** Delete the `uploads/` folder since we do not need to duplicate files locally.

### Claude's Discretion
- Open to standard approaches for initializing the basic main window shell and setting up the base GUI loop.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Planning Docs
- `.planning/PROJECT.md` — Core specifications and milestone definitions
- `.planning/REQUIREMENTS.md` — Project functional requirements
- `.planning/ROADMAP.md` — Project phase roadmap

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engines/parser.py`: Contains the main document parser logic (`parse_document`) and the multiprocessing `parser_worker` process. These will be integrated into the new `main.py` PyQt6 loop in subsequent phases.
- `config.json`: Storing path and device configurations.

### Established Patterns
- Heavy deep learning tasks must run in isolated `multiprocessing.Process` structures (defined in `engines/parser.py`) to prevent GUI thread event loop locking and segmentation fault crashes.

### Integration Points
- `requirements.txt`: Clean up Web-related packages and add `PyQt6`.

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 3-Web Cleanup & PyQt6 Base Setup*
*Context gathered: 2026-07-03*
