---
target: app inteiro, rodada 10
total_score: 30
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 0
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-10T19-47-55Z
slug: app-frontend-src
---
# Critique: STUDIA, round 10 (branch redesenho/hoje, after 6362103)
Method: dual-agent (A design review · B detector). Port 8797, real data. A judged error states, the "Sessão feita" closure and focus-reveal of row actions from source (cut off twice by the usage limit).

Total 30/40 (all ten heuristics at 3). No P0 or P1.
Detector: CLI 1 (overused-font, deliberate); browser clean in dark; cream-palette in light (deliberate). Reading lines ~61 chars (max 72).

## Regression checklist (10 earlier top issues): all FIXED
Book exercise crop; list question crop with path to the list; AI answer not shown unasked; session navigation without dead end; following a session opens its question; backlog in one line; unit switch without stale content; PDF survives reload; finished unit does not nag; paid Resolução not offered next to a stored resolution.

## Priority issues
- [P2] The question view does not carry the student's own theory (resumo, formulas); Livro/Resumo from Hoje leave the session.
- [P2] The backlog is a list, not a next step; progress assumes marking ("marcar feita" is hover-only in Plano).
- [P2] Home does not say what to study today; 5s splash.
- [P2] In-session Praticar shows the whole lists' grid (32 numbers) beside a 3-question strip.
- [P3] Plano editor opens far from the row, no Esc, no focus; small copy seams.
