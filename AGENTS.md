# AI OS context

This repository is part of Eduardo's AI OS. Before non-trivial work, read `D:/Programação/AGENTS.md` for policy and routing, and the project entry in `D:/Programação/CEREBRO.md`. Local rules here override the global ones on the points they detail.

## Mode enforcement (non-negotiable)
- Tool mode is always on: a response that starts work opens with `## PRE-FLIGHT`; a response that executes work ends with `## CHECKLIST` (DONE, PENDING, ASSUMED, DIVERGENCE, `END.`). Simple questions and one-line answers carry neither.
- Caveman compression is always on at the configured level (brain default `/caveman ultra`; a session override is recorded in PRE-FLIGHT): drop articles/filler/pleasantries, fragments OK, technical terms exact. Revert only on "stop caveman"/"normal mode".
- One worktree per parallel agent + pathspec-only commits; never shared-index checkout for parallel fronts. Read-only explorer/reviewer roles are brief-defined (no write tools).

# Document-Extractor — local rules

PyQt6 desktop + headless batch PDF/DOCX/PPTX conversion (Docling V2). Agent contract: `docs/BATCH-API.md` (NDJSON batch CLI).

## Run / test
- Tests: `run_tests.ps1` (373 tests per CEREBRO entry; re-run after changes).
- Batch: `python -m batch ...` per `docs/BATCH-API.md`; GUI via `python main.py`.
- Docker only for the optional vLLM server (`docker-compose.vllm.yml`); the core runs native Python.

## Gates (before declaring done)
- Zero-character output must emit `warn`; `success` in NDJSON does not prove content was produced — count warnings and check output files exist.
- Batch conversion persistence: per-file mode (`workers=0`) persists completed pages; pool mode (`workers>0`) loses finished pages if the VLM server dies mid-run (measured). Long batches: drive in background with a per-file completion check, never fire-and-forget.
- New mode/feature must reach every entry point (drag-and-drop included): grep all callers before changing a default.

## Never-touch
- Batch runs must never persist GUI configuration (measured leak); writes go only to the chosen `--out`.
- GPU/vLLM server start is ask-first.

## Session start and graphify first
- `git status` + current branch. On `main`/`master`, create `work/<yyyy-mm-dd>` before the first edit; on a feature branch, stay on it.
- Read `.planning/STATE.md` and the first 40 lines of `.planning/ROADMAP.md` (or root `ROADMAP.md`/`TODO.md`) when present.
- Confirm `graphify-out/graph.json` exists and is fresh; run `graphify update <path>` when absent or stale, before the first graph-dependent question. Report counts from tool output.
- Query the graph first (`graphify query`) for codebase, architecture, file-relationship, documentation and decision questions, symbols included. Text search (grep) is fallback only when no graph exists, the node/term is absent from the graph, or the target is outside graph coverage; state the fallback reason.
