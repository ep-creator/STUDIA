# Banco de Provas — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build STUDIA's per-subject Past-Exam Bank (*Banco de Provas*): batch local import and question-splitting of UFPE exam PDFs (`R$ 0,00`), figure-safe PDF cutouts, batched background text-only Gemini topic-tagging with cost/cap controls and off-syllabus detection, and a **Praticar → Provas antigas** newest-first practice flow integrated with `✓/✗/?`, resolutions, N1–N4 AI tutor, and `Hoje → Para revisar` without polluting regular list/topic/scoreboard progress.

**Architecture:** Reuse `lista` (`tipo='prova'`, nullable `unidade_id`, `semestre`) and `questao` (adding `fora_ementa`, `topicos_classificados_em`) plus a new `questao_topico` table in per-subject `materia.db`. PyMuPDF handles classification, splitting, and figure-safe cropping locally. Batched text-only `LeitorIA` calls tag ~25 questions/request in a background `threading.Thread` (keyed by `materia_uid`, recording real costs per batch in `gasto_ia.db`). Regular progress/scoreboard queries stay scoped to `l.unidade_id IS NOT NULL`, isolating past exams from course progress denominators.

**Tech Stack:** Python 3.13, FastAPI, SQLite3, PyMuPDF (`pymupdf`), pytest (`_app\backend\.venv\Scripts\pytest.exe`); Svelte 5 (runes), TypeScript, Vite, Vitest (`npm run check`, `npm test`, `npm run build`, `npm run tipos` in `_app\frontend`).

**Spec:** [2026-12-01-banco-de-provas-design.md](../specs/2026-12-01-banco-de-provas-design.md)

**Global Constraints:**
- Per-subject `materia.db` only (no shared cross-user DB); no answer keys (*gabaritos*); no auto-tagging on upload; scanned 0-question exam PDFs stay out of `Praticar` via `propostaVazia` ("Guardar como referência").
- All automated tests must run with zero network and zero Gemini spend (using `LeitorFalso` and synthetic PDFs; real-PDF tests over `_dev-provas/geometria-analitica/` are guarded with `@pytest.mark.skipif` when the gitignored folder is absent).
- User-initiated mutations use `operacao(con, descricao, pasta)` (undoable); AI topic-tagging writes directly per batch outside `operacao` (matching `leitura_ia`) while recording every batch's real cost in `gasto_ia.db`.
- Windows verification commands:
  - Backend: `.\.venv\Scripts\pytest.exe` (cwd `_app\backend`)
  - Frontend: `npm run check && npm test && npm run build` (cwd `_app\frontend`)

**Review Focus (top 5 failure modes pinned to tests):**
1. **SQLite FK-safe table rebuild:** `db/conexao.py:aplicar_migracoes` runs SQL inside `with transacao(con):`, where `PRAGMA foreign_keys = OFF` is silently ignored by SQLite. `aplicar_migracoes` must disable `PRAGMA foreign_keys = OFF` *before* `with transacao(con):`, run `PRAGMA foreign_key_check` before commit, and re-enable `PRAGMA foreign_keys = ON` in `finally:` → pinned to Task 1 `test_migracao_0009_preserva_dados_e_fks`.
2. **Classifier confidence ≥ 0.75 for 1-click batch confirm:** `pipeline.py:345` sets `classificacao.revisar = confianca < 0.75`. Because exam PDFs have `numeradas >= 3`, `pontos["lista"]` gets `1.0`, so `pontos["prova"]` must reach `>= 4.0` (`(4-1)/4 = 0.75`) on clean UFPE exams so `pendencias == 0` → pinned to Task 2 `test_58_provas_ga_reais`.
3. **Figure-safe cutouts & `wrapfigure` Q1:** `recorte.py` in exam mode must allow non-bold `N)` / `1)(2,5)`, not trigger `duas_colunas` solely from an indented `wrapfigure` Q1, and expand `esquerda`/`direita`/`fim` to cover overlapping `get_image_info()` and `get_drawings()` bounding boxes → pinned to Task 3 `test_recorte_prova_wrapfigure_e_figura`.
4. **Progress isolation, null-placar guard & duplicate Svelte keys:** `PUT /marcacoes/{id}` returns `placar: None` for past exams and `marcacoes.svelte.ts` must guard `if (r.placar)` so it never overwrites `painel.placar`; `progresso.py:revisar()` groups past-exam misses by `(lista_id, unidade_da_questao)`, so `Hoje.svelte` MUST key `{#each}` by `` `${g.lista_id}-${g.unidade ?? 'sem'}` `` (never `g.lista_id`) and never pass `null` to `nomeUnidade()` → pinned to Task 4 & Task 8 tests.
5. **Batched AI tagger safety & manual-tag preservation:** Per-batch commit & cost recording, `teto_rigido` stop between batches without wiping earlier batches, `origem='manual'` never overwritten on `reclassificar=True`, invalid `questao_id`/`topico_id` ignored safely, empty `topico_ids` with `fora_ementa=False` left untagged (`topicos_classificados_em = NULL`), `409` concurrent lock per `materia_uid` → pinned to Task 5 & Task 6 tests.

---

## File Structure Map

### Backend (`_app/`)
- Create: `_app/backend/estudos/db/migracoes/0009_provas_antigas.sql` — rebuilds `lista` (`unidade_id` nullable, `tipo`, `semestre`), adds `questao.fora_ementa` + `topicos_classificados_em`, creates `questao_topico`.
- Modify: `_app/backend/estudos/db/conexao.py` — safe `PRAGMA foreign_keys = OFF` outside migration transaction + `PRAGMA foreign_key_check`.
- Modify: `_app/backend/estudos/modelos.py` — `TIPOS_LISTA`, `ORIGENS_QUESTAO_TOPICO`, updated `Lista` and `Questao` dataclasses.
- Modify: `_app/backend/estudos/repos/listas.py` — supports `unidade_id: int | None`, `tipo`, `semestre`, and `fora_ementa` bool conversion.
- Create: `_app/backend/estudos/repos/provas.py` — CRUD/query helpers for past exams, `questao_topico`, manual overrides, and AI tag application.
- Modify: `_app/backend/estudos/importacao/classificador.py` — uses `nome_arquivo` and UFPE exam headers to score `prova >= 4.0`.
- Create: `_app/backend/estudos/importacao/parsers/prova.py` — local PyMuPDF exam metadata (`codigo`, `titulo`, `semestre`) and sequential question splitter (`1..N`).
- Modify: `_app/backend/estudos/importacao/pipeline.py` — `_propor_prova`, `_aplicar_prova`, and `AND tipo = 'lista'` guards in list/book matching.
- Modify: `_app/backend/estudos/recorte.py` — exam-mode label detector (`N)`, non-bold, `wrapfigure` Q1) and figure/drawing-aware bounds.
- Modify: `_app/backend/estudos/api/rag.py` — passes `modo_prova=(tipo == "prova")` to `recortar_em`.
- Modify: `_app/backend/estudos/repos/marcacoes.py` — `estados()` includes past-exam markings (`OR l.tipo = 'prova'`), `placar()` stays unit-scoped.
- Modify: `_app/backend/estudos/api/marcacoes.py` — returns `placar: None` when marking a `unidade_id IS NULL` question.
- Modify: `_app/backend/estudos/progresso.py` — keeps `_questoes()` unit-scoped; `revisar()` unions past-exam `err`/`dub` grouped by `(lista_id, unidade)`.
- Modify: `_app/backend/estudos/agente/contexto.py` — `[Prova ...]` header, `_secao_da_questao` via `questao_topico → topico_secao`, and `Prova` formatting in `_geral`.
- Modify: `_app/backend/estudos/config.py` & `_app/config.toml` — `[provas]` (`ia_modelo`, `ia_lote`, `ia_tempo_limite_s`).
- Create: `_app/backend/estudos/provas/__init__.py` & `estudos/provas/classificar.py` & `estudos/provas/prompts/classificar_provas.md` — batched text-only AI topic tagger.
- Create: `_app/backend/estudos/api/provas.py` — REST routes for `/api/materias/{uid}/provas*` + background thread manager.
- Modify: `_app/backend/estudos/api/respostas.py` — updates `Marcado`/`GrupoRevisar` and adds OpenAPI schemas for `/provas*` + `Lista` fields.
- Modify: `_app/backend/estudos/main.py` — registers `provas.router`.
- Create: `_app/backend/estudos/avaliacao/provas_ia.py`, `gabaritos/provas_ga.toml`, `tests/test_avaliacao_provas_ia.py` & Modify: `estudos/avaliacao/__main__.py` — manual `provas-ia` model benchmark.

