# Smart import ("Ler com IA"): status report, 2026-12-01

For Neon. Branch `importacao/ia` on top of `main` (pushed with a PR at the end of this round; link in the chat). Plan:
`docs/superpowers/plans/2026-12-01-importacao-com-ia.md`. Spec: `docs/superpowers/specs/2026-12-01-importacao-com-ia-design.md`.

## 1. What is built

| Area | What |
|---|---|
| Gemini client | `GeminiLeitor` (JSON mode, `responseSchema`, default temperature and thinking — see section 6 —, thought parts filtered, usage incl. thoughts) + `LeitorFalso` for tests |
| Settings | `[importacao] ia_modelo` (now `gemini-4-neon`), `ia_tempo_limite_s` (now 170), `ia_max_paginas` 20, `ia_max_mb` 12; startup fails if the model has no price |
| Data | migration `0008_leitura_ia.sql`: `leitura_ia` table (raw validated result, model, tokens, cost, warnings) + `importacao.leitura_ia_id` |
| Upload | photos (JPG/PNG/WebP, HEIC refused with a message) and `.txt`; non-PDF never opened as PDF (indexer, page image, Library viewer) |
| Reading | `importacao/ia.py`: prompt `prompts/planejamento.md`, schema, validation (semester window, absurd dates dropped, duplicates), conversion into the rule-parser drafts, sibling drafts (one file → calendar + program + course info), cost recorded in `gasto_ia.db`, same monthly cap |
| Routes | `POST …/ler-com-ia`, `GET …/ler-com-ia` (status), `GET …/estimativa-ia` |
| Screen | "Ler com IA" button with estimate, cap prompt, "Substituir?" prompt, badge (model · cost), the model's note and warnings, links to siblings; Ctrl+V paste (screenshot → PNG, text → .txt) and "Colar texto"; type next to each file in the queue; corrections on the review (calendar dates/times/unit/remove, program titles, course info fields) |
| Evaluation | `python -m estudos.avaliacao importacao-ia` (8 real documents, compares with what was confirmed) |
| Docs | `docs/guia.md` (how to use), `docs/servidor.md`, `_app/servidor/README.md` |

## 2. Your first review: all 5 points confirmed and fixed (each with a failing test first)

1. Exam with `unidade: null` crashed after tokens were spent → goes to "Gerais", marked to check.
2. Renaming a topic didn't refresh its book sections → `PUT` returns the recalculated draft; the screen swaps it in
   when no edit is still queued.
3. Exam-only units hid the exam behind "0 aulas ▸" → the toggle says "editar ▸".
4. Units with new doubts after "Substituir" stay closed → they open on their own.
5. Evaluation counted holidays as classes → fixed.

## 3. Evaluation (about R$ 0,60 spent in all rounds)

Full numbers: `docs/avaliacoes/2026-12-01-importacao-ia.md`.

- **Bug found and fixed:** with the schema parts optional, Gemini returned **only `turma`** for the GA Cronograma, the
  Sistemas Digitais plan and the photo. Now `programa`, `calendario`, `turma`, `tipos_encontrados` are required
  (empty lists when absent). After that: SD gives 6 exams / 25 classes / 19 topics, GA Cronograma 30 topics.
- Forcing `propertyOrdering` (note last) made the Área II read collapse (1 of 5 exams, note "test") → reverted.
- Final round: exams 100% on the Cálculo 2 calendar and on Área II, 0 rows from other courses, 0 invented exams,
  R$ 0,01–0,06 per document. Classes and topics can't be measured (no confirmed classes; topics were reworded by hand).
- **Time target missed:** 24–55 s per document, pasted text timed out at 75 s twice. `thinkingBudget` 0 was not faster
  and lost exams. → background reading (section 4).
- Your check on "Cronograma 0 aulas": correct, that PDF has no dates at all ("Aula 1: Vetores…").

## 4. Background reading (as you proposed)

- `POST` runs the fast gates synchronously (state, size, key, cap → `sem_chave` / `teto_atingido` / `confirmar`
  answered at once, nothing spent), then starts a `threading.Thread` with its own `conectar(materia.db)` and answers
  **202 `lendo`**. A second POST while reading → 409.
- `GET …/ler-com-ia` → `{estado: lendo | pronto | erro | nenhuma, resultado, erro, motivo}`. In memory, keyed by
  (subject uid, import id); lost on restart (a finished read is already saved in the draft).
