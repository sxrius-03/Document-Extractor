# Phase 3: Web Cleanup & PyQt6 Base Setup - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-03
**Phase:** 3-Web Cleanup & PyQt6 Base Setup
**Areas discussed:** Entry Point File Structure, Web Assets Cleanup Policy, File Processing Mode

---

## Entry Point File Structure

| Option | Description | Selected |
|--------|-------------|----------|
| Create a new main.py | Create a new main.py as the PyQt6 entry point and delete the old app.py. | ✓ |
| Overwrite app.py | Overwrite app.py directly with the PyQt6 entry point, keeping the app.py filename. | |

**User's choice:** Create a new main.py as the PyQt6 entry point and delete the old app.py.
**Notes:** Creates a cleaner desktop standard naming convention.

---

## Web Assets Cleanup Policy

| Option | Description | Selected |
|--------|-------------|----------|
| Delete immediately | Delete templates/ and static/ immediately to keep the workspace clean, relying on git history for backups. | ✓ |
| Move to backup | Move templates/ and static/ to a temporary backup directory (e.g., dev/web_backup/) and delete them later. | |

**User's choice:** Delete templates/ and static/ immediately to keep the workspace clean.
**Notes:** Keeps directory tree clean from legacy code. Git history can retrieve them if necessary.

---

## File Processing Mode

| Option | Description | Selected |
|--------|-------------|----------|
| Process in-place | Process files in-place from their original folders. Delete the uploads/ directory since we do not need to duplicate files locally. | ✓ |
| Copy to temp cache | Copy selected documents to a temporary cache folder (e.g., dev/temp_cache/) for processing, then clean up after extraction. | |

**User's choice:** Process files in-place from their original folders. Delete uploads/.
**Notes:** More efficient desktop app workflow, avoiding unnecessary copies of documents.

---

## Claude's Discretion

Standard PyQt6 main loop setup and widget styling.

## Deferred Ideas

None