### Backend Tests (`_app/backend/tests/`)
- Modify: `test_schema.py`, `test_openapi_tipado.py`
- Create: `test_provas_repo.py`, `test_prova_parser.py`, `test_recorte_prova.py`, `test_provas_integracao.py`, `test_provas_classificar.py`, `test_api_provas.py`, `test_avaliacao_provas_ia.py`

### Frontend (`_app/frontend/src/`) & Docs (`docs/`)
- Regenerate: `api/tipos.gerados.ts` (`npm run tipos`) & Modify: `api/tipos.ts`, `teste-dados.ts`
- Modify: `api/proposta.ts`, `Importacao.svelte` & Create: `componentes/PropostaProva.svelte`, `componentes/PropostaProva.test.ts`
- Modify: `estado/marcacoes.svelte.ts` (and `marcacoes.test.ts`), `rotas/rota.ts` (and `rota.test.ts`), `App.svelte`
- Modify: `componentes/DetalheQuestao.svelte`, `rotas/Listas.svelte`, `rotas/Hoje.svelte` (and `Hoje.test.ts`)
- Create: `componentes/ProvasAntigas.svelte`, `componentes/ProvasAntigas.test.ts`
- Modify: `docs/guia.md`, `docs/servidor.md`

---

## Task 1: Migration `0009_provas_antigas.sql`, Safe FK Rebuild, Models, and Repos

**Files:**
- Modify: `_app/backend/estudos/db/conexao.py`
- Create: `_app/backend/estudos/db/migracoes/0009_provas_antigas.sql`
- Modify: `_app/backend/estudos/modelos.py`
- Modify: `_app/backend/estudos/repos/listas.py`
- Create: `_app/backend/estudos/repos/provas.py`
- Modify: `_app/backend/tests/test_schema.py`
- Create: `_app/backend/tests/test_provas_repo.py`

**Interfaces:**
- **Consumes:** Existing SQLite schema (`0001`–`0008`), `estudos.repos._base`, `estudos.erros.{DadoInvalido, NaoEncontrado}`.
- **Produces:** Migration `0009`, updated `Lista` / `Questao` dataclasses, and `repos.provas` (`listar`, `definir_topicos_manual`, `aplicar_classificacao_ia`, `questoes_para_classificar`).

- [ ] **Step 1: Write failing migration & FK test in `test_schema.py` and repo test in `test_provas_repo.py`**

Add `"questao_topico"` to `TABELAS` and add `test_migracao_0009_preserva_dados_e_fks` in `_app/backend/tests/test_schema.py` (applying migrations `0001`..`0008` first, populating `unidade`, `topico`, `fonte`, `lista`, `questao`, `marcacao`, `sessao_estudo`, `sessao_questao`, `documento`, then applying `0009` and checking FK integrity + `lista` with `unidade_id=None`, `tipo='prova'`).

Create `_app/backend/tests/test_provas_repo.py` covering:
- `test_criar_prova_sem_unidade_e_listar`: creating a `tipo='prova'` `lista` with `unidade_id=None, semestre='2026.1'`, syncing questions, verifying `listas.listar(con, unidade_id)` excludes it while `provas.listar(con)` returns newest-semester-first ordering and counts `pendentes_classificacao`.
- `test_definir_topicos_manual_preserva_undo_e_ia`: setting `origem='manual'` tags via `operacao` + `definir_topicos_manual`, testing `fora_ementa=True` / empty list, verifying `questoes_para_classificar(con, reclassificar=True)` skips manually tagged questions, and `aplicar_classificacao_ia` refuses to overwrite `origem='manual'` rows.
- `test_aplicar_classificacao_ia_vazia_sem_fora_ementa_fica_pendente`: `aplicar_classificacao_ia(con, qid, [], False, 0.5, ts)` leaves `topicos_classificados_em = NULL`.

