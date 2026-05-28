# Phase 1: Config Path Selector & Testing Setup - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-05-27
**Phase:** 01-config-path-selector-testing-setup
**Areas discussed:** Tkinter Dialog Threading Architecture, Path Selection Validation Policy, Automated Testing Mocking Pattern

---

## Tkinter Dialog Threading Architecture

| Option | Description | Selected |
|--------|-------------|----------|
| Subprocess Dedicado (multiprocessing.Process) | Run Tkinter dialog loop inside an isolated child subprocess, freeing RAM/VRAM cleanly. | ✓ |
| Thread com Lock Global (threading.Thread + Lock) | Run in standard background thread with lock global, sharing Flask process memory space. | |

**User's choice:** Subprocess Dedicado (multiprocessing.Process)
**Notes:** User chose this to isolate the GUI from the web server thread loop, which prevents freezes on Windows.

---

## Path Selection Validation Policy

| Option | Description | Selected |
|--------|-------------|----------|
| Validação Ativa Imediata | Attempt to write and delete a small temporary file immediately to check write access. | ✓ |
| Validação Passiva na Extração | Save any path as-is and only check write access when the extraction process is run. | |

**User's choice:** Validação Ativa Imediata
**Notes:** Helps catch permission errors or invalid paths immediately before saving the configuration.

---

## Automated Testing Mocking Pattern

| Option | Description | Selected |
|--------|-------------|----------|
| Mocks Leves (unittest.mock) | Completely mock Tkinter subprocesses and PyTorch/Docling check imports for millisecond test times. | ✓ |
| Testes de Integração Parcial | Allow real file writes and only mock the Tkinter pop-up GUI, leaving others unmocked. | |

**User's choice:** Mocks Leves (unittest.mock)
**Notes:** Allows running tests quickly and efficiently in headless environment pipelines without deep learning resources.

---

## the agent's Discretion

- Styling of validation error alerts in the configuration modal UI.
- Naming of temporary validation files.

## Deferred Ideas

- None — discussion stayed within phase scope.

---

*Phase: 01-config-path-selector-testing-setup*
*Discussion log generated: 2026-05-27*
