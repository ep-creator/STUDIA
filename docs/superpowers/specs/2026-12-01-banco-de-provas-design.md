# Past-Exam Bank: importing, cropping, and topic-tagging UFPE exams (design)

> **Date:** 2026-12-01
> **Status:** design for review, not approved yet. No code written.
> **Authors:** Enzo (what and why), Neon (how). Proposals marked *(Neon's call)* are open to change.
> **Related:**
> - [smart import spec](2026-12-01-importacao-com-ia-design.md): the `LeitorIA` engine, background polling, and cost cap reused here;
> - the import pipeline: `_app/backend/estudos/importacao/pipeline.py`, `classificador.py`, `parsers/lista.py`;
> - PDF cutouts: `_app/backend/estudos/recorte.py`;
> - derived progress & review: `_app/backend/estudos/progresso.py`;
> - practice screen: `_app/frontend/src/rotas/Listas.svelte`, `_app/frontend/src/componentes/DetalheQuestao.svelte`.

---

## 1. Intent

Students preparing for UFPE Área II exams study from past exams (`Provas e Gabaritos` — `EE1`, `EE2`, `EE3`, `2Ch`, `Final`), starting from the most recent semester and skipping questions whose topics aren't on the upcoming exam.

Filtering by exam number (`EE1`) alone does not work:
- Across `2021.1`–`2026.1`, Geometria Analítica alternated between **2 units** (`24.1`–`25.2`) and **3 units** (`22.1`, `23.1`, `26.1`), so `EE2` or `EE3` from different years cover different material.
- Topics shift over time (e.g., `EE1 23.1` included matrices and quadratic functions, which are not in `EE1 26.1`).
- `2Ch` and `Final` mix questions from all units in the same exam.

**What this feature does:** lets you drop 1 or all 58 past exam PDFs into a course, splits and crops each question locally (at R$ 0,00), tags each question against the course's **current** topics using batched text-only Gemini calls, and gives you a **Praticar → Provas antigas** view that shows the **most recent matching questions first**, with STUDIA's full study loop (`✓/✗/?`, resolutions, N1–N4 AI tutor, `Hoje → Para revisar`), without polluting regular list/topic progress bars.

Per-subject inside each `materia.db` (not a shared cross-user database), and **no gabaritos** in v1.

---

## 2. Goals, non-goals, anti-goals

**Goals**

1. **Batch local exam import (`R$ 0,00`):** drop 1 to ~60 exam PDFs at once in **Adicionar material**. Rules classify them as `Prova`, parse metadata (`codigo`, `semestre`), split into questions `1..N`, and mark clean exams as `pronto` so **"Confirmar todos sem pendências"** confirms all of them in one click.
2. **Clean PDF cutouts including figures:** extend `recorte.py` to handle `1)`, non-bold headers, `wrapfigure`-indented Question 1, and embedded prism/parallelepiped figures alongside text without clipping.
3. **Batched background AI topic-tagging:** inside **Praticar → Provas antigas**, tag untagged questions against the course's current `topico` tree in batches of ~25 questions per text-only Gemini call, with an upfront cost estimate, background progress, and monthly cap enforcement (`gasto_ia.db` + `teto_rigido`).
4. **Honest syllabus filtering:** questions whose topics aren't in the course's current syllabus are marked **fora da ementa** instead of force-fitted into the closest topic, and hidden by default.
5. **Practice newest-first by unit/topic:** **Praticar → Provas antigas** defaults to the active unit's topics, sorted newest semester first (`26.1` → `25.2` → `25.1` → …), with filters for topic, specific exam, unworked-only, and off-syllabus.
6. **Full STUDIA loop without polluting regular progress:** past-exam questions support `✓/✗/?` markings, saved resolutions, N1–N4 AI help (using the tagged topic's book sections/summaries), and `Hoje → Para revisar` for `✗`/`?`, while staying **out** of `Placar`, `Tópicos`, and `Sessões` progress denominators.
7. **Manual tag overrides:** 1-click add/remove of topic chips on any question, preserved across future AI re-tagging runs.

**Non-goals (v1)**

- Shared cross-user exam bank or importing directly from a Google Drive URL.
- Answer keys (*gabaritos*) pairing or grading.
- Timed mock-exam mode (*simulado*).
- OCR / AI splitting of scanned image-only exam PDFs. In v1, scanned exams with 0 extracted questions (`questoes = []`) stay out of `Praticar` — `propostaVazia` treats them as empty drafts and offers **"Guardar como referência"** into Biblioteca, same as empty exercise lists. *(Neon's call.)*
- Automatic AI topic-tagging on file upload (always explicit click by the user).

**Anti-goals (would make this a failure even if it "works")**

- **Burning the monthly cap on upload:** sending 58 full PDFs to Gemini would cost ~R$ 15–25 and take 30+ minutes.
- **Force-fitting off-syllabus questions:** tagging a matrix question to "Vetores" just because it's the only unit-1 topic available.
- **Polluting regular course progress:** dumping 200 past-exam questions into `topicos()` / `placar()` would turn a student's progress into `"18/220 — falta praticar"`.
- **Clipped figures in cutouts:** cutting off the prism diagram sitting beside Question 1.
- **Wiping manual corrections:** clicking "Classificar com IA" later must not overwrite topic tags the user edited by hand.

---

## 3. Constraints

- **Backend:** FastAPI (single worker) + per-subject SQLite (`materia.db`). Domain mutations use `operacao(con, descricao, pasta)` for undo history (`Histórico`).
- **Existing question infrastructure:** `DetalheQuestao.svelte`, `marcacoes` (`PUT /marcacoes/{questao_id}`), `documento.questao_id`, `recorte.py`, and `agente/contexto.py:_de_questao` all operate on `questao.id`, which today joins `questao → lista (unidade_id NOT NULL) → unidade`.
- **AI client & budget:** `LeitorIA` (`GeminiLeitor`, `LeitorFalso`) in `agente/modelo.py`, `Gasto` (`gasto_ia.db`), `teto_mensal_brl`, `teto_rigido`, `chave_bloqueada`.
- **Cloudflare 100 s cutoff:** tagging ~220 questions takes 8–10 sequential LLM batches (~2–4 minutes total), so tagging **must** run in a background `threading.Thread` with polling, matching `ler-com-ia`.
- **Real benchmark dataset:** 58 real GA exam PDFs (`2021.1`–`2026.1`) in `_dev-provas/geometria-analitica/`, all with extractable LaTeX text, 1–2 pages, 3–6 questions each, including `1.`, `1)`, non-bold headers, and `wrapfigure` diagrams.

---

## 4. Approaches considered

### A. Local splitting + cropping (`R$ 0`) + batched text-only AI topic-tagging + `lista` (`tipo='prova'`) + `questao_topico` *(Chosen)*

Exams reuse `lista` (with `tipo='prova'`, nullable `unidade_id`, `semestre`) and `questao`, adding a question-level `questao_topico` join table. PyMuPDF handles classification, splitting, and figure-safe cutouts locally. Text-only Gemini batches tag ~25 questions at a time in the background. Regular `progresso.py` and `marcacoes.py` keep filtering to `l.unidade_id IS NOT NULL` (`tipo = 'lista'`), isolating past exams from course progress while keeping markings, cutouts, resolutions, tutor, and `Para revisar` working naturally.

- **For:** Pixel-perfect embedded diagrams; instant R$ 0 upload of all 58 PDFs; ~R$ 0,50–1,50 total to tag ~220 questions; reuses 90% of `DetalheQuestao`, `recorte`, `marcacoes`, `LeitorIA`, and `gasto_ia.db`.
- **Against:** Requires rebuilding `lista` in migration `0009` to make `unidade_id` nullable, and upgrading `recorte.py` for non-bold / `1)` / `wrapfigure` layouts.

### B. Fully rule-based topic matching (`vinculo.py`)

Same schema and local splitting as A, but matching question text to topic titles via TF-IDF / normalized word overlap.

- **For:** Free and instant.
- **Against:** Math exam questions rarely contain the syllabus topic name (e.g., `v ∧ (1, −1, 1) = (2, 1, −1)` never says *"Produto vetorial"*), producing noisy or empty tags. Rejected.

### C. Per-exam inline PDF reading with Gemini

Send each PDF inline to Gemini to both transcribe Markdown questions and tag topics in one step.

- **For:** No local exam splitter needed.
- **Against:** Costs ~R$ 15–25 and takes 30+ minutes for 58 exams, plus Markdown transcription loses embedded geometric diagrams. Rejected.

---

## 5. Design

### 5.1 Data model: migration `0009_provas_antigas.sql`

Past exams belong to the **course**, not a single unit (`unidade_id` must be nullable, since `2Ch`/`Final` span units and historical `EE2`/`EE3` don't map 1:1 to current units).

```sql
PRAGMA foreign_keys = OFF;

CREATE TABLE lista_nova (
    id INTEGER PRIMARY KEY,
    codigo TEXT NOT NULL,
    titulo TEXT NOT NULL,
    unidade_id INTEGER REFERENCES unidade (id) ON DELETE RESTRICT,
    tipo TEXT NOT NULL DEFAULT 'lista' CHECK (tipo IN ('lista', 'prova')),
    semestre TEXT,                              -- ex.: '2026.1' (ordenável do mais recente)
    fonte_id INTEGER REFERENCES fonte (id) ON DELETE SET NULL,
    liberacao TEXT NOT NULL DEFAULT 'auto' CHECK (liberacao IN ('auto', 'aberta', 'travada')),
    ordem INTEGER NOT NULL,
    origem TEXT NOT NULL CHECK (origem IN ('importado', 'manual', 'agente', 'migrado'))
);

INSERT INTO lista_nova (id, codigo, titulo, unidade_id, fonte_id, liberacao, ordem, origem)
SELECT id, codigo, titulo, unidade_id, fonte_id, liberacao, ordem, origem FROM lista;

DROP TABLE lista;
ALTER TABLE lista_nova RENAME TO lista;
CREATE INDEX idx_lista_tipo_semestre ON lista (tipo, semestre DESC);

ALTER TABLE questao ADD COLUMN fora_ementa INTEGER NOT NULL DEFAULT 0 CHECK (fora_ementa IN (0, 1));
ALTER TABLE questao ADD COLUMN topicos_classificados_em TEXT;

CREATE TABLE questao_topico (
    questao_id INTEGER NOT NULL REFERENCES questao (id) ON DELETE CASCADE,
    topico_id INTEGER NOT NULL REFERENCES topico (id) ON DELETE CASCADE,
    confianca REAL CHECK (confianca BETWEEN 0 AND 1),
    origem TEXT NOT NULL CHECK (origem IN ('agente', 'manual')),
    PRIMARY KEY (questao_id, topico_id)
);
CREATE INDEX idx_questao_topico_topico ON questao_topico (topico_id);

PRAGMA foreign_key_check;
PRAGMA foreign_keys = ON;
```

Notes:
- `topicos_classificados_em IS NULL` cleanly distinguishes **untagged** questions from AI-classified **off-syllabus** questions (`topicos_classificados_em IS NOT NULL AND fora_ementa = 1`).
- Regular `listas.listar(con, unidade_id)` continues to query `WHERE l.unidade_id = ?`, which automatically excludes all `prova` rows (`unidade_id IS NULL`).
- Check how `db/conexao.py` runs SQL migrations (whether `executescript` commits or needs explicit transaction handling with `PRAGMA foreign_keys = OFF`) and follow the pattern of `0003`/`0006`.

---

### 5.2 Classifier, local exam parser, and batch import (`classificador.py`, `parsers/prova.py`, `pipeline.py`)

**Classifier (`classificador.py`):**
- Keep existing `_TITULO_PROVA` and `_PONTUACAO` signals, and add:
  - UFPE exam header phrases in the top ~10 lines: `exercicio de verificacao`, `exercicio escolar`, `segunda chamada`, `exame final`, or `aluno(a)` + `turma` together (`+2`);
  - filename hints (`nome_arquivo`, normalized): `^(?:ee\d|p\d|2ch|final|\d+ava|\d+a? exercicio|prova|exame|segunda chamada)` (`+2`);
  - numbered questions (`1.`, `1)`, `Questão 1`) when combined with exam title/filename hints, while ensuring `"lista de exercicios"` keeps winning for regular lists.
- Verify against all 58 PDFs in `_dev-provas/geometria-analitica/` that **58/58** classify as `"prova"`.

**Exam parser (`estudos/importacao/parsers/prova.py`):**
- **Metadata (`semestre`, `codigo`, `titulo`):**
  - `semestre` (`"YYYY.S"`): extracted from filename (`26.1`, `2026.1`, `2026_1`, `26-1`) first; fallback to header date (`6 de abril de 2026` → months 1–7 map to `.1`, 8–12 map to `.2`, or `YYYY.S` in title text). If missing, `semestre = None` (`revisar: true`).
  - `codigo`: normalized short label such as `EE1 26.1`, `EE2 26.1`, `EE3 26.1`, `2Ch 26.1`, `Final 26.1`, preserving turma/variant suffix when present (`EE1 21.1 (A)`, `EE1 23.2 (Es P1 e P9)`).
  - `titulo`: full readable title (e.g., `"EE1 26.1"` or header line if descriptive).
- **Question splitting (`_extrair_questoes`):**
  - Inspect lines from PyMuPDF blocks across pages 1..N sorted by `(page, y0, x0)` *(important for `wrapfigure`, where PyMuPDF may emit the figure caption/labels before or interleaved with Question 1)*.
  - Match question starts `1..N` sequentially (`n == len(questoes) + 1`) at line start: `^\s*(?:quest[ãa]o\s+)?(\d{1,2})\s*[.)]\s*(.*)$` (accepting `1)(2,5)`, `1. a)`, `5)EXTRA`, bold or non-bold, and `x0` up to `wrapfigure` column start ~280 pt when `n == 1`, rejecting mathematical lines/fractions/numbered sub-items by sequential numbering + top/bottom-of-line checks).
  - Collect each question's `pagina_pdf` (where its header appears) and cleaned text (`enunciado_md`, passed through `limpar_texto`) up to the next question or end of document. The stored `enunciado_md` is what gets sent to the AI topic-tagger and shown in previews/tutor context.
- **Draft shape & confirmation (`pipeline.py`):**
  - `_propor_prova(doc, nome)`: `{"codigo": str, "titulo": str, "semestre": str | None, "questoes": [{"rotulo": str, "pagina_pdf": int, "enunciado_md": str}], "avisos": [str], "revisar": not questoes or semestre is None}`.
  - `propostaVazia('prova', p)` returns a message when `questoes` is empty (so scanned/unparseable PDFs offer **"Guardar como referência"** into Biblioteca rather than confirming empty exams into `Praticar`).
  - Clean exams (questions found + semester known) have `pendencias == 0` → `pronto` in `FilaImportacao` → **"Confirmar todos sem pendências"** confirms all 58 at once.
  - `_aplicar_prova(op, proposta, fonte_id, resumo)`: creates or updates `lista` (`tipo='prova'`, `unidade_id=None`, `semestre=proposta['semestre']`, `liberacao='aberta'`, `fonte_id=fonte_id`, matching by `(codigo, tipo='prova')` if re-imported), and calls `listas.sincronizar_questoes` (preserving `questao.id`, markings, and manual topic tags on re-import).

---

### 5.3 PDF cutouts (`recorte.py`)

Exam PDFs differ from textbooks in four ways observed in the 58 GA files (`EE1 21.1 (A).pdf`, `EE1 21.2.pdf`, `Final 23.2.pdf`, `EE1 26.1.pdf`):
1. Labels use `1)` or `1)(2,5)` as well as `1.`.
2. Labels are often **non-bold** (`bold=False`).
3. Question 1 may be indented to the right (`x0 = 140..265 pt`) beside a left-aligned `wrapfigure` prism/parallelepiped, while Question 2+ starts at the left margin (`x0 = 57..125 pt`).
4. Figures (both raster images and vector drawings) sit alongside the question text, outside text `spans`.

**Changes to `recorte.py`:**
- Keep existing `rotulos()` / strict bold `N.` behavior intact as the primary path for **textbooks** (so no textbook regressions).
- Add an exam-friendly fallback when `rotulos()` finds no matching target label in `recortar()` (or an explicit `modo_prova=True` used by `GET /questoes/{questao_id}/recorte` when `l.tipo == 'prova'`):
  - Match `^\s*(?:quest[ãa]o\s+)?(\d{1,3})\s*[.)]` regardless of bold flag, preferring labels that form an increasing sequence `1, 2, 3…` and ignoring indented sub-items/formula numbers when a left-margin or `Q1`-wrapfigure header exists.
  - In `_area()` for single-column exam PDFs:
    - Do not assume `duas_colunas` just because Question 1 is indented (`x0 >= meio - 10` next to a `wrapfigure`) — check if multiple labels sit on the right column vs only Q1 next to a figure/drawing.
    - When computing `esquerda`, `direita`, and `fim` for a question slice `[y_ini, y_fim]`, include bounding boxes of **images** (`pagina.get_image_info()`) and **vector drawings** (`pagina.get_drawings()`) that vertically overlap the question band `[y_ini - 10, y_fim]`, clamped to page margins. That keeps left- or right-aligned prism/parallelepiped diagrams inside the cutout.
- Verify on a visual sample across `EE1 26.1.pdf`, `EE1 21.1 (A).pdf`, `EE1 21.2.pdf`, and `Final 23.2.pdf`.
- **Cutout fallback in `DetalheQuestao.svelte`** *(Neon's call)*: when a text-split past-exam question fails `recorte.py` cropping (`404` from `/questoes/{id}/recorte`), `DetalheQuestao.svelte` falls back to rendering the exam's page image via `GET /api/materias/{uid}/fontes/{lista.fonte_id}/pagina/{questao.pagina_pdf || 1}` (plus the existing "Abrir PDF" link) alongside any extracted text.

---

### 5.4 Batched background AI topic-tagging (`estudos/provas/classificar.py`)

**Settings (`config.py` and `config.toml` under `[importacao]` or a new `[provas]` section)** *(Neon's call)*:
- `provas_ia_modelo`: default `"gemini-4-neon"` (validated in `carregar_settings` to exist in `[agente.precos]`). Real evaluation (§6.2) compares `gemini-4-neon` vs `gemini-3.8-flash` on GA questions so we only pay Neon prices if Flash actually loses accuracy on math topics.
- `provas_ia_lote`: default `25` questions per request.
- `provas_ia_tempo_limite_s`: default `120` s per batch.

**What is sent per batch (`estudos/provas/prompts/classificar_provas.md`):**
- **System prompt:**
  - Course name and the full list of current course topics: `id | Unidade N (título) | Tópico (e subtópicos)`.
  - Rules: assign `1` to `3` `topico_ids` that directly match what the question tests. If a question tests content **not covered** by any topic in the list (e.g. a different syllabus unit or removed topic), return `"topico_ids": []` and `"fora_ementa": true` — **never** force-fit into a loosely related topic. Mark `confianca: "baixa"` when ambiguous.
- **User content:** JSON/text list of up to `25` questions: `{questao_id, prova, numero, enunciado}` (text-only; no PDFs sent).
- **OpenAPI 3.0 `responseSchema`:**
  ```json
  {
    "type": "OBJECT",
    "properties": {
      "classificacoes": {
        "type": "ARRAY",
        "items": {
          "type": "OBJECT",
          "properties": {
            "questao_id": {"type": "INTEGER"},
            "topico_ids": {"type": "ARRAY", "items": {"type": "INTEGER"}},
            "fora_ementa": {"type": "BOOLEAN"},
            "confianca": {"type": "STRING", "enum": ["alta", "baixa"]}
          },
          "required": ["questao_id", "topico_ids", "fora_ementa", "confianca"]
        }
      }
    },
    "required": ["classificacoes"]
  }
  ```

**Selection, execution, and safety:**
- **Which questions enter the job:**
  - When `reclassificar = false` (default): questions in `tipo='prova'` lists with `topicos_classificados_em IS NULL` and no `'manual'` rows in `questao_topico`.
  - When `reclassificar = true`: all questions in `tipo='prova'` lists **except** those that already have at least one `origem = 'manual'` row in `questao_topico`.
- **Upfront gates (synchronous on `POST`):**
  - No `topico` rows in the course yet → answer `sem_topicos` (nothing spent).
  - No untagged questions matching the filter → answer `nada_para_classificar` (nothing spent).
  - No Gemini key → `sem_chave`; monthly cap check using the total estimated cost across all batches (`total_mes + estimativa > teto_mensal_brl`) → `teto_atingido` (with `teto_rigido`) or `confirmar` (until `confirmado=true`).
- **Background execution (`threading.Thread`, keyed by `materia_uid` under a `threading.Lock`):**
  - Opens its own `conectar(materia.db)`.
  - Loops over batches of `25` questions. Before each batch: if `teto_rigido` and `total_mes + batch_est > teto_mensal_brl`, stop cleanly and report partial progress (`motivo="teto_atingido"`).
  - Calls `LeitorIA.ler_json(...)`, **immediately records real cost** in `gasto_ia.db` (even if validation fails), validates returned `questao_id` ∈ batch and `topico_id` ∈ course topics (ignoring invalid IDs with a warning; if `topico_ids` ends up empty when `fora_ementa=false`, leave `topicos_classificados_em = NULL` so it stays untagged rather than silently hidden), and commits that batch to `questao` + `questao_topico` (`origem='agente'`). Committing batch-by-batch ensures partial progress survives a mid-run network error or cap stop.
  - Note: AI tagging writes directly (outside `operacao` undo history, matching `leitura_ia`), whereas manual edits in the UI use `operacao` so they can be undone with Ctrl+Z.

---

### 5.5 Integration with progress, markings, review, and AI tutor

1. **Markings & Scoreboard (`repos/marcacoes.py`, `api/marcacoes.py`, `marcacoes.svelte.ts`):**
   - `marcacoes.placar(con, unidade_id)` and `marcacoes.estados(con, unidade_id)` stay scoped to `WHERE l.unidade_id = ?` (`tipo='lista'`).
   - `api/marcacoes.py:definir`: use `LEFT JOIN unidade` / handle `questao["unidade_id"] is None`. When `unidade_id IS None` (a past exam), skip `placar` and return `{"placar": None}` (`Marcado.placar: Placar | None`). Also adjust undo description to `"Marcar questão EE1 26.1 #1 como ..."`.
   - `marcacoes.svelte.ts`: only update `estadoMateria.painel.placar = r.placar` when `r.placar !== null` (otherwise a past-exam marking would overwrite the unit's scoreboard with `null`!).
   - `painel.marcacoes`: either keep `painel.marcacoes` strictly for the active unit's lists and let `/provas` return past-exam markings (updating a shared map or `provas` state on `marcar`), OR include past-exam markings in `painel.marcacoes` keyed by `questao_id` (since `questao_id` is unique across `questao`, `marcacoes.estados` with `l.unidade_id = ? OR l.tipo = 'prova'` lets `marcaDe(id)` and optimistic UI in `marcacoes.svelte.ts` work with zero duplication!). *(Neon's call: include `l.tipo = 'prova'` in `painel.marcacoes` so `marcaDe()` / `marcar()` works seamlessly across `Hoje → Para revisar` and `Praticar`.)*

2. **Progress & `Hoje → Para revisar` (`progresso.py`):**
   - `_questoes()`, `sessoes()`, `topicos()`, `pagina_topico()`, `indice()` keep their existing `JOIN unidade u ON u.id = l.unidade_id` — since exams have `unidade_id IS NULL`, **zero** past-exam questions enter regular list progress, session counts, or topic mastery calculations.
   - `revisar(con)` (`Hoje → Para revisar`): union `err`/`dub` questions from regular lists **and** from `tipo='prova'` lists. Group past-exam questions by **`(lista_id, unidade_da_questao)`** (where `unidade_da_questao` is the lowest unit number of the question's tagged `questao_topico` rows, or `None` if untagged/off-syllabus), so a multi-unit `2Ch`/`Final` exam puts Unit 1's missed question in Unit 1 and Unit 3's in Unit 3. Add `eh_prova: bool` to `GrupoRevisar` and make `GrupoRevisar.unidade: int | None`. *(Neon's call.)*
   - In `Hoje.svelte`: display `g.unidade === null` groups (untagged/off-syllabus exam questions) directly in the visible `Para revisar` block (never passing `null` to `nomeUnidade()`).
   - In `Hoje.svelte` & `rota.ts`: add optional `aba?: 'listas' | 'provas'` query param to `rota.ts`; when clicking a past-exam item in `Para revisar`, navigate with `unidade: g.unidade ?? dados.unidade ?? painel.unidade_atual ?? 1` so the URL always has a valid numeric unit, and `Listas.svelte` opens the `Provas antigas` tab on that `questao_id` (automatically adjusting the filter scope if the requested question is untagged or off-syllabus).

3. **AI Tutor (`agente/contexto.py`):**
   - `_de_questao`: change `JOIN lista` label when `l.tipo == 'prova'` from `[Lista ...]` to `[Prova EE1 26.1 #1]`.
   - `_secao_da_lista`: for a `prova` question (which has no `lista_secao` or `lista_topico`), resolve the primary book section via `questao_topico → topico_secao` (preferring `confirmado DESC, confianca DESC`), and fall back to searching `enunciado_md` across the book if untagged.

---

### 5.6 API routes (`api/provas.py` + `api/respostas.py`)

- `GET /api/materias/{uid}/provas` *(Neon's call: return all past exams and questions for the subject with no server-side filter params; ~220 questions across 58 exams is ~40 KB, giving instant client-side filtering and exact counts.)*
  - Returns:
    - `provas`: list of exams ordered by `coalesce(semestre, '') DESC, codigo, id` (each with `id, codigo, titulo, semestre, fonte_id, questoes: [{id, rotulo, ordem, enunciado_md, pagina_pdf, topicos: [{id, titulo, unidade, origem, confianca}], fora_ementa, classificada}]`).
    - `pendentes_classificacao`: count of untagged questions across all exams.
    - `total_questoes`: total past-exam questions in the course.
- `PUT /api/materias/{uid}/provas/questoes/{questao_id}/topicos`
  - Body: `{"topico_ids": [int], "fora_ementa": bool}`.
  - Inside `ctx.acao(...)` (undoable): verifies `questao_id` belongs to a `prova` list, replaces its `questao_topico` rows with `origem='manual'`, updates `fora_ementa` and sets `topicos_classificados_em` if null. Returns updated question tags.
- `GET /api/materias/{uid}/provas/classificacao/estimativa`
  - Query param: `reclassificar: bool = False`.
  - Returns `{"questoes": int, "lotes": int, "custo_estimado_brl": float, "pode": bool, "motivo": str | None}` (`sem_topicos`, `nada_para_classificar`, `sem_chave`, `teto_atingido`).
- `POST /api/materias/{uid}/provas/classificacao`
  - Body: `{"reclassificar": bool = False, "confirmado": bool = False}`.
  - Runs fast gates synchronously (`200` with `estado="pronto"` and `motivo` if blocked/confirm needed), otherwise starts background thread and returns `202` (`{"estado": "classificando", ...}`). Second `POST` while running → `409`.
- `GET /api/materias/{uid}/provas/classificacao`
  - Returns `{"estado": "nenhuma" | "classificando" | "pronto" | "erro", "lote_atual": int, "total_lotes": int, "classificadas": int, "total_questoes": int, "custo_brl": float, "avisos": [str], "erro": str | None, "motivo": str | None}`.

---

### 5.7 Frontend (`Importacao`, `Praticar`, `Hoje`)

1. **`PropostaProva.svelte` & `Importacao.svelte`:**
   - Displays `codigo` (editable text input), `semestre` (editable `YYYY.S` input, marked `conferir` if missing), and the list of split questions (`1.`, `2.`, … with a short preview of `enunciado_md` and `p. N`).
   - Allows removing a false-positive split question if needed.
   - Because clean exams have `pendencias == 0`, dropping 58 PDFs fills the queue with green `pronto` rows ready for 1-click **"Confirmar todos sem pendências"**.

2. **`Listas.svelte` (Praticar) → `[ Listas ] [ Provas antigas ]`:**
   - Top sub-navigation inside **Praticar** switches between regular exercise `Listas` and `Provas antigas` (driven by URL query `?aba=provas` in `rota.ts` so links/back-button/refresh work).
   - **Untagged banner** (shown when `pendentes_classificacao > 0` or `reclassificar` is offered cleanly in a subtle secondary action):
     - Shows `"{N} questões sem tópico · [Classificar com IA] ≈ R$ X,XX"`.
     - If course has no topics yet: `"Importe ou crie o programa da matéria antes de classificar as provas."`
     - While running: `"Classificando lote 3 de 9 (75/220 questões)…"` (polling every 2 s, resumes if you navigate away and back).
     - Reuses the exact `teto_atingido` / `confirmar` / `sem_chave` flow.
   - **Filter bar (client-side over `/provas`):**
     - Topic scope selector: `Todos os tópicos da Nª unidade` (default, matches the active `painel.unidade`'s topics), any specific topic in that unit, `Sem tópico` (bypasses unit; shows `classificada === false`), or `Todas as unidades` (bypasses unit; shows all in-syllabus classified questions);
     - `Incluir fora da ementa` checkbox: additive (`OR q.fora_ementa === true`), bypassing the unit filter so off-syllabus questions actually appear when checked;
     - Exam selector (`Todas as provas` or a specific exam like `Final 26.1`): filters within the active topic/unit scope (switching topic scope to `Todas as unidades` shows the entire exam);
     - `Só não feitas` checkbox: hides marked or student-resolved questions.
   - **Exam & question layout:**
     - Left/top list grouped by exam, ordered **newest semester first** (`2026.1` → `2021.1`), showing exam code + question pills (`1 ✓`, `2 ✗`, `3`, …).
     - Right/detail pane renders `DetalheQuestao.svelte` (with `daLista = true` cutout path via `/questoes/{id}/recorte` and full-page PNG fallback on 404, plus `✓ Acertei`, `✗ Errei`, `? Dúvida`, `Próxima ›`, `Sua resolução`, `Ajuda da IA N1–N4`, `Resumo`, `Fórmulas`).
     - Directly above the cutout in the past-exam view: compact **topic chips** (`[ Vetores × ] [ Bases × ]  + tópico` dropdown, plus `fora da ementa` badge if applicable) for 1-click manual adjustments.

3. **`Hoje.svelte` & `rota.ts`:**
   - Past-exam items in **Para revisar** display e.g. `EE1 26.1 · 1` (tagged with a subtle `prova` label) and link to `#/m/{uid}/u/{u}/listas/{questao_id}?aba=provas` (with `u = g.unidade ?? dados.unidade ?? painel.unidade_atual ?? 1`).

---

## 6. Testing and real-data evaluation

### 6.1 Automated tests (no network)

- **Migration `0009`:** applies cleanly on an existing `materia.db` with regular `lista`, `questao`, `marcacao`, `sessao_questao`, and `documento` rows; preserves all foreign keys; allows `unidade_id = NULL` only cleanly.
- **Classifier & `parsers/prova.py` on all 58 real GA PDFs** (guarded if `_dev-provas/geometria-analitica/` exists, mirroring `pdfs_sinteticos.py` + synthetic unit tests always running in CI):
  - 58/58 classify as `"prova"`;
  - 58/58 extract valid `semestre` (`"2021.1"`..`"2026.1"`), distinct `codigo`, and `>= 3` questions.
- **Cutouts (`recorte.py`):**
  - Synthetic PDFs + real outlier layouts (`1)`, non-bold headers, `wrapfigure`-indented Q1, overlapping drawing/image bounds) produce valid PNGs whose bounding box includes the side figure.
- **Batched AI tagger (`LeitorFalso`):**
  - Splits 60 questions into 3 batches (`25 + 25 + 10`), updates `lote_atual`/`classificadas`, records real cost per batch in `gasto_ia.db`.
  - Unknown `questao_id` or `topico_id` ignored safely; `fora_ementa=True` stored cleanly; `origem='manual'` tags **never** overwritten on `reclassificar=True`.
  - `teto_rigido` stops cleanly between batches without wiping earlier batches; `sem_topicos` / `sem_chave` / `confirmar` gates work without calling Gemini; `409` on concurrent run per `materia_uid`.
- **Progress & markings isolation:**
  - Confirming a 5-question past exam and marking `ok`/`err`/`dub` does **not** change `placar`, `topicos()` totals, or `sessoes()`, returns `placar: None` from `PUT /marcacoes/{id}`, **does** surface `err`/`dub` in `revisar()`, and `_de_questao` uses `[Prova …]` + book section via `questao_topico`.
- **Frontend:**
  - `PropostaProva.svelte` editing `codigo`/`semestre`;
  - `Listas.svelte` tab switching (`Listas` ↔ `Provas antigas`), newest-first ordering, topic/unworked filters, untagged banner + background polling + cap confirm, manual topic chip add/remove, and `marcar()` preserving `painel.placar` when `r.placar === null`.

### 6.2 Real-AI evaluation (`python -m estudos.avaliacao provas-ia`, manual, marked `gemini`)

Run against a small hand-verified ground-truth set from the GA PDFs (`EE1 26.1`, `EE2 26.1`, `EE3 26.1`, `Final 26.1`, and `EE1 23.1` which has off-syllabus matrices/quadratics) using **Enzo's actual GA topics**, comparing **`gemini-4-neon`** vs **`gemini-3.8-flash`**:
- Target: `>= 90%` primary topic recall on in-syllabus questions, **zero** force-fitted tags on off-syllabus `EE1 23.1` matrix/quadratic questions (`fora_ementa = true`), and measure cost/latency per 25-question batch to decide whether `provas_ia_modelo` defaults to `gemini-3.8-flash` or `gemini-4-neon`.

---

## 7. Implementation outline (for the plan)

1. Migration `0009_provas_antigas.sql`, `modelos.py`, and `repos/listas.py` + `repos/provas.py` (`questao_topico`).
2. `classificador.py` + `parsers/prova.py` + `pipeline.py` (`_propor_prova`, `_aplicar_prova`) + verification across all 58 GA PDFs.
3. `recorte.py` exam mode + figure-aware bounds.
4. `progresso.py`, `repos/marcacoes.py`, `api/marcacoes.py`, and `agente/contexto.py` isolation & review/tutor integration.
5. `estudos/provas/classificar.py` + prompt `classificar_provas.md` + `config.py`/`config.toml` settings.
6. `api/provas.py` + `api/respostas.py` + regenerate `tipos.gerados.ts`.
7. Frontend: `PropostaProva.svelte` + `Importacao.svelte`, `marcacoes.svelte.ts`, `Listas.svelte` (`Provas antigas` tab, filters, tagging banner, topic chips), `Hoje.svelte` & `rota.ts`.
8. Real-AI evaluation (`avaliacao/provas_ia.py`) comparing `gemini-4-neon` vs `gemini-3.8-flash` on the 5 sample GA exams.

---

## 8. Later (out of v1)

- **Answer keys (*gabaritos*):** pairing `Gab_Prova*.pdf` / `.png` with imported exams (matching `resposta` tab in `DetalheQuestao`).
- **Scanned image-only exams:** optional AI transcription/splitting fallback for PDFs with no embedded text.
- **Timed mock exam mode (*simulado*):** picking N matching questions or a whole past exam with a timer and delayed reveal.
- **Shared course catalog:** pre-split/pre-tagged UFPE Área II exam bank so multiple students don't re-upload or re-tag the same public exams.
