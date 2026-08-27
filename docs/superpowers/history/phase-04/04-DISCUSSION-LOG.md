# Phase 4: Split-Pane UI & Settings Panel - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-05
**Phase:** 4-Split-Pane UI & Settings Panel
**Areas discussed:** Splitter proportions & collapse, Settings panel organization, Config persistence timing, Right panel placeholder

---

## Splitter Proportions & Collapse

**Q1: How should the QSplitter behave?**

| Option | Description | Selected |
|--------|-------------|----------|
| Fixed 40/60 | Enforced via setStretchFactor, no collapse handles | ✓ |
| User-resizable | Sensible default (e.g. 380px left), user can drag freely | |
| User-resizable with collapse handles | User can drag AND click handle to collapse panel | |

**User's choice:** Fixed 40/60 via setStretchFactor, no collapse handles.

**Q2: Minimum widths?**

| Option | Description | Selected |
|--------|-------------|----------|
| Hard minimums | Left min 300px, right min 400px | |
| No minimums | Fixed ratio from setStretchFactor is enough | ✓ |

**User's choice:** No minimums.

---

## Settings Panel Organization

**Q1: How to organize the left settings panel?**

| Option | Description | Selected |
|--------|-------------|----------|
| Grouped sections | QGroupBoxes: "📁 Paths", "⚙️ Processing", "🔍 OCR" | ✓ |
| Single scrollable column | All widgets top to bottom, no sections | |

**User's choice:** Grouped QGroupBox sections.

**Q2: Visual separator style?**

| Option | Description | Selected |
|--------|-------------|----------|
| QGroupBox | Native titled-border, simplest, no external deps | ✓ |
| QFrame + bold QLabel | Horizontal line + bold section label | |

**User's choice:** QGroupBox.

**Q3: Device selector widget?**

| Option | Description | Selected |
|--------|-------------|----------|
| QComboBox | Dropdown with 3 items: Auto / CPU / GPU | |
| QButtonGroup + 3 QRadioButtons | More explicit, side-by-side | ✓ |

**User's choice:** QButtonGroup with 3 QRadioButtons side-by-side.

---

## Config Persistence Timing

**Q1: When to write config.json?**

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-save on every widget change | Connect signals to save slot; no Save button | ✓ |
| Explicit Save button | Changes batched and committed on click | |
| Auto-save with debounce | Save 500ms after last change | |

**User's choice:** Auto-save on every widget change signal.

---

## Right Panel Placeholder

**Q1: What goes in the right panel in Phase 4?**

| Option | Description | Selected |
|--------|-------------|----------|
| Disabled/empty QPlainTextEdit | Final log widget already in place, inert | |
| Static placeholder label | Centered QLabel: "Drop files to start extraction" | ✓ |
| Pre-built log panel structure | Progress bar at 0%, console widget with greeting, styled but inert | |

**User's choice:** Static centered QLabel with text "Drop files to start extraction".

---

## Claude's Discretion

None — all areas had clear user selections.

## Deferred Ideas

None — discussion stayed within phase scope.
