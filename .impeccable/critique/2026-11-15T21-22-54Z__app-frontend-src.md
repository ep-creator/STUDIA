---
target: app inteiro, rodada 11
total_score: 31
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 0
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-15T21-22-54Z
slug: app-frontend-src
---
# Critique: STUDIA, round 11 (branch redesenho/hoje, after b478fc7)
Method: dual-agent (A design review · B detector). Port 8797, real data. A did not exercise marking, undo, AI answers or import (read-only) and judged those from source.

Total 31/40 (H7 4; all others 3). No P0 or P1.
Detector: CLI 1 (overused-font, deliberate); browser clean in dark on the four changed screens; cream-palette in light (deliberate).

## Checklist (this round's changes): all FIXED
Home says what to study today; in-session Praticar without the unit grid; Resumo tab beside the question; backlog with a first step and a path to the plan; past Plano rows show praticar / marcar feita; Plano editor inline with focus and Esc; crops for book and list questions; display formulas use the wider column (19 of 23 fit on the 15.4 resumo).

## Priority issues
- [P2] The backlog has a first step but no plan (which of nine sessions, and when).
- [P2] Praticar from the sidebar opens the full unit grid; today's session is a small link.
- [P2] Today's section has no resumo and the way to get one is a hunt.
- [P3] "1 fórmula da 15.8" opens the whole formula sheet with no anchor.
- [P3] Plano: today's row hides its actions; the action column is noisy.

## Other
Four count formats; "sair da sessão" and "Ver a unidade inteira" overlap; crop captions differ; "Resumir a seção" on a document that already is a resumo; native confirm() dialogs; search snippets with raw PDF/Markdown text; unit grid opened mid-session does not scroll to the open question.
