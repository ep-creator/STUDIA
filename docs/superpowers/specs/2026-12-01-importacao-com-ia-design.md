# Smart import: reading planning documents with Gemini (design)

> **Date:** 2026-12-01
> **Status:** revised twice after Neon's reviews on 2026-12-01: first the code findings (§11), then three design
> changes Enzo approved (§12). Waiting for Enzo's final approval. No code written.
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
lists, a SIGAA page, a WhatsApp message. The current rule-based parsers often don't even **recognize** the document.
In Geometria Analítica, the exam calendar wasn't recognized as a calendar at all. The Sistemas Digitais planning
document never imported usefully.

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
2. **The formats planning info actually arrives in:**
   - PDF, including scans and tables;
   - images (JPG/PNG/WEBP): photos of paper, screenshots;
   - plain text (`.txt`);
   - **pasted from the clipboard:** a screenshot with Ctrl+V, or copied text (from SIGAA, WhatsApp, Classroom).
3. **Fills the drafts that already exist:** the AI output is converted into **the same draft JSON the rule parsers
   produce** today (`programa`, `calendario`, `turma`). `confirmar` works unchanged, and nothing is saved before the
   user confirms.
4. **The draft can be checked and corrected before confirming:**
   - the calendar review lists **every date**, not only counts;
   - wrong rows can be **fixed or removed** right there (§5.7).

   This applies to every program, calendar and course-info draft, from the AI or from the rules.
5. **One document, several kinds of content:** a single planning document (e.g. "PlanejamentoAulas") often contains
   topics *and* class dates. One AI call extracts everything, and each kind becomes its own draft.
6. **Area-wide documents:** the "Calendário de Provas da Área II" lists every course. Only the rows for **this
   course** are kept.
7. **Cost is visible and capped:** an estimate before sending, the real cost after. The cost counts in the monthly
   total (`gasto_ia.db`) and respects `teto_mensal_brl` and `teto_rigido`.

**Non-goals (this phase)**

- Automatic sending to the AI ("when the rules fail, send it"). That's a later setting, designed for but not built.
- **`.docx`.** Word and Google Docs export to PDF natively. It can come back if real `.docx` files keep showing up
  (§9).
- Books, slides, exercise lists and past exams: they keep the current parsers. The past-exam bank is a separate,
  later project that will reuse this engine.
- Topic ↔ book-section linking with AI (`vinculo.py`): also later; same engine.
- Importing from a Google Docs / Drive link. For now: "File → Download → PDF", or copy and paste.
- **Adding** items or reordering them on the review screen. After confirming, everything can be edited on the
  Cronograma and Tópicos screens, with undo.
- An "adaptive" interface (e.g. a course with 2 units). The code was checked and doesn't seem to assume 3 units. This
  will be confirmed in testing, nothing more.
- Indexing image or text sources for search. They're stored and listed, but the search index stays PDF-only.

**Anti-goals (would make this a failure even if it "works")**

- **The AI writes to the course without review.** Everything goes through the draft and **Confirmar**.
- **Invented content:** dates, exams or topics that aren't in the document. The prompt and the validation must
  prefer "not found" over a guess.
- **Surprise cost:** a click that silently spends more than a few cents, or that ignores the cap.
- **The rules get worse:** the current parsers keep running first and keep working exactly as today, without a key or
  without internet.
- **Rows from another course:** in area-wide documents, rows from other courses must not leak in.
- **A cluttered review screen:** the date list stays compact and collapsible by unit (see `menos-texto-na-tela`:
  show only what helps decide the next click).

## 3. Constraints

- **Backend:** FastAPI + SQLite per subject. The import pipeline already exists: `receber_arquivo → classificar →
  propor → derivar → (review) → editar → confirmar → _aplicar`. A proposal is editable JSON in `importacao.proposta_json`.
  Schema changes go through numbered migrations in `db/migracoes/` (0007 is the latest).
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
- **Review screens today:**
  - `PropostaCalendario` shows only counts ("14 aulas · prova: 23/09");
  - `PropostaPrograma` only has the section-link checkboxes;
  - `PropostaTurma` is read-only.
- **Server:** single worker, home laptop (i5-5200U). Calls to Gemini go out over the internet; a call can take
  10–60 s.
- **Two instances later** (Phase B): the friend's instance uses the friend's own key and a hard cap. This feature
  must respect `chave_bloqueada` and `teto_rigido`.

---

## 4. Approaches considered

### A. On-demand "Ler com IA" that fills the existing drafts (chosen)

Rules keep running on upload exactly as today. The review screen gains a **"Ler com IA"** button. One Gemini call
returns all planning content as JSON. It is converted into the existing `programa` / `calendario` / `turma` drafts,
and the user reviews, corrects and confirms.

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
- **`.txt` (including pasted text):** sent as text.

