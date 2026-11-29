---
target: app inteiro, rodada 6
total_score: 25
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 3
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-06T15-51-59Z
slug: app-frontend-src
---
# Critique: STUDIA, round 6 (branch redesenho/hoje, after 7588d8d)
Method: dual-agent (A design review · B detector). Port 8797, real data, every page, both themes.

Total 25/40 (H1 3, H2 2, H3 3, H4 2, H5 2, H6 2, H7 3, H8 3, H9 2, H10 3).
Detector: CLI 1 (overused-font Inter, deliberate per DESIGN.md); browser 0 in dark, 1 in light (cream-palette, deliberate); 4 dark low-contrast hits were stuck transitions in a hidden pane (false positives).

## Priority issues
- [P1] The session is lost once practice starts: Próxima/N walk the whole unit grid; no session strip; no closing moment.
- [P1] Question statements can't be trusted: garbled two-column extracts, "[Sessão S4]" prefixes, raw TeX; the book page is one new tab away.
- [P1] Session questions can't be attached in the app (PUT /sessoes/{id}/questoes has no UI), so Hoje's core only works where wired by hand.
- [P2] AI-written resolutions count as the student's practice; progress flatters, review starves.
- [P2] Nine states, "não feita" guilt, "feita" next to "marcar feita", pseudo-topics and finished units in "para cuidar".

## Other
Nav labels vs page titles (Plano completo / Plano da 3ª unidade; ＋ Material / Adicionar material); unmarked number colour differs; Undo doesn't name its target; Backspace clears a mark; Biblioteca auto-links on open; Geometria Analítica asks for a calendar already in the queue; Importar empty state contradicts; Tópicos new-topic field always visible; Biblioteca exposes dev files; Histórico doesn't coalesce toggles; topic page title.
