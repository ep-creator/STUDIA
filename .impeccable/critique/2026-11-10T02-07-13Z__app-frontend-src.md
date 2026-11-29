---
target: app inteiro, rodada 9
total_score: 28
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 2
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-10T02-07-13Z
slug: app-frontend-src
---
# Critique: STUDIA, round 9 (branch redesenho/hoje, after 32f57eb)
Method: dual-agent (A design review · B detector). Port 8797, real data, every page.

Total 28/40 (H1 3, H2 3, H3 3, H4 2, H5 3, H6 2, H7 3, H8 3, H9 3, H10 3).
Detector: CLI 1 (overused-font, deliberate); browser: line-length ~88ch in the Biblioteca reader at 68ch (fixed after: 35rem), cream-palette in light (deliberate).

## Priority issues
- [P1] List questions (L5, L6) have no usable statement and no path to the list PDF.
- [P1] Session context leaks: "Seguir a sessão" keeps the previously open question under the new session's strip.
- [P2] "Ficaram para trás" is six codes and counts with no titles or triage.
- [P2] "Resolução" (paid N4 chip) next to the "Resolução da IA" tab.
- [P2] One-line exercise crops are too small; dimmed in dark mode.

## Note on the score
Rounds 6–9 scored 25, 29, 29, 28 with a different unanchored reviewer each time. Each round fixed the previous round's top issues and the next reviewer found new ones deeper in. Reviewer-to-reviewer variance (about ±2) is as large as a round's gain.
