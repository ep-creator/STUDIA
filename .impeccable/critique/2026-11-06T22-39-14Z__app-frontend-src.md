---
target: app inteiro, rodada 8
total_score: 29
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 2
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-06T22-39-14Z
slug: app-frontend-src
---
# Critique: STUDIA, round 8 (branch redesenho/hoje, after 8e268d2)
Method: dual-agent (A design review · B detector). Port 8797, real data, every page, dark + emulated light.

Total 29/40 (H1 3, H2 3, H3 3, H4 3, H5 3, H6 2, H7 3, H8 3, H9 3, H10 3).
Detector: CLI 1 (overused-font, deliberate); browser: line-length ~88ch in the Biblioteca reader (fixed after: 68ch), cream-palette in light (deliberate).

## Priority issues
- [P1] The exercise is not on screen: a whole PDF page, find #13 yourself; the answer tab says "procure o 13"; white slab in dark mode.
- [P1] Hoje hides the backlog (past sessions at 0/x) and says "Nada para revisar".
- [P2] Session mode fragile: Praticar from the sidebar drops it; two "next" semantics (Próxima vs N).
- [P2] Data noise: pseudo-topics; "**[Sessão S4]**" prefix not stripped.
- [P3] The in-app guide is the README (install steps, broken breadcrumb).
