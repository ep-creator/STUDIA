---
target: app inteiro depois do redesenho
total_score: 26
max_score: 40
na_heuristics: 
p0_count: 1
p1_count: 2
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-05T22-56-12Z
slug: app-frontend-src
---
# Critique: STUDIA after the redesign (branch redesenho/hoje)
Method: dual-agent (A: design review · B: detector + browser). New build on port 8797, real data, every page, 1440×900.

## Design health score
| # | Heuristic | Score | Key issue |
|---|---|---|---|
| 1 | System status | 3 | Derived state on Hoje; Plano completo still shows only manual "marcar feita" |
| 2 | Real world | 3 | Codes L5, LINHA 1/2, "S3·" dangling dot |
| 3 | Control | 2 | Opened question/document not in the URL (back/reload lose it) |
| 4 | Consistency | 2 | Three names per screen; h1 missing on Praticar/Plano/Fórmulas/Histórico/Biblioteca |
| 5 | Error prevention | 3 | N4 confirms; Resumir a seção one click |
| 6 | Recognition | 2 | List codes vs titles differ between screens |
| 7 | Efficiency | 2 | No skip link; Ctrl K can't open questions/areas |
| 8 | Minimalist | 3 | Hoje focused; topic page unbounded read, non-sticky side column |
| 9 | Error recovery | 3 | Import failure honest, but shows empty rows first |
| 10 | Help | 3 | First steps, keyboard hint, tooltips |
| **Total** | | **26/40** | **Acceptable** (was 23/40 for the whole app) |

## Detector
CLI: 1 finding (overused-font Inter, false positive: documented pair). Browser: 2 findings on 11 pages (Plano em-dashes from user data; ＋ Material h1→h3 skipped heading in CabecalhoProposta). Previously 62.

## Priority issues
- [P0] Hoje and Plano disagree; derived states overclaim (one worked question = session "feita", topic "visto" 2/32). /impeccable clarify
- [P1] Opened question/document not in the URL. /impeccable harden
- [P1] Topic page unbounded read; side column not sticky; two h1. /impeccable layout
- [P2] Naming/heading inconsistency across screens. /impeccable clarify, /impeccable polish
- [P2] Reta final not a mode; the strong action ignores state (session feita still "Começar pelas questões"). /impeccable shape

## Persona red flags
Alex: no skip link, Ctrl K text-only, question lost on reload. Jordan: codes, raw file names, Ctrl K snippets with markdown. Sam: broken heading outline, aria "(✗)" vs "errei", 26px targets. Enzo before the exam: "visto" hides untouched questions; formula sheet "Sem tópico"; errors never asked to be re-solved.

## Minor
Importar queue horizontal scroll; dashed drop zone; boxed "IA" badges; Histórico raw log; empty subject loops 404 on painel?unidade=1; drawer input at top.