**Where the raw AI result lives, a sub-choice of A** (suggested by Neon in the second review, approved by Enzo):

- **A `leitura_ia` table, with the import pointing to it (chosen).** The draft holds only draft data, so no special
  cases are needed in `contar_pendencias` or `editar`. Sibling drafts share one row. It needs one routine migration
  (`0008`).
- Nested inside `proposta_json` as `proposta["ia"]`: no migration, but every draft function has to know about it, and
  every `PUT` carries it. Rejected.

---

## 5. Design

### 5.1 User flow

```
Importar ▸ [drop or choose a file: PDF, JPG/PNG/WEBP, TXT]   or   Ctrl+V a screenshot / copied text
           [ Colar texto ]   ← on phones: a small box to paste text into
  → the rules run as today (PDFs only; images and text arrive as type "outro" with an empty draft)

Review screen of that import
  Tipo: [ outro ▾ ]
  Nada foi extraído deste arquivo.                    ← existing "empty draft" state
  [ Ler com IA ]   ≈ R$ 0,04 · 4 páginas                ← highlighted when the draft is empty or the type is "outro"
                                                          (shown smaller on every program/calendar/course-info draft)
  ── click → "Lendo com a IA…" (5–60 s, can't be clicked twice)

  Result:
  Tipo: calendário · lido pela IA (gemini-3.8-flash · R$ 0,03)
  "Documento da Área II inteira; mantive só Geometria Analítica."   ← the model's note
  1ª unidade · prova 23/09 · 14 aulas ▸                 ← compact; ▸ opens the list of dates (§5.7)
  ⚠ 2 itens para conferir                               ← uncertain items, also marked on their rows
  Também encontrado neste arquivo: programa (3 unidades, 21 tópicos)  → [abrir]   ← sibling draft (§5.4)
  [ Confirmar ]  [ Descartar ]
```

**On errors**, the draft is left unchanged and the message is shown on the screen:

| Situation | Message |
|---|---|
| No key | "Configure a chave do Gemini" (or, with `chave_bloqueada`, "o administrador configura") |
| Over the cap | Same confirm/hard-cap behavior as the tutor |
| Timeout / Gemini error | "Não consegui ler agora; tente de novo" |
| File too big | "Arquivo grande demais para a leitura com IA (máx. 20 páginas / 12 MB)" |

### 5.2 Backend: new and changed pieces

**New module `estudos/importacao/ia.py`.** Public entry point:

```python
def ler_com_ia(con, raiz: Path, importacao_id: int, settings: Settings, cliente: LeitorIA) -> ResultadoLeitura
```

It does, in order:

1. **Load the import.** It must be in state `proposta`. Load its `fonte`, and refuse files over the limits (20 pages
   or 12 MB).
2. **Check the key and the cap.** No key → `SemChave`. Over the cap → `TetoAtingido`. Use the same rules as
   `agente/laco.py`: with `teto_rigido`, never proceed; without it, the endpoint needs `confirmado=true`.
   - **The cap check uses this read's own estimate** (`total_do_mes + custo_estimado_brl > teto`, from the same
     function as `estimativa-ia`), not `Gasto.estimativa()`. That one reflects recent tutor turns on the more
     expensive model.
3. **Build the request** (§5.3):
   - the original file inline (PDF/image) or its text (TXT);
   - the course context: subject name, period (`materia.periodo`), and the default year from `_ano_padrao`;
   - the units that already exist, with their numbers and titles, so the model numbers new ones consistently.
4. **Call Gemini in JSON mode** with the response schema (§5.3). Use non-streaming `:generateContent`, with a time
   limit of `ia_tempo_limite_s` (default **75 s**: 25 s of headroom under Cloudflare's 100 s cutoff for the file
   handling, `derivar` and the database writes).
5. **Record the cost:**
   - `Gasto(settings.estado_dir, settings.workspace).registrar(materia_uid, modelo, tokens_entrada, tokens_saida, custo)`;
   - **always, even if the result is discarded later or validation fails:** the tokens were spent.
6. **Validate and normalize** (§5.5), then **convert** each part into the existing draft shapes:
   - `programa` → `{"unidades": [{"numero", "titulo", "topicos": [{"titulo", "filhos"}]}]}`;
   - `calendario` → `{"ano", "unidades": [{"numero", "aulas": [evento], "prova": evento|null}], "eventos": [evento]}`;
   - `turma` → `{"professor", "email", "horarios": [[dia, "HH:MM", "HH:MM"]], "referencias": [{"texto", "papel"}],
     "criterios": [str]}`. `dia` is an integer, 0 = Monday … 6 = Sunday, as `repos/turma.definir_horarios` requires.
     `papel` is `"principal"` or `"complementar"`, as the rule parser produces.

   The type of the current import is chosen with this rule:
   - if the user picked a type before clicking, that part fills the current import;
   - otherwise, the richest part does (the most dates and topics), and the import is retyped like `reprocessar` does.
