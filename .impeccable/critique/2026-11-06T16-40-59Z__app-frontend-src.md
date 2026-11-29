---
target: app inteiro, rodada 7
total_score: 29
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 2
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-06T16-40-59Z
slug: app-frontend-src
---
# Critique: STUDIA, round 7 (branch redesenho/hoje, after 0553b95)
Method: dual-agent (A design review · B detector). Port 8797, real data, every page, both themes.

Total 29/40 (H1 3, H2 3, H3 3, H4 3, H5 2, H6 3, H7 3, H8 3, H9 3, H10 3).
Detector: CLI 1 (overused-font Inter, deliberate per DESIGN.md); browser 0 dark, 1 light (cream-palette, deliberate); 11 low-contrast hits were stalled transitions in a hidden pane (cleared after finishing animations).

## Priority issues
- [P1] The stored AI conversation in "Ajuda da IA" spoils the answer when a question is reopened.
- [P1] The exercise is hard to read: generic stub statement plus the browser PDF viewer with chrome at 46%.
- [P2] "Tópicos para cuidar" inflated by pseudo-topics and cross-unit links; finished units still "falta praticar".
- [P2] Session mode: the full grid stays; the last question has no forward path until all are marked.
- [P3] The "Seção do livro" selector writes data in reading view.

## Other
Focus lost after Cancelar in Plano; Plano rows without counts; Praticar from the sidebar starts empty; prefix strip misses "[⭐ Sessão …]"; Tópicos map without the progress bar; Folha de fórmulas "Sem tópico" heading; Ctrl K garbled book snippets; Histórico repeated marks; guide only on GitHub; "logo abaixo / Nada para revisar" contradiction; hidden-until-hover row actions.
