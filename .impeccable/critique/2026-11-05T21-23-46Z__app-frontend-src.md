---
target: app inteiro (todas as páginas)
total_score: 23
max_score: 40
na_heuristics: 
p0_count: 1
p1_count: 2
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-05T21-23-46Z
slug: app-frontend-src
---
# Critique: STUDIA, every page
Method: dual-agent (A: design review · B: detector + browser). Pages: Matérias, Painel, Tópicos, Listas, Cronograma, Documentos, Formulário, Importar, Histórico, Assistente, AI drawer, Ctrl K, empty subject. 1440×900, dark + light check. Scope: whole app (the previous run, 26/40, covered only the study flow).

## Design health score
| # | Heuristic | Score | Key issue |
|---|---|---|---|
| 1 | System status | 2 | Painel shows "Sem aula — pré-requisitos" and 0/8 while Cronograma knows today is S3 15.5 |
| 2 | Real world | 2 | Internal codes on screen: LINHA 1/2, · L5, · 15.4, P1·, file names |
| 3 | Control | 3 | Undo + Histórico great; 1/2/3/0 instant; Confirmar on an empty import |
| 4 | Consistency | 2 | Importar/Histórico/Assistente lack top bar; three AI surfaces; every title "STUDIA" |
| 5 | Error prevention | 2 | Failed GA calendar proposal with strong Confirmar; single-key marking |
| 6 | Recognition | 2 | Real statement behind "Ver no livro"; codes not links; hover-only actions |
| 7 | Efficiency | 3 | Ctrl K + keyboard grid good; no area/unit shortcuts, no navigation in Ctrl K |
| 8 | Minimalist | 3 | Calm; empty Painel half; repeated titles and countdown |
| 9 | Error recovery | 2 | Failed import gives no guidance; garbled statements; OCR noise in search |
| 10 | Help | 2 | Guide only in docs/guia.md; empty subject gets one sentence |
| **Total** | | **23/40** | **Acceptable** |

## Design specificity
Visual voice authored (Fraunces, paper palette, one orange, KaTeX). Structure generic: sidebar of 6 data types + 3 tools organised by what the database stores, not by the study session. "Looks like a study app, works like a filing cabinet."
Detector: 3 CLI findings (.sugestao box Documentos.svelte:186 real; .gravado PainelIA.svelte:312 borderline; Inter overused-font false positive). Browser: 62 findings over 10 pages, mostly .rotulo 10.5px below the 11px floor (conflict with DESIGN.md label spec); Documentos IA tag 9.3px and ~115-char lines; Cronograma past rows 3.6:1; cost line 11.7px; Importar/Histórico clean.

## Fundamentals
- F1 Navigation by data type, not by study session; today's session (Cronograma) not on the home; resources on four unlinked pages. → Hoje home around today's session.
- F2 Progress from three manual ledgers nobody keeps (topic status, session done, question marks) → derive from dates and activity, keep only question marks.
- F3 The question is a stub (paraphrase, statement behind Ver no livro, garbled; resolution/AI/drawer separate; LINHA codes) → question workspace.
- F4 AI split in three surfaces; Assistente page leaks the internal N4 instruction → one contextual right panel; threads live with their object.
- F5 Admin (Importar, Histórico) beside study pages; failures look like success → "＋ Material" + settings; plain failure copy.
- F6 Unit as global mode; no exam mode → unit as automatic filter; "Reta final" at ≤7 days (weak topics, cross-unit review queue, formula sheet, timed mock).
Proposed IA: Início (Hoje across subjects); subject: Hoje, Tópicos (topic pages merging Tópicos/Formulário/summaries/resolutions), Praticar (Listas rebuilt), Biblioteca; one AI panel; import/history/theme in settings.

## Page verdicts
Matérias redesign · Painel redesign as Hoje · Tópicos merge into topic pages · Listas redesign as Praticar · Cronograma merge into Hoje · Documentos split · Formulário merge into topics · Importar move · Histórico move into ··· · Assistente cut · AI drawer keep as single AI · Ctrl K keep + command palette · Empty subject onboarding.

## Priority issues
- [P0] Home doesn't say what to study now → Hoje screen. /impeccable shape, /impeccable layout
- [P1] Progress depends on manual bookkeeping → derived progress, readiness per topic. /impeccable shape
- [P1] Question is a stub and AI is in three places → question workspace + one AI panel; stop leaking N4 instruction. /impeccable layout, /impeccable harden
- [P2] Materials don't connect → clickable codes, topic page, fix "Sem tópico", sessions linked. /impeccable distill
- [P2] Failed import and first run → plain failure, no Confirmar; 3-step first run; demo subject. /impeccable harden, /impeccable onboard

## Persona red flags
- Alex: no area/unit shortcuts; Ctrl K can't navigate; ~14 sidebar tab stops, no skip link; no next-to-review key; two chat fields.
- Jordan: 5 s splash; Painel of zeros; codes; 9 items unexplained; leaked instruction.
- Sam: no headings on Painel; titles all STUDIA; 1/2/3/0 write while navigating; Importar queue not a button; 10.5px labels.
- Enzo before the exam: Para revisar empty; S14 not surfaced; formula sheet under "Sem tópico"; u1 errors invisible from u3; no mock exam; countdown is alarm not reassurance.

## Minor observations
Frame line repeats sidebar/tabs; countdown twice; Documentos title twice; performance list mixes book sections and old lists; white PDFs in dark theme; GA "Sem data" while its calendar import failed; import badge in doubt yellow; "P1·" broken in Cronograma (LinhaDoTempo.svelte:30).

## Questions
1. Is marking the core loop, or plan → read → solve → ask?
2. Why does the landing screen say "Sem aula — pré-requisitos" when the app knows today's session?
3. If STUDIA could show one screen per session, what would be on it?