7. **Write.** First re-read the import: if it was confirmed or discarded in another tab during the Gemini call,
   write nothing (the cost stays recorded) and answer 409. Then:
   - **a `leitura_ia` row** with the file, model, tokens, cost, time, the validated output and the warnings (§5.6);
   - **the current import's draft** = the converted part, run through `derivar` (topic↔section links etc.
     recalculated as today), and `importacao.leitura_ia_id` points to the new read;
   - **other non-empty parts become sibling drafts** (§5.4), pointing to the same read.
8. **Return** the updated import, the sibling ids, the cost and any warnings.

**`agente/modelo.py`:** add a non-streaming JSON call next to the existing streaming one:

```python
class LeitorIA(Protocol):
    def ler_json(self, sistema: str, partes: list[dict], esquema: dict) -> tuple[dict, Uso]: ...
```

- **Real client:** `GeminiLeitor` posts to `…/models/{modelo}:generateContent` with
  `generationConfig = {"responseMimeType": "application/json", "responseSchema": esquema, "temperature": 0}`, plus a
  small thinking budget (`thinkingConfig.thinkingBudget`, starting at 1024) *(Claude's call, tuned in §6.2)*. It:
  - maps HTTP errors with the existing `_motivo_http`;
  - reads only non-thought parts (`not parte.get("thought")`), like the tutor's client;
  - counts `candidatesTokenCount + thoughtsTokenCount` as output tokens;
  - raises `ErroModelo` with the `uso` attached on invalid JSON, `MAX_TOKENS` or a schema mismatch, so the cost is
    still recorded.
- **Fake:** `LeitorFalso` returns canned dicts, for tests.

**Settings** (`config.py` and `config.toml`). They're **flat keys under the existing `[importacao]` section**:
`_ler_toml` only reads one level deep, so a nested `[importacao.ia]` table wouldn't be read. *(Claude's call)*:

| Key in `[importacao]` → field | Default | Why |
|---|---|---|
| `ia_modelo` → `importacao_ia_modelo` | `"gemini-3.8-flash"` | Extraction doesn't need the tutor's model. Flash costs ~4× less (still cents after the January price doubling) |
| `ia_tempo_limite_s` → `importacao_ia_tempo_limite_s` | 75 | Leaves 25 s under Cloudflare's 100 s |
| `ia_max_paginas` → `importacao_ia_max_paginas` | 20 | Planning documents are 1–10 pages |
| `ia_max_mb` → `importacao_ia_max_mb` | 12 | Base64 grows a file by 4/3; Gemini's inline limit is 20 MB for the whole request |

`ia_modelo` must exist in `[agente.precos]`. If it's missing, `custo_brl` doesn't compute zero: it silently uses the
tutor model's price, about 4× higher. So `carregar_settings` refuses to start when the read model has no price, with
a clear message.

**API** (`api/importacoes.py`):

- `POST /api/materias/{uid}/importacoes/{id}/ler-com-ia`, body `{"tipo": "calendario"|"programa"|"turma"|null,
  "confirmado": bool}`.
  - **Answer:** `{"importacao": ImportacaoSaida, "irmas": [id…], "custo_brl": float, "avisos": [str]}`.
  - **When it can't read** (nothing is sent to Gemini, nothing is spent), it answers 200 with
    `{"motivo": "sem_chave" | "teto_atingido" | "confirmar", "total_mes", "teto"}`. These are the tutor's reasons, so
    the screen reuses the tutor's messages and its confirm dialog.
  - **Errors:** 409 if not in `proposta` state; 422 if the file is too big; 502 on a Gemini error; 504 on timeout. All
    as `{"erro": str, "motivo": str}`, the app's usual error shape.
  - **Same import already being read:** 409 "já está lendo". Guard it with an in-memory set under a
    `threading.Lock`, like `_ocupadas` in `api/agente.py`. The key is **`(materia_uid, importacao_id)`**: each subject
    has its own `materia.db`, so import ids repeat across subjects.
  - **Runs synchronously inside the request (v1):** the Gemini call has a 75 s limit, and flash on 1–10 pages is
    expected at 5–20 s. If the evaluation (§6.2) shows calls routinely above 35–40 s, or locking the phone during a
    read turns out to be annoying, switch to a `threading.Thread` plus polling, like `rag/indexador.py`.