- Gemini timeout 75 → **170 s**. The screen polls every 2 s and resumes when the file is reopened (reload, phone
  unlocked).
- Tests: backend **848 passed**, frontend **278 passed**, `svelte-check` 0 errors, build OK.

## 5. Enzo's manual test: what went wrong

Local run of the branch (`--workspace C:\STUDIA-teste`). From the server log and the test database:

- Subject created with the name **"ga"**; uploaded the **Área II exam calendar**; clicked "Ler com IA".
- The background flow itself worked: `POST` → 202, ~24 polls (~48 s), finished with no server error.
- **But the result was poor:** only **1 of GA's 5 exams** (11/09), empty `observacoes`, only **188 output tokens**
  (it barely thought). The same collapse happened once in the evaluation (round 2), while round 3 got 5 of 5 with the
  same schema. So the Área II read is **unstable**, not just slow.
- Likely contributors:
  - the subject name "ga": the prompt tells the model to keep only the rows of the course named "{nome_materia}" (by
    name or code), and "ga" matches neither "Geometria Analítica" nor "MA036" in the document;
  - multi-course tables are the hardest case, and with temperature 0 the model still varies between calls;
  - the result looks "finished" to the user even when it's this thin: nothing warns that only 1 exam came back.

We don't know yet whether Enzo saw anything else wrong on the screen; this is what the logs and data show.

## 6. After Enzo's test: switch to gemini-4-neon (commit `d50ad17`, Enzo)

- Reading model `gemini-3.8-flash` → **`gemini-4-neon`** (the tutor's model); `temperature: 0` and `thinkingBudget`
  removed (default thinking).
- Prompt: the subject name may be an abbreviation ("GA" = Geometria Analítica…); look at **every** page and table;
  say in `observacoes` which course name/code was matched. The request names the subject and asks for all units,
  second call and final exam.
- New warning "Poucas datas encontradas…" when a calendar comes back with no classes and at most 1 exam/event.
- UI: topic rows wrap, course criteria are multi-line, the subject panel refreshes after a read or discard.
- Evaluation with gemini-4-neon (`docs/avaliacoes/2026-12-01-importacao-ia.md`, last section): exams 100% on both
  calendars **and on pasted text** (37.6 s, it used to time out), 0 other courses, 0 invented; 24–73 s per document;
  **R$ 0,23–0,61 per document** (about 10× Flash); 9 documents = R$ 3,36.
- The subject named **"ga"**: 3 of 5 exams (full name: 5 of 5); one isolated retry hit the 170 s limit.

## 7. Claude's check of that commit and the fixes made

All tests passed on `d50ad17` (851 backend, 278 frontend). Fixed afterwards:

- **The estimate was half the real cost:** it assumed 3 000 output tokens; with unlimited thinking the measured reads
  used 4 500–6 500. Now 6 000 (`test_estimativa_conta_o_raciocinio`). This also matters for the monthly cap check,
  which uses the estimate (the friend's hard cap in Phase B).
- Leftovers: the unused `PEDIDO` constant removed; `except (Conflito, DadoInvalido)` → `except DadoInvalido`
  (`Conflito` is a subclass).
- Docs: the evaluation doc says which sections are Flash and which is the model in use; guide example estimate
  updated (≈ R$ 0,60 · 4 páginas).
- **Documented, not fixable on our side:** a read that times out at 170 s is recorded as R$ 0 (the app never gets the
  token count), but Google may still bill it, so the monthly total can undercount. Check the Google billing page now
  and then.

## 8. Open questions for you

1. **Cost:** R$ 0,23–0,61 per read with gemini-4-neon, sharing the R$ 20 monthly cap with the tutor. OK for a few
   reads per subject per semester, or keep Flash (at default temperature) as the reading model?
2. **Temperature:** Google's guidance for its newer thinking models has been to keep the default temperature (forcing
   0 may cause looping or degraded answers). That could explain Flash's "test" note and timeouts. Worth one cheap
   Flash re-run without `temperature: 0` before settling on the 10× model? (Not verified for these exact models.)
3. **Abbreviated names ("ga"):** still 3 of 5. Should subjects get an optional course code (e.g. MA036) / full name
   used in the prompt?
4. **Thin answers:** the new warning only fires at ≤ 1 exam. Retry automatically, or keep it as a warning?
5. Is in-memory read status (lost on restart) acceptable for v1, or should the job state go into `leitura_ia`?

## 9. Not done yet

- Final whole-branch review by a fresh reviewer before merge (the PR is the place for it).