- [ ] **Step 2: Run tests to verify failure**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_schema.py tests/test_provas_repo.py -v
```
Expected: FAIL (`questao_topico` missing / `estudos.repos.provas` missing).

- [ ] **Step 3: Implement `db/conexao.py` FK-safe migration loop and `0009_provas_antigas.sql`**

In `_app/backend/estudos/db/conexao.py`, update `aplicar_migracoes`:
- Before opening `with transacao(con):` for a migration file that requires table rebuilds (or around the loop while `not con.in_transaction`): check `fk_estava_ativo = con.execute("PRAGMA foreign_keys").fetchone()[0]`, execute `con.execute("PRAGMA foreign_keys = OFF")` outside the transaction, run `with transacao(con): ...` executing commands plus `erros = con.execute("PRAGMA foreign_key_check").fetchall()` raising `sqlite3.IntegrityError(f"Violação de chave estrangeira na migração {versao}: {len(erros)} linha(s)")` if non-empty, and in `finally:` restore `if fk_estava_ativo: con.execute("PRAGMA foreign_keys = ON")`.

Create `_app/backend/estudos/db/migracoes/0009_provas_antigas.sql`:
```sql
-- Provas antigas pertencem à matéria (unidade_id anulável) e ligam questões diretamente aos tópicos atuais.
CREATE TABLE lista_nova (
    id INTEGER PRIMARY KEY,
    codigo TEXT NOT NULL,
    titulo TEXT NOT NULL,
    unidade_id INTEGER REFERENCES unidade (id) ON DELETE RESTRICT,
    tipo TEXT NOT NULL DEFAULT 'lista' CHECK (tipo IN ('lista', 'prova')),
    semestre TEXT,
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
```

- [ ] **Step 4: Update `modelos.py`, `repos/listas.py`, and create `repos/provas.py`**

In `_app/backend/estudos/modelos.py`:
- Add `TIPOS_LISTA = ("lista", "prova")` and `ORIGENS_QUESTAO_TOPICO = ("agente", "manual")`.
- Update `Lista`: `unidade_id: int | None`, `fonte_id: int | None`, `liberacao: str`, `ordem: int`, `origem: str`, `aberta: bool`, `tipo: str = "lista"`, `semestre: str | None = None`.
- Update `Questao`: keep existing fields + append `fora_ementa: bool = False`, `topicos_classificados_em: str | None = None`.

In `_app/backend/estudos/repos/listas.py`:
- Update `_SELECT` to select `l.tipo, l.semestre`.
- Update `criar(op, codigo, titulo, unidade_id: int | None, liberacao="auto", fonte_id=None, origem="manual", tipo="lista", semestre=None)` validating `exigir_opcao(tipo, TIPOS_LISTA, "tipo")` and computing `ordem` via `WHERE unidade_id IS ?`.
- Update `listar(con, unidade_id)` to `WHERE l.unidade_id = ? AND l.tipo = 'lista'`.
- Update `listar_questoes(con, lista_id)` to convert `fora_ementa=bool(l["fora_ementa"])`.

Create `_app/backend/estudos/repos/provas.py` with:
- `listar(con: sqlite3.Connection) -> dict`: queries `lista WHERE tipo = 'prova' ORDER BY coalesce(semestre, '') DESC, codigo, id`, all questions per exam with joined `questao_topico → topico → unidade`, plus all course `topicos` `{id, titulo, unidade, secao}` (reusing the primary `secao_livro` join ordered by `ts.confirmado DESC, ts.confianca DESC, s.id`), `pendentes_classificacao`, and `total_questoes`. Return shape:
  `{"provas": [...], "topicos": [...], "pendentes_classificacao": int, "total_questoes": int}`.
- `obter_questao(con: sqlite3.Connection, questao_id: int) -> dict`: raises `NaoEncontrado` if not in a `tipo = 'prova'` list; returns `QuestaoProvaSaida` dict (`id, rotulo, ordem, enunciado_md, pagina_pdf, topicos, fora_ementa, classificada`).
- `definir_topicos_manual(op: Operacao, questao_id: int, topico_ids: list[int], fora_ementa: bool) -> dict`: verifies `questao_id` is in a `tipo = 'prova'` list, deduplicates & checks every `topico_id` exists in `topico`, removes old `questao_topico` rows for `questao_id` via `_base.remover`, inserts each new row via `_base.inserir(..., {"questao_id": questao_id, "topico_id": tid, "confianca": 1.0, "origem": "manual"})`, updates `questao.fora_ementa` (`1` if `fora_ementa and not ids` else `0` when topics are given? Allow `fora_ementa=bool(fora_ementa)` directly, or clear `fora_ementa` if `ids` provided when explicitly passed) and sets `topicos_classificados_em = now` if currently NULL (all via `_base.atualizar` so undo reverts cleanly!). Returns `obter_questao(op.con, questao_id)`.
- `questoes_para_classificar(con: sqlite3.Connection, reclassificar: bool = False) -> list[dict]`: excludes any question with `EXISTS (SELECT 1 FROM questao_topico qt WHERE qt.questao_id = q.id AND qt.origem = 'manual')`; when `not reclassificar`, filters `q.topicos_classificados_em IS NULL`.
- `aplicar_classificacao_ia(con: sqlite3.Connection, questao_id: int, topico_ids: list[int], fora_ementa: bool, confianca: float, agora: str) -> None`: if manual rows exist for `questao_id`, return immediately without writing. Otherwise delete `origem = 'agente'` rows; if `not topico_ids and not fora_ementa`, leave `topicos_classificados_em = NULL` and return; else insert `questao_topico` rows (`origem='agente'`, `confianca=confianca`) and update `fora_ementa` + `topicos_classificados_em = agora`.

- [ ] **Step 5: Run tests to verify pass**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_schema.py tests/test_provas_repo.py tests/test_repos_listas.py -v
```
Expected: All PASS.

- [ ] **Step 6: Commit**
```powershell
git add _app/backend/estudos/db/conexao.py _app/backend/estudos/db/migracoes/0009_provas_antigas.sql _app/backend/estudos/modelos.py _app/backend/estudos/repos/listas.py _app/backend/estudos/repos/provas.py _app/backend/tests/test_schema.py _app/backend/tests/test_provas_repo.py
git commit -m "feat(db): migration 0009 and past-exam repository"
```

---

## Task 2: Exam Classifier, Local Parser (`parsers/prova.py`), and Import Pipeline

**Files:**
- Modify: `_app/backend/estudos/importacao/classificador.py`
- Create: `_app/backend/estudos/importacao/parsers/prova.py`
- Modify: `_app/backend/estudos/importacao/pipeline.py`
- Create: `_app/backend/tests/test_prova_parser.py`

**Interfaces:**
- **Consumes:** `estudos.importacao.pdf.{DocumentoPdf, limpar_texto}`, `estudos.importacao.idioma.normalizar`, `estudos.repos.listas`.
- **Produces:** `classificar(doc, nome_arquivo)` classifying exams with `confianca >= 0.75`, `extrair_prova(doc, nome_arquivo) -> ProvaExtraida`, `_propor_prova`, `_aplicar_prova`.

- [ ] **Step 1: Write failing tests in `tests/test_prova_parser.py`**

Include:
1. Synthetic PDF tests (created in `tmp_path` with `pymupdf` so they run everywhere):
   - UFPE exam with `"1º Exercício de verificação de Aprendizagem"`, `"Aluno(a): ___ Turma: ___"`, date `"6 de abril de 2026"`, `"1) Calcule..."`, `"2. (2,5 pts) Mostre..."`, `"3) ..."`: classifies as `"prova"` with `confianca >= 0.75`; extracts `semestre == "2026.1"`, `codigo == "EE1 2026.1"` (or derived from filename `"EE1 26.1.pdf"` → `"EE1 26.1"`, `semestre == "2026.1"`), and 3 questions.
   - Regular exercise list (`"Lista de Exercícios 1 - Cálculo 2"`, `1. Calcule... 2. Resolva... 3. Ache...`) with filename `"Lista 1.pdf"` STILL classifies as `"lista"`.
   - `wrapfigure` indented Q1 test: place drawing rect on left (`x0=50..180, y0=120..220`) and Q1 text starting at `x0=195, y0=125` (`1) Considere...`), Q2 at `x0=56, y0=250` (`2) Prove...`): splits both Q1 and Q2 cleanly without dropping Q1.
   - `pipeline.confirmar` + re-import test: confirm an exam → mark Q1 `'ok'` + add manual `questao_topico` → re-import matching `codigo` → verify marking, `questao.id`, and manual tag survive!
   - 0-question scanned exam test: `proposta["questoes"] == []`, `proposta["revisar"] is True`.
2. Guarded real-dataset test (skipped if `not (WORKSPACE / "_dev-provas/geometria-analitica").is_dir()`):
   - Loops over all 58 PDFs in `_dev-provas/geometria-analitica/`:
     - `classificar(doc, pdf.name).tipo == "prova"` and `>= 0.75` for 58/58;
     - `extrair_prova(doc, pdf.name)` returns valid `"2021.1" <= semestre <= "2026.2"`, `len(questoes) >= 3`, distinct `codigo` across all 58 files, and `contar_pendencias(proposta) == 0`.

- [ ] **Step 2: Run tests to verify failure**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_prova_parser.py -v
```
Expected: FAIL (`ModuleNotFoundError: No module named 'estudos.importacao.parsers.prova'`).

- [ ] **Step 3: Upgrade `classificador.py`**

Update `_pontuar(doc: DocumentoPdf, nome_arquivo: str = "") -> dict[str, float]` and pass `nome_arquivo` from `classificar(doc, nome_arquivo="")`:
- `_CABECALHO_UFPE = re.compile(r"\b(?:exercicio(?: escolar| de verificacao)?|segunda chamada|exame final)\b")`
- `_NOME_PROVA = re.compile(r"^(?:ee\d+|p\d+|2ch|final|\d+ava|\d+a?\s*exercicio|prova|exame|segunda\s*chamada)\b")`
- In `_pontuar`:
  - Check `any((_TITULO_PROVA.search(n) or _CABECALHO_UFPE.search(n)) for n in norm[:10])` alongside `aluno` + `turma` in top 12 lines.
  - When `total < 10` and `questoes >= 3`:
    - Header signal adds `+3.0` (`+1.0` extra if `gabarito`/`solucao`/`pontuacao` or `aluno`+`turma`).
    - Filename stem normalized (replacing `_`, `-` with spaces) matching `_NOME_PROVA` adds `+2.0` (so header + filename + short exam reaches `>= 4.0`, beating `lista`'s `+1.0` with confidence `>= 0.75`).
  - Keep `"lista de exercicios"` / `"exercicios da N unidade"` giving `lista += 3` so genuine lists never misclassify even if `numeradas >= 3`.

- [ ] **Step 4: Implement `estudos/importacao/parsers/prova.py`**

Create `_app/backend/estudos/importacao/parsers/prova.py`:
- Dataclasses `QuestaoProva(rotulo: str, pagina_pdf: int, enunciado_md: str)` and `ProvaExtraida(codigo: str, titulo: str, semestre: str | None, questoes: list[QuestaoProva], avisos: list[str])`.
- `_extrair_semestre(nome_arquivo: str, texto_topo: str) -> str | None`:
  1. Regex on `nome_arquivo` for `(?:20(\d{2})|\b(2[0-9]))[._-]([12])\b` → `f"20{yy}.{sem}"`.
  2. Regex on `texto_topo` for `(20\d{2})[._/]([12])\b` or Portuguese date `\b\d{1,2}\s+de\s+(janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\s+de\s+(20\d{2})\b` (months 1–7 → `.1`, 8–12 → `.2`).
- `_codigo_e_titulo(nome_arquivo: str, semestre: str | None) -> tuple[str, str]`: normalize stem cleanly (e.g. `"EE1 26.1.pdf"` → `codigo="EE1 26.1"`, `titulo="EE1 26.1"` or with `"Final 23.2.pdf"` → `"Final 23.2"`), truncating whitespace and keeping variant suffixes like `(A)`.
- `_extrair_questoes(doc: DocumentoPdf) -> list[QuestaoProva]`:
  - Read lines with `(pagina, y0, x0, texto)`: if `getattr(doc, "caminho", None)` is available, read `get_text("dict")` blocks; also provide `extrair_prova(doc, nome_arquivo="", *, pdf_path: Path | None = None)` so both `pipeline.py` (passing `origem`/`caminho_seguro` or reading via `pymupdf` from `pdf_path`) and tests calling `extrair_prova(doc, ...)` get exact `(y0, x0)` coordinates when PDF exists, falling back cleanly to `doc.paginas` lines when `pdf_path is None`.
  - Sort lines on each page by `(round(y0, 1), round(x0, 1))`.
  - Match `_Q_INICIO = re.compile(r"^\s*(?:quest[ãa]o\s+)?(\d{1,2})\s*[.)]\s*(.*)$", re.I)`.
  - Sequential numbering check: accept match iff `n == esperado` (starting at `1`), `x0 <= (280 if n == 1 else 145)`, and reject lines starting with pure decimals/fractions (`^\d+[.,]\d+`). Clean each question body via `limpar_texto(...)`.

- [ ] **Step 5: Wire `_propor_prova`, `_aplicar_prova`, and `tipo='lista'` guards in `pipeline.py`**

In `_app/backend/estudos/importacao/pipeline.py`:
- Pass `pdf_path` from `receber_arquivo` / `reprocessar` (optional keyword arg to `propor(..., pdf_path: Path | None = None)`) into `_propor_prova(doc, nome, pdf_path)`.
- `_propor_prova`: calls `extrair_prova(doc, nome, pdf_path=pdf_path)`, returns `{"codigo": p.codigo, "titulo": p.titulo, "semestre": p.semestre, "questoes": [{"rotulo": q.rotulo, "pagina_pdf": q.pagina_pdf, "enunciado_md": q.enunciado_md} for q in p.questoes], "avisos": p.avisos, "revisar": (not p.questoes) or (p.semestre is None) or (not p.codigo)}`.
- `_aplicar_prova(op: Operacao, proposta: dict, fonte_id: int, resumo: dict)`:
  - Validates non-empty `codigo`, `titulo`, `questoes` (`DadoInvalido` if missing).
  - Looks up `SELECT id, fonte_id FROM lista WHERE codigo = ? AND tipo = 'prova'`.
  - If exists, updates `titulo`/`semestre`/`fonte_id`; else creates `listas.criar(op, codigo, titulo, unidade_id=None, liberacao="aberta", fonte_id=fonte_id, origem=ORIGEM, tipo="prova", semestre=semestre)` and increments `resumo["listas"]`.
  - Syncs `QuestaoEntrada(rotulo=q["rotulo"], linha=1, enunciado_md=q.get("enunciado_md", ""), pagina_pdf=q.get("pagina_pdf"))` via `listas.sincronizar_questoes(op, lista_id, entradas)` and increments `resumo["questoes"]`.
- Update `_aplicar`, `_derivar_lista`, `_aplicar_lista`, and `_aplicar_livro` so code-matching lookups add `AND tipo = 'lista'`.

- [ ] **Step 6: Run tests to verify pass**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_prova_parser.py tests/test_importacao_pipeline.py -v
```
Expected: All PASS (including 58/58 real GA PDFs when `_dev-provas/geometria-analitica/` is present).

- [ ] **Step 7: Commit**
```powershell
git add _app/backend/estudos/importacao/classificador.py _app/backend/estudos/importacao/parsers/prova.py _app/backend/estudos/importacao/pipeline.py _app/backend/tests/test_prova_parser.py
git commit -m "feat(import): classify, split, and batch-import UFPE exam PDFs"
```

---

## Task 3: Exam-Mode PDF Cutouts (`recorte.py` & `api/rag.py`)

**Files:**
- Modify: `_app/backend/estudos/recorte.py`
- Modify: `_app/backend/estudos/api/rag.py`
- Create: `_app/backend/tests/test_recorte_prova.py`

**Interfaces:**
- **Consumes:** `pymupdf.Page.{get_text, get_image_info, get_drawings, get_pixmap}`.
- **Produces:** `recortar(pdf, pagina, numero, dica=None, *, modo_prova=False)`, `recortar_em(..., *, modo_prova=False)`, `api/rag.py:recorte_da_questao` using `modo_prova=(tipo == "prova")`.

- [ ] **Step 1: Write failing tests in `tests/test_recorte_prova.py`**

Include:
1. Synthetic PDF with non-bold `1) Determine...`, `2)(2,5) Encontre...`, and a vector-drawn square/parallelepiped on the left (`x=50..160, y=100..200`) next to `1)` indented at `x=185, y=105`, followed by `2)` at `x=50, y=240`:
   - Calling `recortar(pdf, 1, 1, modo_prova=True)` returns valid PNG bytes;
   - Decoded PNG pixel width (via `pymupdf.Pixmap(png).width / ZOOM`) is wide enough (`>= 450 pt`) to include the left drawing box (`x0 <= 50`) rather than clipping at `x=185`!
   - `recortar(pdf, 1, 2, modo_prova=True)` returns valid PNG for `2)(2,5)`.
2. Textbook regression check: regular non-bold `1.` on a regular `recortar(..., modo_prova=False)` still returns `None` (bold contract preserved).
3. Guarded real-PDF outlier check (if `_dev-provas/geometria-analitica/` exists): tests all questions of `EE1 26.1.pdf`, `EE1 21.1 (A).pdf`, `EE1 21.2.pdf`, `Final 23.2.pdf` and asserts non-`None` PNG bytes for every question.

- [ ] **Step 2: Run tests to verify failure**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_recorte_prova.py -v
```
Expected: FAIL (`TypeError: unexpected keyword argument 'modo_prova'`).

- [ ] **Step 3: Implement `_rotulos_prova` and figure-aware `_area` in `recorte.py` + wire `api/rag.py`**

In `_app/backend/estudos/recorte.py`:
- `_ROTULO_PROVA = re.compile(r"^(?:quest[ãa]o\s+)?(\d{1,3})\s*[.)](?!\d)", re.I)`
- `_rotulos_prova(pagina: pymupdf.Page) -> list[Rotulo]`: scans `get_text("dict")["blocks"]` lines sorted by `(y0, x0)` above footer (`y0 < height - RODAPE`), matches `_ROTULO_PROVA` regardless of bold flag, accepts `x0 <= 290` for question `1` (`wrapfigure` tolerance) and `x0 <= 155` for subsequent questions (keeping sequential `1, 2, 3…` order when multiple numbers appear).
- Update `_area(pagina, todos, alvo, modo_prova=False)`:
  - For `duas_colunas`: in `modo_prova`, set `duas_colunas = sum(1 for r in todos if r.x0 >= meio - 10) >= 2 and any(r.x0 < meio - 10 for r in todos)` (prevents indented `wrapfigure` Q1 from triggering 2-column cutoff).
  - For `modo_prova`, inspect `pagina.get_image_info()` (`bbox`) and `pagina.get_drawings()` (`rect`) overlapping vertically with `[alvo.y0 - 12, fim]`:
    - Expand `esquerda = min(esquerda, *(max(MARGEM, box[0] - MARGEM) for box in caixas_na_faixa))` (bounded so right-column cutouts aren't expanded across columns when `duas_colunas` is True).
    - Include `caixas_na_faixa` `x1` in `fins` so right-aligned diagrams are never clipped horizontally, and extend `fim` if a diagram/image inside `[alvo.y0 - 4, fim + 80]` doesn't collide with `min(abaixo)`.
  - Update `recortar` and `recortar_em` signatures with `*, modo_prova: bool = False`.
- In `_app/backend/estudos/api/rag.py:recorte_da_questao`: fetch `l.tipo`, pass `modo_prova=(q["tipo"] == "prova")` to `recortar_em`.

- [ ] **Step 4: Run tests to verify pass**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_recorte_prova.py tests/test_recorte.py -v
```
Expected: All PASS.

- [ ] **Step 5: Commit**
```powershell
git add _app/backend/estudos/recorte.py _app/backend/estudos/api/rag.py _app/backend/tests/test_recorte_prova.py
git commit -m "feat(recorte): exam-mode cutouts for non-bold, wrapfigure, and figures"
```

---

## Task 4: Progress Isolation, Markings, `Hoje → Para revisar`, and AI Tutor Context

**Files:**
- Modify: `_app/backend/estudos/repos/marcacoes.py`
- Modify: `_app/backend/estudos/api/marcacoes.py`
- Modify: `_app/backend/estudos/api/respostas.py` (`Marcado`, `GrupoRevisar`)
- Modify: `_app/backend/estudos/progresso.py`
- Modify: `_app/backend/estudos/agente/contexto.py`
- Create: `_app/backend/tests/test_provas_integracao.py`

**Interfaces:**
- **Consumes:** `questao`, `lista`, `questao_topico`, `topico_secao`, `marcacao`.
- **Produces:** Isolated `placar`/`topicos()`/`sessoes()`, `PUT /marcacoes/{id}` returning `placar: None` on exams, `progresso.revisar()` with `(lista_id, unidade)` + `eh_prova`, `_de_questao` using `[Prova ...]` and `questao_topico` book section.

- [ ] **Step 1: Write failing integration tests in `tests/test_provas_integracao.py`**

Cover:
- Creating regular lists/topics/unit + a 5-question past exam (`EE1 26.1`) with Q1 tagged to Unit 1 Topic A (`secao 1.1`), Q2 tagged to Unit 2 Topic B (`secao 2.1`), Q3 untagged.
- Marking Q1 `'ok'`, Q2 `'err'`, Q3 `'dub'`:
  - `marcacoes.placar(con, u1_id)` and `progresso.topicos(con, u1_id, hoje)` totals/done counts are **unchanged**.
  - `marcacoes.estados(con, u1_id)` includes Q1, Q2, Q3 (`painel.marcacoes` works seamlessly).
  - `PUT /api/materias/{uid}/marcacoes/{Q2}` returns `200` with `{"placar": None}`.
- `progresso.revisar(con)` surfaces:
  - `(EE1 26.1, unidade=2, eh_prova=True)` containing Q2;
  - `(EE1 26.1, unidade=None, eh_prova=True)` containing Q3;
  - Regular list misses continue to have `eh_prova=False`.
- `agente.contexto._de_questao(con, raiz, q1_id, indice)` starts with `"[Prova EE1 26.1 #1]"` and pulls theory + summary from Unit 1 Topic A's linked `secao 1.1`.

- [ ] **Step 2: Run tests to verify failure**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_provas_integracao.py -v
```
Expected: FAIL.

- [ ] **Step 3: Implement backend isolation & integration**

1. `_app/backend/estudos/repos/marcacoes.py`:
   - In `estados(con, unidade_id)`: query `WHERE l.unidade_id = ? OR l.tipo = 'prova'`.
   - Keep `placar(con, unidade_id)` scoped to `WHERE l.unidade_id = ? AND ({SQL_ABERTA})` (excludes all `tipo = 'prova'` rows because `unidade_id IS NULL`).
2. `_app/backend/estudos/api/respostas.py`:
   - Change `Marcado.placar` to `placar: Placar | None`.
   - Update `GrupoRevisar`: `unidade: int | None`, `eh_prova: bool`.
3. `_app/backend/estudos/api/marcacoes.py`:
   - When `questao["unidade_id"] is None`, return `{"placar": None}`; otherwise `{"placar": asdict(marcacoes.placar(ctx.con, questao["unidade_id"]))}`.
4. `_app/backend/estudos/progresso.py`:
   - Update `revisar(con)` to build regular groups (`eh_prova: False`) from `_questoes(con)`, then append past-exam `err`/`dub` questions ordered by `coalesce(l.semestre, '') DESC, l.codigo, q.ordem` using:
     ```sql
     SELECT q.id, q.rotulo, q.lista_id, q.enunciado_md,
            l.codigo AS lista_codigo, l.titulo AS lista_titulo,
            (SELECT min(u.numero) FROM questao_topico qt
             JOIN topico t ON t.id = qt.topico_id
             JOIN unidade u ON u.id = t.unidade_id
             WHERE qt.questao_id = q.id) AS unidade
     FROM questao q
     JOIN lista l ON l.id = q.lista_id
     JOIN marcacao m ON m.questao_id = q.id
     WHERE l.tipo = 'prova' AND m.estado IN ('err', 'dub')
     ORDER BY coalesce(l.semestre, '') DESC, l.codigo, q.ordem, q.id
     ```
     Group past-exam misses by `("prova", d["lista_id"], d["unidade"])` with `eh_prova: True`.
5. `_app/backend/estudos/agente/contexto.py`:
   - Add `_secao_da_questao(con, questao_id: int, lista_id: int, tipo: str)`: if `tipo == "prova"`, fetch via `questao_topico → topico_secao → secao_livro` (`ORDER BY ts.confirmado DESC, ts.confianca DESC, s.id LIMIT 1`); else call `_secao_da_lista(con, lista_id)`.
   - In `_de_questao`: select `l.tipo`, format first `Pedaco` as `f"[Prova {q['lista_codigo']} #{q['rotulo']}]"` when `q["tipo"] == "prova"`, else `f"[Lista ...]"`.
   - In `_geral`: select `l.tipo` and label `"Prova"` vs `"Lista"` in `[marcações]`.

- [ ] **Step 4: Run tests to verify pass**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_provas_integracao.py tests/test_progresso.py tests/test_agente_contexto.py tests/test_api_base.py -v
```
Expected: All PASS.

- [ ] **Step 5: Commit**
```powershell
git add _app/backend/estudos/repos/marcacoes.py _app/backend/estudos/api/marcacoes.py _app/backend/estudos/api/respostas.py _app/backend/estudos/progresso.py _app/backend/estudos/agente/contexto.py _app/backend/tests/test_provas_integracao.py
git commit -m "feat(progresso,agente): isolate past-exam progress and integrate revisar/tutor"
```

---

## Task 5: Config Settings & Batched AI Topic-Tagger (`estudos/provas/classificar.py`)

**Files:**
- Modify: `_app/backend/estudos/config.py`
- Modify: `_app/config.toml`
- Create: `_app/backend/estudos/provas/__init__.py`
- Create: `_app/backend/estudos/provas/prompts/classificar_provas.md`
- Create: `_app/backend/estudos/provas/classificar.py`
- Create: `_app/backend/tests/test_provas_classificar.py`

**Interfaces:**
- **Consumes:** `LeitorIA`, `Gasto`, `custo_brl`, `ler_chave`, `repos.provas.{questoes_para_classificar, aplicar_classificacao_ia}`.
- **Produces:** `config.Settings.{provas_ia_modelo, provas_ia_lote, provas_ia_tempo_limite_s}`, `provas.classificar.{estimar, conferir, classificar_em_lotes}`.

- [ ] **Step 1: Write failing unit tests in `tests/test_provas_classificar.py`**

Using `LeitorFalso`, cover:
1. 60 untagged questions split into 3 text-only requests (`25 + 25 + 10`) with no PDFs (`inlineData`) in `leitor.pedidos`.
2. Records real cost (`custo_brl`) per batch into `gasto_ia.db`.
3. Drops unknown `questao_id` or unknown `topico_id` with warning; `fora_ementa=True` stored with empty topic links; `topico_ids=[]` with `fora_ementa=False` stays untagged (`topicos_classificados_em = NULL`).
4. `origem='manual'` question is never overwritten even on `reclassificar=True`.
5. `teto_rigido=True` stops cleanly before batch 2 when remaining budget is insufficient, preserving batch 1 results and reporting `motivo="teto_atingido"`.
6. Upfront gates (`sem_topicos`, `nada_para_classificar`, `sem_chave`, `confirmar`) return before making any `LeitorFalso` calls.
7. `config.carregar_settings` validates `[provas].ia_modelo` exists in `[agente.precos]`.

- [ ] **Step 2: Run tests to verify failure**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_provas_classificar.py -v
```
Expected: FAIL (`ModuleNotFoundError: No module named 'estudos.provas'`).

- [ ] **Step 3: Add `[provas]` settings to `config.py` and `_app/config.toml`**

In `_app/backend/estudos/config.py`:
- Add `"provas": {"ia_modelo": "provas_ia_modelo", "ia_lote": "provas_ia_lote", "ia_tempo_limite_s": "provas_ia_tempo_limite_s"}` to `_MAPA_TOML`.
- Add fields to `Settings`: `provas_ia_modelo: str = "gemini-4-neon"`, `provas_ia_lote: int = 25`, `provas_ia_tempo_limite_s: int = 120`.
- Validate `settings.provas_ia_modelo in settings.agente_precos` inside `carregar_settings`.

In `_app/config.toml`: document commented `[provas]` defaults (`# [provas]`, `# ia_modelo = "gemini-4-neon"`, `# ia_lote = 25`, `# ia_tempo_limite_s = 120`).

- [ ] **Step 4: Create `prompts/classificar_provas.md` and `estudos/provas/classificar.py`**

Prompt (`_app/backend/estudos/provas/prompts/classificar_provas.md`):
- Explains task: classify UFPE past-exam questions strictly against the provided course syllabus topics.
- Rules: assign `1`–`3` `topico_ids` that directly test the core concept of each question; if none of the course topics cover the question's subject (e.g. removed syllabus topic or different course unit not present), set `topico_ids: []` and `fora_ementa: true` — never force-fit; set `confianca: "alta"` when clear or `"baixa"` when ambiguous. Return one entry per `questao_id` from the batch.

`estudos/provas/classificar.py`:
- OpenAPI 3.0 `ESQUEMA` matching Spec §5.4.
- Dataclasses `EstimativaClassificacao(questoes, lotes, custo_estimado_brl, pode, motivo)` and `ResultadoClassificacao(lotes_concluidos, total_lotes, classificadas, total_questoes, custo_brl, avisos, motivo, total_mes, teto)`.
- `estimar(con, settings, reclassificar=False)`: checks topics exist (`sem_topicos`), questions exist (`nada_para_classificar`), key configured (`sem_chave`), and `teto_rigido` (`teto_atingido`). Token estimate: per batch `len(sistema)//4 + sum(max(80, len(q['enunciado_md'])//4) for q in lote)` input and `800 + 60 * len(lote)` output using `custo_brl(settings, settings.provas_ia_modelo, ...)`.
- `conferir(con, settings, reclassificar=False, confirmado=False)`: synchronous upfront gate returning `ParadaClassificacao(motivo, avisos, total_mes, teto)` for `sem_topicos`, `nada_para_classificar`, `sem_chave`, `teto_atingido`, or `confirmar` (when `not confirmado and total + estimativa > teto_mensal_brl`), else `None`.
- `classificar_em_lotes(con, settings, leitor, reclassificar=False, ao_progresso=None)`:
  - Iterates chunks of `settings.provas_ia_lote`.
  - Before each batch: if `settings.teto_rigido` and `gasto.total_do_mes(date.today()) + est_lote > settings.teto_mensal_brl`, breaks with `motivo="teto_atingido"`.
  - Sends text-only `[{"text": json.dumps(payload_lote, ensure_ascii=False)}]` to `leitor.ler_json(sistema, partes, ESQUEMA)`.
  - On `ErroModelo as e`: if `e.uso`, records cost in `gasto_ia.db` first, then re-raises `e`.
  - Records real cost immediately (`gasto.registrar(...)` with `materia_uid`, `leitor.nome`, `uso.entrada`, `uso.saida`, `custo`).
  - Validates each classification row inside `with transacao(con):`, calling `provas.aplicar_classificacao_ia(...)`, incrementing counters, calling `ao_progresso(...)`.

- [ ] **Step 5: Run tests to verify pass**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_provas_classificar.py -v
```
Expected: All PASS.

- [ ] **Step 6: Commit**
```powershell
git add _app/backend/estudos/config.py _app/config.toml _app/backend/estudos/provas _app/backend/tests/test_provas_classificar.py
git commit -m "feat(provas): batched text-only AI topic-tagging engine with budget controls"
```

---

## Task 6: Backend API Router (`api/provas.py`), OpenAPI Schemas, and Frontend Types

**Files:**
- Modify: `_app/backend/estudos/api/respostas.py`
- Create: `_app/backend/estudos/api/provas.py`
- Modify: `_app/backend/estudos/main.py`
- Modify: `_app/backend/tests/test_openapi_tipado.py`
- Create: `_app/backend/tests/test_api_provas.py`
- Regenerate: `_app/frontend/src/api/tipos.gerados.ts`
- Modify: `_app/frontend/src/api/tipos.ts`, `_app/frontend/src/teste-dados.ts`

**Interfaces:**
- **Consumes:** `repos.provas`, `provas.classificar`, `api.deps.contexto_dep`, `agente.modelo.{GeminiLeitor, LeitorIA}`.
- **Produces:** 5 `/api/materias/{materia_uid}/provas*` routes + regenerated TypeScript types in `tipos.gerados.ts` and `tipos.ts`.

- [ ] **Step 1: Write failing API and OpenAPI schema tests**

Add the 5 routes to `ROTAS_DO_FRONTEND` in `_app/backend/tests/test_openapi_tipado.py`:
```python
    ("get", "/api/materias/{materia_uid}/provas"),
    ("put", "/api/materias/{materia_uid}/provas/questoes/{questao_id}/topicos"),
    ("get", "/api/materias/{materia_uid}/provas/classificacao/estimativa"),
    ("post", "/api/materias/{materia_uid}/provas/classificacao"),
    ("get", "/api/materias/{materia_uid}/provas/classificacao"),
```

Create `_app/backend/tests/test_api_provas.py` covering:
- `GET /provas` returns ordered exams, course `topicos`, `pendentes_classificacao`, `total_questoes`.
- `PUT /provas/questoes/{qid}/topicos` updates tags undoably (`POST /historico/desfazer` reverts manual change!), returns `404` for a regular list question or unknown question, `422` for unknown `topico_id`.
- `GET /provas/classificacao/estimativa` returns estimate and `motivo`.
- `POST /provas/classificacao` with `LeitorFalso` in `app.state.leitor_ia`: returns `202` + polls `GET /provas/classificacao` until `"pronto"`; synchronous gate returns `200` with `motivo`; concurrent `POST` while running returns `409`; `POST` failure sets `estado="erro"`.

- [ ] **Step 2: Run tests to verify failure**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_api_provas.py tests/test_openapi_tipado.py -v
```
Expected: FAIL.

- [ ] **Step 3: Add `respostas.py` TypedDicts, create `api/provas.py`, register in `main.py`**

In `_app/backend/estudos/api/respostas.py`:
- Update `ListaComQuestoes`: add `tipo: str`, `semestre: str | None`, and keep `unidade_id: int | None` (matching `Lista`).
- Add `TopicoQuestaoProvaSaida`, `QuestaoProvaSaida`, `ProvaSaida`, `TopicoCursoProvaSaida`, `ProvasSaida`, `EstimativaProvasSaida`, `ClassificacaoProvasEstado`.

Create `_app/backend/estudos/api/provas.py` (`prefix="/api/materias/{materia_uid}/provas"`):
- In-memory `_trava = threading.Lock()` and `_execucoes: dict[str, dict]` tracking per-`materia_uid` run status (`estado`, `lote_atual`, `total_lotes`, `classificadas`, `total_questoes`, `custo_brl`, `avisos`, `erro`, `motivo`, `total_mes`, `teto`).
- Thread runner `_executar_em_segundo_plano(uid, banco, settings, leitor, reclassificar)` opens its own `conectar(banco)`, updates `_execucoes[uid]` on every `ao_progresso` callback, catches `ErroModelo` / `Exception` into `estado="erro"`, and closes `con` in `finally`.
- `PUT /questoes/{questao_id}/topicos`: runs inside `ctx.acao(...)` so manual tagging integrates with `Histórico` / `Desfazer`.

Register `provas.router` in `_app/backend/estudos/main.py`.

- [ ] **Step 4: Regenerate frontend TypeScript types & update `tipos.ts` + `teste-dados.ts`**

Run in `_app\frontend`:
```powershell
npm run tipos
```
Export `ProvasSaida`, `ProvaSaida`, `QuestaoProvaSaida`, `TopicoQuestaoProvaSaida`, `TopicoCursoProvaSaida`, `EstimativaProvasSaida`, `ClassificacaoProvasEstado` from `_app/frontend/src/api/tipos.ts`.
Update `questao()` and `lista()` helpers in `_app/frontend/src/teste-dados.ts` with `fora_ementa: false`, `topicos_classificados_em: null`, `tipo: 'lista'`, `semestre: null`, and update existing `revisar` fixtures in `Hoje.test.ts` if TypeScript requires `eh_prova: false`.

- [ ] **Step 5: Run backend & frontend checks**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_api_provas.py tests/test_openapi_tipado.py -v
```
Run in `_app\frontend`:
```powershell
npm run check && npm test
```
Expected: All PASS.

- [ ] **Step 6: Commit**
```powershell
git add _app/backend/estudos/api/provas.py _app/backend/estudos/api/respostas.py _app/backend/estudos/main.py _app/backend/tests/test_api_provas.py _app/backend/tests/test_openapi_tipado.py _app/frontend/src/api/tipos.gerados.ts _app/frontend/src/api/tipos.ts _app/frontend/src/teste-dados.ts _app/frontend/src/rotas/Hoje.test.ts
git commit -m "feat(api): add /provas routes and regenerate OpenAPI TypeScript types"
```

---

## Task 7: Frontend Import Review (`PropostaProva.svelte`, `proposta.ts`, `Importacao.svelte`)

**Files:**
- Modify: `_app/frontend/src/api/proposta.ts`
- Create: `_app/frontend/src/componentes/PropostaProva.svelte`
- Create: `_app/frontend/src/componentes/PropostaProva.test.ts`
- Modify: `_app/frontend/src/rotas/Importacao.svelte`

**Interfaces:**
- **Consumes:** `PropostaProva` JSON returned by `pipeline._propor_prova`.
- **Produces:** Interactive review & editing of `codigo`, `semestre`, and extracted `questoes`, plus `propostaVazia('prova', ...)` guard for 0-question PDFs.

- [ ] **Step 1: Write failing tests in `PropostaProva.test.ts`**

Test:
- `propostaVazia('prova', { codigo: 'EE1', titulo: 'EE1', semestre: null, questoes: [], avisos: [], revisar: true })` returns `'Não achei questões nesta prova.'` (so `Importacao.svelte` offers **"Guardar como referência"**).
- `propostaVazia('prova', { ..., questoes: [{ rotulo: '1', pagina_pdf: 1, enunciado_md: 'Calcule...' }] })` returns `null`.
- Rendering `PropostaProva` lets user edit `codigo`, fill missing `semestre` (clearing `conferir`), and remove a false-positive split question via its remove button (`alterar` mutates `proposta` properly).

- [ ] **Step 2: Run tests to verify failure**

Run in `_app\frontend`:
```powershell
npx vitest run src/componentes/PropostaProva.test.ts
```
Expected: FAIL.

- [ ] **Step 3: Implement `proposta.ts`, `PropostaProva.svelte`, and wire into `Importacao.svelte`**

1. `_app/frontend/src/api/proposta.ts`: add `QuestaoProvaProposta` and `PropostaProva`, and handle `tipo === 'prova'` in `propostaVazia` (`return p.questoes?.length ? null : 'Não achei questões nesta prova.'`).
2. `_app/frontend/src/componentes/PropostaProva.svelte`: follows `PropostaLista.svelte` minimalist style: editable `codigo` & `semestre` inputs, `conferir` pill when `!proposta.semestre`, list of extracted questions (`rotulo`, `p. pagina_pdf`, truncated single-line preview of `enunciado_md`, and `remover` button to drop a false positive).
3. `_app/frontend/src/rotas/Importacao.svelte`: import `type PropostaProva` & `PropostaProvaView`, render `<PropostaProvaView proposta={imp.proposta as PropostaProva} alterar={alterar<PropostaProva>} />` when `imp.tipo === 'prova'`.

- [ ] **Step 4: Run frontend check and Vitest**

Run in `_app\frontend`:
```powershell
npm run check && npx vitest run src/componentes/PropostaProva.test.ts
```
Expected: All PASS.

- [ ] **Step 5: Commit**
```powershell
git add _app/frontend/src/api/proposta.ts _app/frontend/src/componentes/PropostaProva.svelte _app/frontend/src/componentes/PropostaProva.test.ts _app/frontend/src/rotas/Importacao.svelte
git commit -m "feat(frontend): add PropostaProva review UI and empty-exam guard"
```

---

## Task 8: Frontend Practice & Review (`ProvasAntigas.svelte`, `Listas.svelte`, `DetalheQuestao.svelte`, `Hoje.svelte`, `marcacoes.svelte.ts`, `rota.ts`, `App.svelte`)

**Files:**
- Modify: `_app/frontend/src/estado/marcacoes.svelte.ts` & `marcacoes.test.ts`
- Modify: `_app/frontend/src/rotas/rota.ts` & `rota.test.ts`
- Modify: `_app/frontend/src/App.svelte`
- Modify: `_app/frontend/src/componentes/DetalheQuestao.svelte`
- Create: `_app/frontend/src/componentes/ProvasAntigas.svelte`
- Create: `_app/frontend/src/componentes/ProvasAntigas.test.ts`
- Modify: `_app/frontend/src/rotas/Listas.svelte`
- Modify: `_app/frontend/src/rotas/Hoje.svelte` & `Hoje.test.ts`

**Interfaces:**
- **Consumes:** `GET /provas`, `PUT /provas/questoes/{id}/topicos`, `GET/POST /provas/classificacao*`, `GET /fontes/{fid}/pagina/{pag}`, `marcaDe`/`marcar`.
- **Produces:** Full **Praticar → Provas antigas** workflow and `Hoje → Para revisar` past-exam navigation (`?aba=provas`).

- [ ] **Step 1: Write failing unit & component tests**

Add / create tests covering:
- `marcacoes.test.ts`: `marcar(id, 'ok')` when backend returns `{"placar": null}` preserves existing `estadoMateria.painel.placar` without overwriting it to `null`!
- `rota.test.ts`: round-trips `#/m/ab/u/2/listas?aba=provas`, `#/m/ab/u/2/listas/46?aba=provas`, keeps `#/m/ab/u/2/listas/46?sessao=1` working, doesn't leak `?aba=provas` to `topicos`.
- `Hoje.test.ts`: past-exam `revisar` groups with two entries for the same `lista_id` (`unidade: 1` and `unidade: 3`, `eh_prova: true`) plus an untagged `unidade: null` entry render without duplicate-key errors, show `unidade === null` in the visible block without calling `nomeUnidade(null)`, and clicking opens `#/m/ab/u/<u|3>/listas/<id>?aba=provas`.
- `ProvasAntigas.test.ts`:
  - Renders exams newest-first (`2026.1` before `2025.2`), defaults topic scope to active unit (`painel.unidade`), filters off-syllabus out unless `Incluir fora da ementa` is checked additive (`OR`), supports `Só não feitas` and `Sem tópico` and exam selector.
  - Shows untagged banner (`"N questões sem tópico · Classificar com IA ≈ R$ ..."`, or `"Importe ou crie o programa..."` when `motivo === 'sem_topicos'`); clicking `Classificar com IA` triggers `POST /provas/classificacao` (handles `confirmar` alert too), polls `GET /provas/classificacao`, and reloads `/provas` on `"pronto"`.
  - Clicking `+ tópico` / removing topic chip calls `PUT /provas/questoes/{id}/topicos` and updates tags immediately.
  - Opening `ProvasAntigas` with `questao` prop targeting an untagged/other-unit question automatically widens filters so the question opens in `DetalheQuestao`.
  - When `/questoes/{id}/recorte` fails (`onerror`), `DetalheQuestao` with `ehProva` displays `<img src="/api/materias/ab/fontes/{fid}/pagina/{pagina_pdf}">`.

- [ ] **Step 2: Run frontend tests to verify failure**

Run in `_app\frontend`:
```powershell
npx vitest run src/estado/marcacoes.test.ts src/rotas/rota.test.ts src/rotas/Hoje.test.ts src/componentes/ProvasAntigas.test.ts
```
Expected: FAIL.

- [ ] **Step 3: Implement `marcacoes.svelte.ts`, `rota.ts`, `App.svelte`, and `DetalheQuestao.svelte`**

1. `marcacoes.svelte.ts`: change line 43 to `if (estadoMateria.painel && r.placar) estadoMateria.painel.placar = r.placar`.
2. `rota.ts`: add `aba?: 'listas' | 'provas' | null` to `materia` variant; parse `?aba=provas` on `area === 'listas'`; serialize `?aba=provas` (or `&aba=provas` if `sessao` present) in `montarHash`.
3. `App.svelte`: pass `aba={rota.aba ?? null}` to `<Listas {painel} questao={rota.questao ?? null} sessao={rota.sessao ?? null} aba={rota.aba ?? null} />`.
4. `DetalheQuestao.svelte`:
   - Accept optional `ehProva?: boolean` prop (`= false`), and relax `lista` & `questao` prop types structurally so both `ListaComQuestoes`/`Questao` and `ProvaSaida`/`QuestaoProvaSaida` fit cleanly without unsafe casts.
   - Caption for `daLista`: `{ehProva ? 'Prova' : 'Lista'}` · `{ehProva ? 'prova inteira ↗' : 'lista inteira ↗'}`.
   - When `recorteLista === 'falhou'` and `ehProva && lista.fonte_id !== null`, also render `<div class="folha-pagina"><img src={`${API_BASE}/api/materias/${encodeURIComponent(uid)}/fontes/${lista.fonte_id}/pagina/${questao.pagina_pdf ?? 1}`} ... /></div>` alongside `enunciado` & PDF link.

- [ ] **Step 4: Implement `ProvasAntigas.svelte`, update `Listas.svelte`, and update `Hoje.svelte`**

1. `_app/frontend/src/componentes/ProvasAntigas.svelte`:
   - Uses `ProvasSaida`, `ClassificacaoProvasEstado`, `EstimativaProvasSaida` from `../api/tipos`.
   - On mount / `uid` change: fetches `/provas`, `/provas/classificacao/estimativa`, `/provas/classificacao` (if `estado === 'classificando'`, starts 2 s polling interval until `'pronto'` or `'erro'`, cleaning up on destroy).
   - **Banner:** displays untagged count + `Classificar com IA` + `≈ R$ X,XX` (or missing syllabus message for `sem_topicos`, cap confirm alert for `confirmar`, error notice for `sem_chave`/`teto_atingido`/`erro`, live `"Classificando lote A de B (X/Y questões)…"` progress, plus secondary `"Reclassificar todas"` link when already tagged).
   - **Filter bar:**
     - Topic scope `<select>`: `Todos os tópicos da {painel.unidade}ª unidade` (value `'unidade'`), topics in `painel.unidade` (`'t:<id>'`), `Sem tópico` (`'sem'`), `Todas as unidades` (`'todas'`);
     - Checkbox `Incluir fora da ementa` (`incluirFora`): additive (`OR q.fora_ementa`);
     - Exam `<select>`: `Todas as provas` or exam `id`;
     - Checkbox `Só não feitas` (`soNaoFeitas`).
   - **Deep-link auto-widen:** if `questao` prop is passed and isn't in `visiveis`, automatically widen scope (`'sem'` if untagged, toggle `incluirFora` if `fora_ementa`, or `'todas'` if another unit's topic) and select it.
   - **Left column & Right detail:** exam list grouped newest-first with numbered question pills (`ok`/`err`/`dub`/`resolvida`), keyboard shortcuts (`1/2/3/0`, `←/→`, `N`), topic chips bar above `<DetalheQuestao ehProva ... />` for 1-click remove / `+ tópico` add / `fora da ementa` toggle, and section/summary/formula resolution from `dados.topicos`.
2. `_app/frontend/src/rotas/Listas.svelte`:
   - Accept `aba?: 'listas' | 'provas' | null = null`.
   - Render `[ Listas ] [ Provas antigas ]` tab header **even when `painel.listas.length === 0`** (so a student who only uploaded past exams can still access `Provas antigas`!).
   - Guard both the auto-session-redirect `$effect` and `teclaPraticar` with `if (aba === 'provas') return`.
   - Render `<ProvasAntigas {painel} {questao} />` when `aba === 'provas'`.
3. `_app/frontend/src/rotas/Hoje.svelte`:
   - Key `{#each}` in `Para revisar` by `` `${g.lista_id}-${g.unidade ?? 'sem'}` ``.
   - Put `g.unidade === null` groups in `revisarDaUnidade` (not `revisarOutras`).
   - Guard `{#if g.unidade !== null && g.unidade !== dados.unidade}<span class="suave unidade">{nomeUnidade(g.unidade)}</span>{/if}` and add `{#if g.eh_prova}<span class="suave unidade">prova</span>{/if}`.
   - Update `abrirQuestao(id, unidade, sessaoId, aba)` and `primeiraRevisar` to navigate with `aba: g.eh_prova ? 'provas' : undefined` and `unidade: g.unidade ?? dados.unidade ?? painel.unidade_atual ?? 1`.

- [ ] **Step 5: Run full frontend checks & build**

Run in `_app\frontend`:
```powershell
npm run check && npm test && npm run build
```
Expected: `svelte-check` 0 errors, all Vitest suites PASS, `vite build` succeeds.

- [ ] **Step 6: Commit**
```powershell
git add _app/frontend/src/estado/marcacoes.svelte.ts _app/frontend/src/estado/marcacoes.test.ts _app/frontend/src/rotas/rota.ts _app/frontend/src/rotas/rota.test.ts _app/frontend/src/App.svelte _app/frontend/src/componentes/DetalheQuestao.svelte _app/frontend/src/componentes/ProvasAntigas.svelte _app/frontend/src/componentes/ProvasAntigas.test.ts _app/frontend/src/rotas/Listas.svelte _app/frontend/src/rotas/Hoje.svelte _app/frontend/src/rotas/Hoje.test.ts
git commit -m "feat(frontend): add Praticar > Provas antigas UI and Hoje review support"
```

---

## Task 9: Real-AI Evaluation Harness (`provas-ia`) & Documentation

**Files:**
- Create: `_app/backend/estudos/avaliacao/gabaritos/provas_ga.toml`
- Create: `_app/backend/estudos/avaliacao/provas_ia.py`
- Modify: `_app/backend/estudos/avaliacao/__main__.py`
- Create: `_app/backend/tests/test_avaliacao_provas_ia.py`
- Modify: `docs/guia.md`, `docs/servidor.md`

**Interfaces:**
- **Consumes:** `parsers.prova.extrair_prova`, `provas.classificar.classificar_em_lotes`, `GeminiLeitor` / `LeitorFalso`.
- **Produces:** `python -m estudos.avaliacao provas-ia [--modelos gemini-4-neon,gemini-3.8-flash] [--pasta ...] [--gravar]` comparing models on primary-topic recall, off-syllabus `fora_ementa` accuracy, latency, and cost. **Never runs live Gemini calls in automated pytest suites.**

- [ ] **Step 1: Write failing test in `tests/test_avaliacao_provas_ia.py`**

Using `LeitorFalso` + temporary SQLite DB with sample GA topics and 5 synthetic/fixture questions (4 in-syllabus + 1 off-syllabus matrix question):
- Verify `avaliar_modelos(...)` computes exact `recall_topico`, `fora_ementa_recall`, `falso_positivo_ementa`, `custo_brl`, and `tabela_provas(...)` renders Markdown comparison rows.

- [ ] **Step 2: Run test to verify failure**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe tests/test_avaliacao_provas_ia.py -v
```
Expected: FAIL.

- [ ] **Step 3: Create `gabaritos/provas_ga.toml`, `avaliacao/provas_ia.py`, update `avaliacao/__main__.py`, and update docs**

- Inspect `_dev-provas/geometria-analitica/` (`EE1 26.1.pdf`, `EE2 26.1.pdf`, `EE3 26.1.pdf`, `Final 26.1.pdf`, `EE1 23.1.pdf`) to record exact hand-verified ground truth in `gabaritos/provas_ga.toml` (only if not yet created; include GA topics + expected primary topic substrings & `fora_ementa` flags for `EE1 23.1` matrices/quadratic questions).
- Implement `estudos/avaliacao/provas_ia.py` and hook `"provas-ia"` subcommand in `estudos/avaliacao/__main__.py`.
- Document Past-Exam Bank usage in `docs/guia.md` (how to drop UFPE exam PDFs, 1-click batch confirm, `Praticar → Provas antigas`, AI topic-tagging, manual chips, `Para revisar`) and `[provas]` configuration in `docs/servidor.md`.

- [ ] **Step 4: Run full backend & frontend test suites (zero network)**

Run in `_app\backend`:
```powershell
.\.venv\Scripts\pytest.exe
```
Run in `_app\frontend`:
```powershell
npm run check && npm test && npm run build
```
Expected: 100% PASS with zero Gemini API spend. *(Real-AI `python -m estudos.avaliacao provas-ia --gravar` run happens only after explicit user confirmation.)*

- [ ] **Step 5: Commit**
```powershell
git add _app/backend/estudos/avaliacao/gabaritos/provas_ga.toml _app/backend/estudos/avaliacao/provas_ia.py _app/backend/estudos/avaliacao/__main__.py _app/backend/tests/test_avaliacao_provas_ia.py docs/guia.md docs/servidor.md
git commit -m "feat(eval,docs): add provas-ia benchmark harness and documentation"
```