- `GET …/importacoes/{id}/estimativa-ia` → `{"paginas", "custo_estimado_brl", "pode": bool, "motivo": str|null}`.
  The button uses it before sending. The estimate *(Claude's call)*:
  - input ≈ pages × 800 tokens + 1 500 for the prompt (images count as 1 page; text counts its own tokens, roughly
    characters ÷ 4);
  - output ≈ 3 000 tokens;
  - priced with `custo_brl`;
  - it's an estimate, and the real cost is shown after.
- **`ImportacaoSaida` gains `leitura_ia`:** `{"modelo", "custo_brl", "lida_em", "observacoes", "avisos"} | null`, for
  the badge and the model's note.
- `POST …/importacoes` (upload): accept `.pdf`, `.jpg`/`.jpeg`, `.png`, `.webp` and `.txt`.
  - **Check both the extension (allowlist) and the content:** the PDF header, image magic bytes, text.
    - **TXT:** refuse NUL and binary control bytes; decode as UTF-8 (with BOM), falling back to cp1252 for text files
      saved on Windows.
  - **Pasted content uses the same endpoint:** the screen turns it into a file (§5.8).
  - **Storage:** non-PDF files are stored under `fontes/documentos/` with their own extension, and registered as
    `fonte` with `tipo="outro"` and `paginas=1`.
  - **No rules run on them:** the draft is the existing "empty" one, but with **`revisar: true`**. Otherwise it would
    count as "pronto" in `FilaImportacao` and be swept into "Confirmar todos sem pendências" before it was read. The
    flag is cleared when it's read with the AI, or saved explicitly as a reference.
  - **Other parts of the app must handle non-PDF sources:** see §5.9.

**`pipeline.py`:**

- `receber_arquivo` branches on the content type (above).
- `propor` and `confirmar` are unchanged; `editar` is unchanged too (the draft carries no AI data).
- A small helper creates a sibling import for the same `fonte_id` from an already converted part.
- `reprocessar` (change type), which today always calls `abrir_pdf`:
  - if the import has a `leitura_ia`, it takes that type's part from it, with no new call;
  - otherwise, for a PDF, it re-runs the **rules** for the new type, as today;
  - otherwise (image or text, never read), it returns the **empty draft** for that type, without opening the file.

  This also covers "Guardar como referência" (type `outro`) on a photo or a pasted text. *(Claude's call.)*
- **Re-upload of the same file:** `receber_arquivo` returns the existing draft if **any** import of that `fonte` is
  still in `proposta`, not only the latest one (`importacoes.por_fonte` only looks at the latest row). With siblings,
  the latest row can be confirmed while another is still pending.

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

**User content:** the file (inline) or the text, plus one line: "Extraia o planejamento desta disciplina."

**Response schema** (written loosely here; the real one is below):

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
                 "unidade": int|null, "descricao": str, "certeza": "alta"|"baixa"}]},
  "turma": {"professor": str|null, "email": str|null,
            "horarios": [{"dia": 0-6 (0 = segunda), "inicio": "HH:MM", "fim": "HH:MM"}],
            "referencias": [{"texto": str, "papel": "principal"|"complementar"}], "criterios": [str]},
  "observacoes": str
}
```

- **The real schema** uses **Gemini's OpenAPI 3.0 subset**: `"nullable": true`, not `["string", "null"]`, and `enum`
  for the fixed values.
- **`criterios` is a list of strings,** as everywhere else in the code. If it were a single string,
  `definir_criterios` would save one row per letter.
- **`observacoes`** is a short free-text note from the model ("este documento cobre todas as disciplinas da Área II;
  mantive só Geometria Analítica"), shown on the review screen.

### 5.4 Sibling drafts

When the AI output has more than one non-empty part (e.g. `programa` **and** `calendario`):

- **The current import gets one part** (the rule in §5.2, step 6).
- **Each other part becomes a new import of the same file,** in state `proposta`, pointing to the **same
  `leitura_ia`**. That's free, because there's no second call.
- **The screen links them** ("Também encontrado neste arquivo: programa → abrir").
- **They are only drafts:** the user confirms or discards each one, as usual. Nothing is saved without confirmation.
- **No duplicates:** reading the same import again **updates** the pending sibling of the same `(fonte_id, tipo)`
  instead of creating another one.
- **The import list shows the type next to the file name** (`FilaImportacao.svelte` shows only the name today).
  Otherwise two drafts of `PlanejamentoAulas.pdf` would look like a duplicate bug.

Created automatically *(Claude's pick, agreed by Neon; Enzo to confirm in §10)*. The alternative is a "Criar rascunho
do programa" button: slightly more control, one more click, same cost.

### 5.5 Validation and normalization (server-side, before anything reaches the draft)

| What | Rule |
|---|---|
| Dates | Valid ISO date. The **semester window** is anchored on the semester's midpoint: `YYYY-04-01` for `.1`, `YYYY-10-01` for `.2` (from `materia.periodo`), otherwise `YYYY-07-01` of `ano_padrao`, from −6 to +12 months. A date **outside the window is kept**, with `revisar: true` and a warning: UFPE calendars sometimes run long, after strikes for example. Only **absurd dates** (more than 2 years from `ano_padrao`) are dropped, with a warning |
| Unit numbers | Integer from 1 to 12, else dropped plus a warning |
| Event types | One of the allowed set; anything else → dropped plus a warning |
| Text | Topic and unit titles trimmed, empty ones dropped, max 200 characters; `descricao` max 300 characters |
| Times | `HH:MM`, else `null` |
| Duplicates | Same `(tipo, data, unidade)` collapse into one |
| Uncertainty | `certeza: "baixa"` → `revisar: true` on that item, so it counts in "N itens para conferir"; `alta` → `revisar: false` |
| Placement of events | Same as the rule parser: `aulas` and `outros_eventos` that have a `unidade` go into that unit's `aulas`; those with `unidade: null` go into the course-level `eventos` (classes get `"tipo": "aula"`). Exams go to `unidade.prova`. An exam with no unit goes to `eventos`. The draft's `ano` is filled with the year of the first date, so the screen doesn't show "Ano: não encontrado" |
| Grading criteria | `criterios` must be a list of strings; anything else is dropped, with a warning |
| Malformed output | Invalid JSON or schema mismatch → `ErroModelo("formato")`, draft unchanged, no `leitura_ia` row, cost still recorded |

### 5.6 Data model: migration `0008_leitura_ia.sql`

```sql
CREATE TABLE leitura_ia (
    id INTEGER PRIMARY KEY,
    fonte_id INTEGER NOT NULL REFERENCES fonte (id) ON DELETE CASCADE,
    modelo TEXT NOT NULL,
    tokens_entrada INTEGER NOT NULL,
    tokens_saida INTEGER NOT NULL,
    custo_brl REAL NOT NULL,
    resultado_json TEXT NOT NULL,          -- the validated output (§5.5), before conversion into drafts
    avisos_json TEXT NOT NULL DEFAULT '[]',
    lida_em TEXT NOT NULL
);
CREATE INDEX idx_leitura_ia_fonte ON leitura_ia (fonte_id);
ALTER TABLE importacao ADD COLUMN leitura_ia_id INTEGER REFERENCES leitura_ia (id) ON DELETE SET NULL;
```

- **Written directly, outside the undo history,** like `importacao` itself. A read is a record of what was spent and
  returned, not study data.
- **One row per successful read.** Sibling drafts point to the same row. Reading again creates a new row; the drafts
  point to the newest one.
- **Cost:** a failed read (invalid output) has no row, but its cost is still in `gasto_ia.db`.
- **Backups:** the table lives in `materia.db`, so the existing backup covers it.

### 5.7 Correcting the draft on the review screen

The AI will get some rows wrong. Without corrections on the screen, the user's only choices would be confirming bad
data or discarding the whole read. Edits go through the existing `PUT …/importacoes/{id}` (`editar`). An edited row
gets `revisar: false`: the user decided. This applies to every draft of these three types, from the AI or from the
rules.

| Draft | Shown | Can change |
|---|---|---|
| **Calendário** (`PropostaCalendario`) | Per unit, compact: "1ª unidade · prova 23/09 · 14 aulas ▸". **▸ expands the list of every date** (date, time, description). Course-level events listed below. Uncertain rows are marked on the row and the unit opens expanded | Per row: **date and times**, **unit** of a class (a select), **remove**. The exam: date and times, remove |
| **Programa** (`PropostaPrograma`) | Units and topics as today, plus the "conferir" mark on uncertain topics | **Unit title**, **topic and subtopic titles**, **remove** a topic (with its subtopics). After a title edit, `derivar` recalculates that topic's section links, as today |
| **Turma** (`PropostaTurma`) | As today | **Professor** and **email** (text fields); **remove** a class time, a reference or a criterion; **edit** a criterion's text |

- **Not in v1:** adding rows, reordering, moving topics between units. Those are done after confirming, on the
  Cronograma and Tópicos screens.
- **List keys:** the `{#each}` loops in `PropostaCalendario.svelte` are keyed by `a.data` and `e.tipo + e.data`, which
  crashes when two events share a date. They're keyed by index (or `tipo + data + descricao + index`).
- **Interaction:** the same as the screen already uses for the section-link checkboxes. The draft is updated through
  `alterar(...)`, then saved with `PUT`.

### 5.8 Frontend: upload, paste and the button

- **`AreaSoltar.svelte`:** `accept` widened to `application/pdf,.pdf,image/jpeg,image/png,image/webp,.txt,text/plain`.
  On phones, `image/*` also offers the camera and gallery. The help text: "PDF, foto, print ou texto".
- **Paste on the import screen:**
  - **Ctrl+V anywhere on the screen:** a clipboard **image** becomes `colado-AAAA-MM-DD-HHMM.png`; clipboard **text**
    becomes `colado-AAAA-MM-DD-HHMM.txt`, if it has at least 20 characters, so a stray paste doesn't create a file.
    Both are uploaded through the same endpoint.
  - **Phones** have no Ctrl+V: a **"Colar texto"** button opens a small text box, and "Enviar" uploads its content as
    `.txt`. Screenshots on a phone go through the normal file picker.
  - It doesn't apply while typing in a text field (the draft corrections, §5.7), so editing a title doesn't upload a
    file.
- **`Importacao.svelte` + `CabecalhoProposta`:**
  - **The button:** "Ler com IA" with the estimate (from `GET …/estimativa-ia`), plus a busy state.
  - **Prominence:** primary when `propostaVazia(...)` or the type is `outro`; secondary otherwise, for the program,
    calendar and course-info types. Hidden for book, list and slides.
  - **Badge:** "lido pela IA · modelo · R$ x" from `importacao.leitura_ia`, plus the model's note and the warnings.
  - **Links** to sibling drafts.
  - **The confirm/hard-cap dialog** reuses the tutor's wording.
- **`FilaImportacao.svelte`:** shows the draft's type next to the file name (§5.4).
- **`tipos.gerados.ts`:** regenerated from OpenAPI.

### 5.9 Image and text sources across the app

Today the app assumes every `fonte` is a PDF. With photos and text stored as sources:

| Where | Today | Change |
|---|---|---|
| Search indexer (`rag/indexador.py`) | `PdfInvalido` → warning plus `return None`. The source isn't recorded in `estado`, so it's reopened and warned about **on every sync, forever** | Before `ler_paginas_limpas`, a non-`.pdf` suffix returns `0`, with no warning. It's recorded in `estado` once and skipped from then on |
| Page image (`GET /fontes/{id}/pagina/{n}`, `api/fontes.py`) | `pymupdf.open` unguarded → 500 on text files | Non-PDF → 422 "não é um PDF" |
| Library viewer (`Documentos.svelte` → `VisualizadorPdf`) | Renders every source as a PDF | Images: an `<img>` of the file (`/arquivos/...`). Text: shown as plain text (or an "abrir" link). PDFs: unchanged |

### 5.10 Instances and Phase B

- **Same code in both instances.** The friend's instance has `chave_bloqueada` + `teto_rigido`, so reading with the AI
  uses the friend's key and stops at their cap with no "confirmar" path.
- **No admin-only switch is needed;** the cap is the guard.

---

## 6. Testing

### 6.1 Automated (fake client, no network)

- **Format detection on upload:**
  - PDF, JPG/PNG/WEBP by magic bytes, and TXT are accepted;
  - a renamed `.exe` and a `.txt` with binary bytes are refused;
  - a cp1252 `.txt` is decoded correctly;
  - image and text files are stored and get an empty draft with `revisar`.
- **Migration 0008:** applies on an existing `materia.db`; old imports have `leitura_ia_id = NULL`.
- **`ler_com_ia` with `LeitorFalso`:**
  - **conversion:** each part converts to exactly the draft shape the existing review screen and `confirmar`
    accept, and a round-trip through `confirmar` creates the expected units, topics and events;
  - **the read is stored:** one `leitura_ia` row; the import points to it; `ImportacaoSaida.leitura_ia` is filled;
  - **siblings:** a document with program plus calendar creates 1 sibling with the right part, pointing to the same
    read, with no second model call;
  - **validation:**
    - a date outside the semester window is kept with `revisar`;
    - an absurd date (more than 2 years away), a bad event type, unit 0, duplicate events and a non-list
      `criterios` are dropped, with warnings;
    - `.2` semester dates in December and January are kept;
  - **placement:** a class with a unit goes into that unit's `aulas`; one without a unit goes into `eventos`; `ano`
    is filled;
  - **round-trip of `turma`:** `criterios` as a list creates one row per criterion;
  - **uncertainty:** `certeza: baixa` → `revisar: true` and counted by `contar_pendencias`;
  - **cost:** recorded in `gasto_ia.db` once, also when validation fails (and then no `leitura_ia` row);
  - **gates:** no key → `sem_chave`; with `teto_rigido` over the cap → `teto_atingido`, no call made; without
    `teto_rigido` → `confirmar` until `confirmado=true`;
  - **state:**
    - an import not in `proposta` → 409;
    - the same import twice at once → 409;
    - the same import id in two subjects at once → both run;
    - discarded during the call → nothing written, cost recorded;
  - **siblings, again:**
    - reading twice updates the pending sibling instead of creating a duplicate;
    - re-uploading the file with any sibling pending returns the pending one;
  - **changing the type** after a read takes the part from `leitura_ia`, with no call.
- **Corrections (backend):** a draft edited through `PUT` (date changed, class moved to another unit, topic renamed,
  topic removed, criterion edited) confirms into exactly the edited data; a renamed topic gets its section links
  recalculated.
- **Image and text sources:**
  - the indexer records them once, without warnings;
  - `pagina` returns 422;
  - `reprocessar` on a photo returns the empty draft without opening it;
  - an unread photo draft is not "pronto".
- **Settings:** a read model with no price refuses to start.
- **`GeminiLeitor`:** with a mocked transport, the request has `responseMimeType`, `responseSchema` and inline data;
  `usageMetadata` is parsed; HTTP 429/403/500 map to the existing reasons; invalid JSON → `ErroModelo` with `uso`.
- **Frontend:**
  - **paste:** Ctrl+V with an image uploads a `.png`; with text uploads a `.txt`; less than 20 characters or typing
    inside a field uploads nothing; "Colar texto" uploads its content;
  - **the button** appears and has the right prominence for an empty draft vs a calendar draft vs a book;
  - the badge, the model's note and the siblings links render; the cap dialog works;
  - **corrections:**
    - the calendar expands to list every date;
    - editing a date, changing a class's unit and removing a row each update the draft;
    - renaming and removing a topic work;
    - professor, email and criteria edits work;
  - the "conferir" mark appears on uncertain topics, exams and events; two events on the same date render;
  - the import list shows the type; the library shows an image source as `<img>` and a text source as text.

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
| The text of one of the above, pasted | — | Same result as the PDF, within reason |

**Success criteria** *(Claude's proposal, for Enzo to confirm)*:

- ≥ 90% of exam dates and ≥ 85% of class dates match exactly;
- ≥ 85% of topics match after normalization;
- **zero** rows from other courses in the Área II document;
- **zero** invented exams;
- each call costs ≤ R$ 0,10 with `gemini-3.8-flash` at December prices;
- each call takes ≤ 40 s (otherwise, switch to the background job in §5.2).

Results are written to `docs/avaliacoes/`, like the earlier evaluations.

---

## 7. Rollout

1. Backend and frontend on a branch, PR, merge.
2. Run the evaluation (§6.2) locally on Windows against `_dev-dados` (restored backup) with Enzo's key. Then adjust
   the prompt until the criteria pass.
3. `deploy.sh` on the server. Migration 0008 applies when each subject is opened, after the backup `deploy.sh`
   already takes.
4. Enzo uses it on his real courses for a week before Phase B starts.

## 8. Implementation outline (for the plan)

1. **`LeitorIA`**, `GeminiLeitor` and `LeitorFalso` in `agente/modelo.py`, with tests.
2. **Settings** in `config.py` / `config.toml`, plus the price check.
3. **Migration `0008_leitura_ia.sql`**, the `leitura_ia` repository, and `ImportacaoSaida.leitura_ia`. Tests.
4. **Upload of new formats:**
   - detection with the safety checks, storage, and the empty draft with `revisar`;
   - image and text sources across the app (§5.9): indexer, page image, library viewer;
   - `reprocessar` without `abrir_pdf` for non-PDFs;
   - re-upload with any pending sibling.

   Tests.
5. **`importacao/ia.py`:** prompt file, schema, request building, validation, conversion to drafts, the
   `leitura_ia` row, siblings, cost recording, gates. Tests with the fake client.
6. **API endpoints** (`ler-com-ia`, `estimativa-ia`), plus the concurrency guard. Tests.
7. **Corrections on the review screens** (§5.7): `PropostaCalendario` (expandable date list, edit, change unit,
   remove), `PropostaPrograma` (rename, remove, the "conferir" mark), `PropostaTurma` (fields, remove, edit criteria),
   and the `{#each}` keys. Tests.
8. **Upload, paste and the button** (§5.8):
   - `AreaSoltar` formats, Ctrl+V, "Colar texto";
   - the "Ler com IA" button, badge, the model's note, siblings links, the cap dialog;
   - the type in `FilaImportacao`;
   - regenerate types.

   Tests.
9. **The evaluation script** and its first run with real documents; prompt tuning; write up the results.
10. **Docs:** `docs/guia.md` (how to use it) and `docs/servidor.md` (the new settings).

## 9. Later (designed for, not built)

- **Automatic mode:** a setting `importacao_ia_automatica`, off by default. It would call `ler_com_ia` from
  `receber_arquivo` when the classification confidence is below the threshold or the draft is empty, still
  respecting the cap.
- **`.docx`,** if real files keep arriving in it: server-side text extraction with a zip-bomb guard.
- **Adding and reordering rows** on the review screens.
- **The same engine** (`LeitorIA` plus schema plus validation plus drafts plus `leitura_ia`) reused for: topic ↔
  section linking (`vinculo.py`), and the **past-exam bank** (splitting exams into questions and tagging them by
  unit and topic).
- **Import from a Google Docs / Drive link.**

## 10. Open questions

**For Enzo:**

1. **Sibling drafts:** created automatically, or a "Criar rascunho de …" button? (§5.4. Claude's pick, agreed by
   Neon: automatic.)
2. **Success criteria in §6.2:** are those numbers what "it works" means to you?
3. **Model:** OK to use `gemini-3.8-flash` for import (cheaper) and keep `gemini-4-neon` for the tutor?

**Questions that were for Neon, answered on 2026-12-01 and applied:**

4. **Synchronous call vs background job:** synchronous for v1, with the limit lowered to 75 s. Measure in §6.2; if
   calls routinely go above 35–40 s, or locking the phone gets in the way, switch to a thread plus polling.
5. **Where the raw AI result lives:** in its own `leitura_ia` table (§5.6), not inside the draft (changed in the
   second review, §12).
6. **Validation window:** anchored on the semester's midpoint, from −6 to +12 months. Out-of-window dates are kept
   for review; only dates more than 2 years away are dropped.

## 11. Neon's first review (2026-12-01): code findings

Every point was checked against the code before it was applied.

| # | Finding | Where it's applied |
|---|---|---|
| 1 | `criterios` is `list[str]` everywhere; a string would be saved one row per letter | §5.3, §5.5 |
| 2 | Indexer: non-PDF → `return None` → reopened and warned about on every sync | §5.9 |
| 3 | Library viewer and `pagina` endpoint assume PDF | §5.9 |
| 4 | `reprocessar` always calls `abrir_pdf` | §5.2 `pipeline.py` |
| 5 | An unread non-PDF draft would be "pronto" and swept into batch confirm | §5.2 upload (`revisar: true`) |
| 6 | Uncertain topics, exams and events not shown; `{#each}` keyed by date crashes on duplicates | §5.7 |
| 7 | `config.py` reads one level of TOML; the missing-price fallback is the tutor's price, not zero | §5.2 settings |
| 8 | Classes without a unit → `eventos`; fill `ano`; `outros_eventos` gets an optional `unidade` | §5.3, §5.5 |
| — | Lock key `(materia_uid, importacao_id)`; re-check the state before writing | §5.2 |
| — | 15 MB plus base64 goes over 20 MB → 12 MB | §5.2 settings |
| — | Thought parts, `thoughtsTokenCount`, `uso` on errors, OpenAPI `nullable` | §5.2 client, §5.3 |
| — | Cap check with this read's own estimate | §5.2 step 2 |
| — | TXT encodings and binary bytes | §5.2 upload |
| — | Re-upload with any pending sibling; reading again doesn't duplicate siblings | §5.2, §5.4 |
| — | Import list shows the type (siblings) | §5.4, §5.8 |

## 12. Neon's second review (2026-12-01): design changes approved by Enzo

| Change | Why | Where |
|---|---|---|
| **Corrections on the review screen, in v1** | The calendar review showed only counts, so the AI's dates couldn't even be checked. With ~85–90% accuracy, some rows will be wrong: without corrections the only choices are confirming bad data or discarding the read | §2 goal 4, §5.7 |
| **Paste (Ctrl+V and "Colar texto")** | Planning info often arrives as a SIGAA table, a WhatsApp message or a Classroom post; "screenshot → Ctrl+V → Ler com IA" is the easiest path for a friend | §2 goal 2, §5.8 |
| **No `.docx` in v1** | Word and Docs export to PDF; dropping it removes the XML table parsing and the zip-bomb guard | §2 non-goals, §9 |
| **The raw AI result in a `leitura_ia` table** | Keeps the draft holding only draft data; removes the special cases in `contar_pendencias` and `editar`; siblings share one read | §4, §5.6 |
