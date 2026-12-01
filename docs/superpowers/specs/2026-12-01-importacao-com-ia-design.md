# Smart import: reading planning documents with Gemini (design)

> **Date:** 2026-12-01
> **Status:** design for review (Neon), not approved yet. No code written.
> **Authors:** Enzo (what and why), Claude (how). The calls marked *(Claude's call)* are proposals open to change.
> **Related:**
> - [the server](../../servidor.md): where STUDIA runs, and Phase B;
> - the import code: `_app/backend/estudos/importacao/`;
> - the review screen: `_app/frontend/src/rotas/Importacao.svelte`.

---

## 1. Intent

STUDIA is good at importing **books, slides and exercise lists**. It is bad at the documents that matter most for
setting up a course: **the course program, the class schedule, the exam calendar and the course info** (professor,
class times, bibliography, grading).

Every course and professor lays these out differently: tables, Google Docs exported to PDF, area-wide calendars, plain
lists. The current rule-based parsers often don't even **recognize** the document. In Geometria Analítica, the exam
calendar wasn't recognized as a calendar at all. The Sistemas Digitais planning document never imported usefully.

**Why it matters now:** this is the prerequisite for letting friends use STUDIA (Phase B). Today STUDIA works well
for Enzo's Cálculo 2 because that course was set up by hand. A friend arriving with their own courses has no way to
set them up.

**The idea (Enzo's):** take the file, whatever the format (PDF, photo, text), send it to Gemini, and get back JSON in
a fixed format that fits STUDIA's screens.

**Enzo's constraint for this phase:** **he chooses which documents go to the AI.** No automatic sending yet, so the
AI can't spend tokens reading things it shouldn't. Automation may come later, after the manual mode has proven
itself.

## 2. Goals, non-goals, anti-goals

**Goals**

1. **On demand, per file:** from the import review screen, a planning document can be sent to Gemini with one click,
   **"Ler com IA"**. Its result becomes the import draft.
2. **Any planning format:** PDF (including scans and tables), images (JPG/PNG/WEBP: photos of paper, screenshots),
   `.docx` and `.txt`.
3. **Fills the drafts that already exist:** the AI output is converted into **the same draft JSON the rule parsers
   produce** today (`programa`, `calendario`, `turma`). The review screen and `confirmar` work unchanged, and nothing
   is saved before the user confirms.
4. **One document, several kinds of content:** a single planning document (e.g. "PlanejamentoAulas") often contains
   topics *and* class dates. One AI call extracts everything, and each kind becomes its own draft.
5. **Area-wide documents:** the "Calendário de Provas da Área II" lists every course. Only the rows for **this
   course** are kept.
6. **Cost is visible and capped:** an estimate before sending, the real cost after. The cost counts in the monthly
   total (`gasto_ia.db`) and respects `teto_mensal_brl` and `teto_rigido`.

**Non-goals (this phase)**

- Automatic sending to the AI ("when the rules fail, send it"). That's a later setting, designed for but not built.
- Books, slides, exercise lists and past exams: they keep the current parsers. The past-exam bank is a separate,
  later project that will reuse this engine.
- Topic ↔ book-section linking with AI (`vinculo.py`): also later; same engine.
- Importing from a Google Docs / Drive link. For now: "File → Download → PDF".
- An "adaptive" interface (e.g. a course with 2 units). The code was checked and doesn't seem to assume 3 units. This
  will be confirmed in testing, nothing more.
- Indexing image or `.docx` sources for search. They're stored and listed, but the search index stays PDF-only.

**Anti-goals (would make this a failure even if it "works")**

- **The AI writes to the course without review.** Everything goes through the draft and **Confirmar**.
- **Invented content:** dates, exams or topics that aren't in the document. The prompt and the validation must
  prefer "not found" over a guess.
- **Surprise cost:** a click that silently spends more than a few cents, or that ignores the cap.
- **The rules get worse:** the current parsers keep running first and keep working exactly as today, without a key or
  without internet.
- **Rows from another course:** in area-wide documents, rows from other courses must not leak in.

## 3. Constraints

- **Backend:** FastAPI + SQLite per subject. The import pipeline already exists: `receber_arquivo → classificar →
  propor → derivar → (review) → editar → confirmar → _aplicar`. A proposal is editable JSON in `importacao.proposta_json`.
- **Gemini client** (`agente/modelo.py`): REST `v1beta`, streaming (`streamGenerateContent`), with inline images
  (`inlineData`). It has no "JSON mode" yet.
- **Cost:**
  - computed by `agente/custo.py:custo_brl` with `[agente.precos]`;
  - recorded by `agente/gasto.py:Gasto` (survives deleting a subject);
  - prices change on 2027-01-01: `gemini-3.8-flash` doubles.
- **Upload:**
  - only PDF today: `AreaSoltar.svelte` has `accept="application/pdf,.pdf"`, and `api/importacoes.py` saves a
    temporary `.pdf` and opens it with `abrir_pdf`;
  - limit 95 MB (Cloudflare).
- **Files:** `fonte` rows are created on upload (before confirming), with `tipo` and `caminho`. A file is identified
  by SHA-256. `importacao` allows several rows per `fonte_id`; `importacoes.por_fonte` returns the latest one.
- **Allowed event types** (database CHECK): `aula`, `prova`, `segunda_chamada`, `exame_final`, `extra`, `feriado`.
- **Server:** single worker, home laptop (i5-5200U). Calls to Gemini go out over the internet; a call can take
  10–60 s.
- **Two instances later** (Phase B): the friend's instance uses the friend's own key and a hard cap. This feature
  must respect `chave_bloqueada` and `teto_rigido`.

---

## 4. Approaches considered

### A. On-demand "Ler com IA" that fills the existing drafts (chosen)

Rules keep running on upload exactly as today. The review screen gains a **"Ler com IA"** button. One Gemini call
returns all planning content as JSON. It is converted into the existing `programa` / `calendario` / `turma` drafts,
and the user reviews and confirms as usual.

- **For:** matches Enzo's "control first" rule. Reuses the whole review and confirm path. Zero cost unless clicked.
  Easy to automate later (§9).
- **Against:** one extra click per difficult document; the user has to notice that the rules failed. The screen helps
  by highlighting the button when the draft is empty or the type is "outro".

### B. Automatic fallback when the rules fail

Same engine, but the upload sends the file to Gemini on its own when the classification confidence is low or the
draft is empty.

- **For:** no click.
- **Against:** contradicts Enzo's explicit "I choose what goes to the AI" for this phase. A batch upload of 40 slides
  that classify poorly would spend tokens. Kept as a future setting, not built.

### C. AI-first for every planning document, rules removed

Classify everything with rules, but always extract planning documents with Gemini.

- **For:** one code path for planning documents.
- **Against:** stops working without a key or offline. Costs on every upload. Throws away parsers that work for
  Cálculo 2. Rejected.

**Extraction input, a sub-choice of A** *(Claude's call)*:

- **Send the original file to Gemini** (PDF as `application/pdf`, images as they are). Gemini reads layout, tables
  and scans natively. **Chosen.**
- Send only the text extracted by PyMuPDF: cheaper, but tables lose their columns and scans have no text. This is
  exactly what fails today.
- Render pages to PNG and send those: works, but heavier than the native PDF, with no benefit.
- **`.docx` and `.txt`:** Gemini doesn't accept `.docx`. The server extracts the text, keeping table rows as
  tab-separated lines, using `zipfile` plus the XML in `word/document.xml`, with no new dependency. The text is sent
  as text.

---

## 5. Design

### 5.1 User flow

```
Importar ▸ [drop a file: PDF, JPG/PNG/WEBP, DOCX, TXT]
  → the rules run as today (PDFs only; other formats arrive as type "outro" with an empty draft)

Review screen of that import
  Tipo: [ outro ▾ ]
  Nada foi extraído deste arquivo.                    ← existing "empty draft" state
  [ Ler com IA ]   ≈ R$ 0,04 · 4 páginas                ← highlighted when the draft is empty or the type is "outro"
                                                          (shown smaller on every program/calendar/course-info draft)
  ── click → "Lendo com a IA…" (10–60 s, can't be clicked twice)

  Result:
  Tipo: calendário · lido pela IA (gemini-3.8-flash · R$ 0,03)
  Unidade 1 · prova 23/09 · aulas 11/08, 13/08 …       ← the existing calendar review, unchanged
  ⚠ 2 itens para conferir                               ← items the model marked as uncertain
  Também encontrado neste arquivo: programa (3 unidades, 21 tópicos)  → [abrir]   ← sibling draft (§5.4)
  [ Confirmar ]  [ Descartar ]
```

**On errors**, the draft is left unchanged and the message is shown on the screen:

| Situation | Message |
|---|---|
| No key | "Configure a chave do Gemini" (or, with `chave_bloqueada`, "o administrador configura") |
| Over the cap | Same confirm/hard-cap behavior as the tutor |
| Timeout / Gemini error | "Não consegui ler agora; tente de novo" |
| File too big | "Arquivo grande demais para a leitura com IA (máx. 20 páginas / 15 MB)" |

### 5.2 Backend: new and changed pieces

**New module `estudos/importacao/ia.py`.** Public entry point:

```python
def ler_com_ia(con, raiz: Path, importacao_id: int, settings: Settings, cliente: LeitorIA) -> ResultadoLeitura
```

It does, in order:

1. **Load the import.** It must be in state `proposta`. Load its `fonte`, and refuse files over the limits (20 pages
   or 15 MB).
2. **Check the key and the cap.** No key → `SemChave`. Over the cap → `TetoAtingido`. Use the same rules as
   `agente/laco.py`: with `teto_rigido`, never proceed; without it, the endpoint needs `confirmado=true`.
3. **Build the request** (§5.3):
   - the original file inline (PDF/image) or its extracted text (DOCX/TXT);
   - the course context: subject name, period (`materia.periodo`), and the default year from `_ano_padrao`;
   - the units that already exist, with their numbers and titles, so the model numbers new ones consistently.
4. **Call Gemini in JSON mode** with the response schema (§5.3). Use non-streaming `:generateContent`, with a time
   limit of `importacao_tempo_limite_s` (default 90 s, below Cloudflare's 100 s cutoff for the request).
5. **Record the cost:**
   - `Gasto(settings.estado_dir, settings.workspace).registrar(materia_uid, modelo, tokens_entrada, tokens_saida, custo)`;
   - **always, even if the result is discarded later or validation fails:** the tokens were spent.
6. **Validate and normalize** (§5.5), then **convert** each part into the existing draft shapes:
   - `programa` → `{"unidades": [{"numero", "titulo", "topicos": [{"titulo", "filhos"}]}]}`;
   - `calendario` → `{"ano", "unidades": [{"numero", "aulas": [evento], "prova": evento|null}], "eventos": [evento]}`;
   - `turma` → `{"professor", "email", "horarios": [[dia, "HH:MM", "HH:MM"]], "referencias": [{"texto", "papel"}],
     "criterios"}`. `dia` is an integer, 0 = Monday … 6 = Sunday, as `repos/turma.definir_horarios` requires. `papel`
     is `"principal"` or `"complementar"`, as the rule parser produces.

   The type of the current import is chosen with this rule:
   - if the user picked a type before clicking, that part fills the current import;
   - otherwise, the richest part does (the most dates and topics), and the import is retyped like `reprocessar` does.
7. **Write:**
   - the current import's draft = the converted part, plus `classificacao = {"tipo", "confianca": 1.0, "por": "ia",
     "modelo", "custo_brl", "lido_em"}`, run through `derivar` (topic↔section links etc. recalculated as today);
   - the raw validated AI output is kept under `proposta["ia"]`, for audit and for creating siblings without a new
     call;
   - other non-empty parts become **sibling drafts** (§5.4).
8. **Return** the updated import, the sibling ids, the cost and any warnings.

**`agente/modelo.py`:** add a non-streaming JSON call next to the existing streaming one:

```python
class LeitorIA(Protocol):
    def ler_json(self, sistema: str, partes: list[dict], esquema: dict) -> tuple[dict, Uso]: ...
```

- **Real client:** `GeminiLeitor` posts to `…/models/{modelo}:generateContent` with
  `generationConfig = {"responseMimeType": "application/json", "responseSchema": esquema, "temperature": 0}`.
  It maps HTTP errors with the existing `_motivo_http`, reads `usageMetadata`, and raises `ErroModelo` on invalid
  JSON.
- **Fake:** `LeitorFalso` returns canned dicts, for tests.

**Settings** (`config.py` and `config.toml`, in a new `[importacao.ia]` section) *(Claude's call)*:

| Setting | Default | Why |
|---|---|---|
| `importacao_modelo` | `"gemini-3.8-flash"` | Extraction doesn't need the tutor's model. Flash costs ~4× less (still cents after the January price doubling) |
| `importacao_tempo_limite_s` | 90 | PDFs take longer than chat turns; must stay under Cloudflare's 100 s |
| `importacao_max_paginas` | 20 | Planning documents are 1–10 pages |
| `importacao_max_mb` | 15 | Keeps the inline request under Gemini's limit |

`importacao_modelo` must exist in `[agente.precos]`, or the cost would be computed as zero.

**API** (`api/importacoes.py`):

- `POST /api/materias/{uid}/importacoes/{id}/ler-com-ia`, body `{"tipo": "calendario"|"programa"|"turma"|null,
  "confirmado": bool}`.
  - **Answer:** `{"importacao": ImportacaoSaida, "irmas": [id…], "custo_brl": float, "avisos": [str]}`.
  - **When it can't read** (nothing is sent to Gemini, nothing is spent), it answers 200 with
    `{"motivo": "sem_chave" | "teto_atingido" | "confirmar", "total_mes", "teto"}`. These are the tutor's reasons, so
    the screen reuses the tutor's messages and its confirm dialog.
  - **Errors:** 409 if not in `proposta` state; 422 if the file is too big; 502 on a Gemini error; 504 on timeout. All
    as `{"erro": str, "motivo": str}`, the app's usual error shape.
  - **Same import already being read:** 409 "já está lendo". Guard it with a per-import in-memory set, like
    `_ocupadas` in `api/agente.py`.
  - Runs synchronously inside the request: 10–60 s is under Cloudflare's 100 s limit. *(Claude's call. If real
    calls get close to 100 s, change this to a background job plus polling.)*
- `GET …/importacoes/{id}/estimativa-ia` → `{"paginas", "custo_estimado_brl", "pode": bool, "motivo": str|null}`.
  The button uses it before sending. The estimate *(Claude's call)*:
  - input ≈ pages × 800 tokens + 1 500 for the prompt (images count as 1 page);
  - output ≈ 3 000 tokens;
  - priced with `custo_brl`;
  - it's an estimate, and the real cost is shown after.
- `POST …/importacoes` (upload): accept `.pdf`, `.jpg`/`.jpeg`, `.png`, `.webp`, `.docx` and `.txt`.
  - **Check by content, not by name:** the PDF header, image magic bytes, a zip containing `word/document.xml`,
    UTF-8 text.
  - **Storage:** non-PDF files are stored under `fontes/documentos/` with their own extension, and registered as
    `fonte` with `tipo="outro"`, `paginas=1` (images, text) or the DOCX page count if available (else 1).
  - **No rules run on them:** the draft is the existing "empty" one, so the "Ler com IA" path is the obvious next
    step.
  - **The search indexer must skip** non-PDF sources quietly. It already catches `PdfInvalido`; a test confirms it.

**`pipeline.py`:**

- `receber_arquivo` branches on the content type (above).
- `propor` and `confirmar` are unchanged.
- A small helper creates a sibling import for the same `fonte_id` from an already converted part.
- `reprocessar` (change type) on an AI-read import:
  - re-runs the **rules** for the new type when the file is a PDF;
  - **or** takes that type's part from `proposta["ia"]` when it exists;
  - it doesn't call Gemini again. *(Claude's call.)*

### 5.3 What is sent to Gemini

**System instruction** (Portuguese, in a new file `estudos/importacao/prompts/planejamento.md`, loaded like the
tutor's roles):

- You read planning documents of a university course (UFPE).
- Extract **only what is written**. Never invent or "complete" dates, topics or exams.
- If something is ambiguous, keep it and mark `certeza: "baixa"`.
- **Area-wide documents:** keep only rows that match the course
  `"{nome_da_materia}"` (and code, if present), and ignore the other courses.
- **Dates:** return them as ISO `YYYY-MM-DD`. When the year is missing, use `{ano_padrao}`; when a semester crosses
  December, advance the year.
- **Exams:** map them to units (`P1` → unit 1, "2º exame" → unit 2…). "Segunda chamada", "final" or "exame final"
  go to course-level events.
- **Units already in STUDIA:** `{lista}`. Reuse their numbers when the document refers to the same units.

**User content:** the file (inline) plus one line: "Extraia o planejamento desta disciplina."

**Response schema** (JSON Schema subset that Gemini supports):

```json
{
  "tipos_encontrados": ["programa" | "calendario" | "turma"],
  "programa": {"unidades": [{"numero": int, "titulo": str,
                "topicos": [{"titulo": str, "certeza": "alta"|"baixa", "subtopicos": [str]}]}]},
  "calendario": {"aulas": [{"data": str, "unidade": int|null, "descricao": str, "hora_inicio": str|null,
                 "hora_fim": str|null, "certeza": "alta"|"baixa"}],
                 "provas": [{"unidade": int, "data": str, "hora_inicio": str|null, "hora_fim": str|null,
                 "certeza": "alta"|"baixa"}],
                 "outros_eventos": [{"tipo": "segunda_chamada"|"exame_final"|"extra"|"feriado", "data": str,
                 "descricao": str, "certeza": "alta"|"baixa"}]},
  "turma": {"professor": str|null, "email": str|null,
            "horarios": [{"dia": 0-6 (0 = segunda), "inicio": "HH:MM", "fim": "HH:MM"}],
            "referencias": [{"texto": str, "papel": "principal"|"complementar"}], "criterios": str|null},
  "observacoes": str
}
```

`observacoes` is a short free-text note from the model ("este documento cobre todas as disciplinas da Área II; mantive
só Geometria Analítica"), shown on the review screen.

### 5.4 Sibling drafts *(Claude's call)*

When the AI output has more than one non-empty part (e.g. `programa` **and** `calendario`):

- **The current import gets one part** (the rule in §5.2, step 6).
- **Each other part becomes a new import of the same file,** in state `proposta`, with
  `classificacao.por = "ia"` and the same `proposta["ia"]`. That's free, because there's no second call.
- **The screen links them** ("Também encontrado neste arquivo: programa → abrir").
- **They are only drafts:** the user confirms or discards each one, as usual. Nothing is saved without confirmation.

**Alternative, for Enzo to decide:** don't create siblings, just show a button "Criar rascunho do programa" that
creates the draft on click. That's slightly more control and one more click. Both cost the same (no extra call).

### 5.5 Validation and normalization (server-side, before anything reaches the draft)

| What | Rule |
|---|---|
| Dates | Valid ISO date. Outside a window of ±10 months around `ano_padrao`'s semester → dropped and reported in `avisos` |
| Unit numbers | Integer from 1 to 12, else dropped plus a warning |
| Event types | One of the allowed set; anything else → dropped plus a warning |
| Text | Topic and unit titles trimmed, empty ones dropped, max 200 characters; `descricao` max 300 characters |
| Times | `HH:MM`, else `null` |
| Duplicates | Same `(tipo, data, unidade)` collapse into one |
| Uncertainty | `certeza: "baixa"` → `revisar: true` on that item, so it counts in "N itens para conferir"; `alta` → `revisar: false` |
| Course-level events | Exams without a unit, and `outros_eventos`, go to the draft's `eventos` (course-level), as today's parser does |
| Malformed output | Invalid JSON or schema mismatch → `ErroModelo("formato")`, draft unchanged, cost still recorded |

### 5.6 Frontend

- **`AreaSoltar.svelte`:** `accept` widened to the new formats. The help text mentions "PDF, foto (JPG/PNG), DOCX ou
  TXT".
- **`Importacao.svelte` + `CabecalhoProposta`:**
  - **The button:** "Ler com IA" with the estimate (from `GET …/estimativa-ia`), plus a busy state.
  - **Prominence:** primary when `propostaVazia(...)` or the type is `outro`; secondary otherwise, for the program,
    calendar and course-info types. Hidden for book, list and slides.
  - **Badge:** "lido pela IA · modelo · R$ x" when `classificacao.por === "ia"`, plus `observacoes`.
  - **Links** to sibling drafts.
  - **The confirm/hard-cap dialog** reuses the tutor's wording.
- **`tipos.gerados.ts`:** regenerated from OpenAPI.

### 5.7 Instances and Phase B

- **Same code in both instances.** The friend's instance has `chave_bloqueada` + `teto_rigido`, so reading with the AI
  uses the friend's key and stops at their cap with no "confirmar" path.
- **No admin-only switch is needed;** the cap is the guard.

---

## 6. Testing

### 6.1 Automated (fake client, no network)

- **Format detection on upload:** PDF; JPG/PNG/WEBP by magic bytes; DOCX by zip content; TXT; a renamed `.exe` is
  refused. Non-PDF files are stored and get an empty draft; the indexer skips them.
- **DOCX text extraction:** paragraphs and table rows come out as tab-separated lines.
- **`ler_com_ia` with `LeitorFalso`:**
  - each part converts to exactly the draft shape the existing review screen and `confirmar` accept: round-trip
    through `confirmar` creates the expected units, topics and events;
  - **siblings:** a document with program plus calendar creates 1 sibling with the right part; no second model
    call;
  - **validation:** a date outside the window, a bad event type, unit 0 and duplicate events are all dropped, with
    warnings;
  - **uncertainty:** `certeza: baixa` → `revisar: true` and counted by `contar_pendencias`;
  - **cost:** recorded in `gasto_ia.db` once, also when validation fails;
  - **gates:** no key → `sem_chave`; with `teto_rigido` over the cap → `teto_atingido`, no call made; without
    `teto_rigido` → `confirmar` until `confirmado=true`;
  - **state:** an import not in `proposta` → 409; the same import twice at once → 409.
- **`GeminiLeitor`:** with a mocked transport, the request has `responseMimeType`, `responseSchema` and inline data;
  `usageMetadata` is parsed; HTTP 429/403/500 map to the existing reasons; invalid JSON → `ErroModelo`.
- **Frontend:**
  - the button appears and has the right prominence for an empty draft vs a calendar draft vs a book;
  - the badge and siblings links render;
  - the cap dialog works.

### 6.2 Real-document evaluation (manual, marked `gemini`, with Enzo's key, not in CI)

`python -m estudos.avaliacao importacao-ia` runs on the planning documents that already exist and compares against
what is **already confirmed** in their `materia.db`. That's ground truth Enzo checked by hand.

| Document | Course | Checks |
|---|---|---|
| `Calendario.pdf` | Cálculo 2 | Exam dates and class dates vs `evento` |
| `Programa.pdf` | Cálculo 2 | Units and topics vs `unidade` / `topico` |
| `info_S3.pdf` | Cálculo 2 | Professor, times, bibliography vs the course info |
| `Calendário de Provas da Área II 2026.2 … .pdf` | Geometria Analítica | Only GA's exams kept; dates vs `evento` |
| `Cronograma de aulas.pdf` | Geometria Analítica | Classes plus topics vs `evento` / `topico` |
| `PlanejamentoAulas_SD_ProfAbel_2026_2.pdf` | Sistemas Digitais (in trash) | Program plus calendar extracted at all; Enzo checks by eye |
| A phone photo of one of the above | — | Same result as the PDF, within reason |

**Success criteria** *(Claude's proposal, for Enzo to confirm)*:

- ≥ 90% of exam dates and ≥ 85% of class dates match exactly;
- ≥ 85% of topics match after normalization;
- **zero** rows from other courses in the Área II document;
- **zero** invented exams;
- each call costs ≤ R$ 0,10 with `gemini-3.8-flash` at December prices.

Results are written to `docs/avaliacoes/`, like the earlier evaluations.

---

## 7. Rollout

1. Backend and frontend on a branch, PR, merge.
2. Run the evaluation (§6.2) locally on Windows against `_dev-dados` (restored backup) with Enzo's key. Then adjust
   the prompt until the criteria pass.
3. `deploy.sh` on the server.
4. Enzo uses it on his real courses for a week before Phase B starts.

## 8. Implementation outline (for the plan)

1. **`LeitorIA`**, `GeminiLeitor` and `LeitorFalso` in `agente/modelo.py`, with tests.
2. **Settings** in `config.py` / `config.toml`, plus the price check.
3. **Upload of new formats:** detection, storage, empty draft, indexer skip; DOCX/TXT text extraction. Tests.
4. **`importacao/ia.py`:** prompt file, schema, request building, validation, conversion to drafts, siblings, cost
   recording, gates. Tests with the fake client.
5. **API endpoints** (`ler-com-ia`, `estimativa-ia`), plus the concurrency guard. Tests.
6. **Frontend:** `AreaSoltar`, the "Ler com IA" button, badge, siblings links, the cap dialog; regenerate types.
   Tests.
7. **The evaluation script** and its first run with real documents; prompt tuning; write up the results.
8. **Docs:** `docs/guia.md` (how to use it) and `docs/servidor.md` (the new setting).

## 9. Later (designed for, not built)

- **Automatic mode:** a setting `importacao_ia_automatica`, off by default. It would call `ler_com_ia` from
  `receber_arquivo` when the classification confidence is below the threshold or the draft is empty, still
  respecting the cap.
- **The same engine** (`LeitorIA` plus schema plus validation plus drafts) reused for: topic ↔ section linking
  (`vinculo.py`), and the **past-exam bank** (splitting exams into questions and tagging them by unit and topic).
- **Import from a Google Docs / Drive link.**

## 10. Open questions

**For Enzo:**

1. **Sibling drafts:** created automatically, or a "Criar rascunho de …" button? (§5.4. Claude's pick: automatic.)
2. **Success criteria in §6.2:** are those numbers what "it works" means to you?
3. **Model:** OK to use `gemini-3.8-flash` for import (cheaper) and keep `gemini-4-neon` for the tutor?

**For Neon (review):**

4. **Synchronous call vs background job:** the request waits for Gemini, with a 90 s limit under Cloudflare's 100 s
   cutoff. Calls are expected at 10–60 s. Is that safe enough, or should it be a background job plus polling from the
   start?
5. **Ownership of the raw `proposta["ia"]`:** it's stored with the draft for audit and siblings. Any concern about
   size or privacy?
6. **Validation window (±10 months):** too strict or too loose for semesters that cross December?
