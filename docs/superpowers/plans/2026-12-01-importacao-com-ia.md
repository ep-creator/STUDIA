# Smart import with Gemini: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a "Ler com IA" button that sends a planning document (PDF, photo or text, also pasted) to Gemini. Gemini
fills the existing program, calendar and course-info drafts, which the user corrects on the review screen and
confirms.

**Architecture:** the rule parsers keep running on upload. A new `importacao/ia.py` builds one JSON-mode Gemini call
and validates the output (`importacao/ia_rascunhos.py`). It converts the output into the existing draft shapes,
stores the raw read in a new `leitura_ia` table, and creates sibling drafts for the other kinds of content.
`confirmar`, `editar` and the undo history are unchanged. The frontend gains a `LerComIA` component, paste support,
and correction controls on the three review views.

**Tech stack:**
- backend: Python 3.13, FastAPI, SQLite (per-subject `materia.db`), httpx, PyMuPDF, pytest;
- frontend: Svelte 5, TypeScript, Vitest with Testing Library;
- AI: Gemini REST `v1beta`.

**Spec:** [docs/superpowers/specs/2026-12-01-importacao-com-ia-design.md](../specs/2026-12-01-importacao-com-ia-design.md)
(read it alongside this plan; § numbers below refer to it).

## Global constraints

- **No new dependencies,** backend or frontend.
- **Settings,** flat keys in `[importacao]`:

  | Field | Default |
  |---|---|
  | `importacao_ia_modelo` | `"gemini-3.8-flash"` |
  | `importacao_ia_tempo_limite_s` | `75` |
  | `importacao_ia_max_paginas` | `20` |
  | `importacao_ia_max_mb` | `12` |

- **Accepted uploads:** `.pdf`, `.jpg`/`.jpeg`, `.png`, `.webp`, `.txt`. Checked by **both** extension and content.
  **No `.docx`.**
- **Allowed event types:** `aula`, `prova`, `segunda_chamada`, `exame_final`, `extra`, `feriado`.
- **Nothing reaches the course before "Confirmar".** `confirmar` and `_aplicar_*` are not changed.
- **The cost of every Gemini call is recorded** in `gasto_ia.db` (`Gasto.registrar`), even when the output is
  invalid or the import was discarded during the call.
- **The rule parsers' behavior for PDFs must not change.** All existing tests stay green.
- **UI copy is in Portuguese,** using the exact strings in the steps below.
- **Commands:**
  - backend tests: `.venv/Scripts/python.exe -m pytest -q` in `_app/backend`;
  - frontend tests: `npx vitest run` in `_app/frontend`;
  - frontend checks: `npm run check` and `npm run build` in `_app/frontend`;
  - types: `npm run tipos -- <openapi.json>` (see Task 10).
- **Commit messages:** in Portuguese, conventional prefix (`feat:`, `fix:`, `test:`, `docs:`), ending with the
  `Co-Authored-By` line the session gives.

## Review focus

These are inputs the spec implies but doesn't spell out, ordered by how likely they are to bite a real user. Each
line names the task that pins it with a test.

1. **Reading again over a draft the user already corrected.** They'd expect a "Substituir o rascunho atual?"
   question, not silently losing their edits. → Task 10, `LerComIA.test.ts`.
2. **A phone photo in HEIC, or one over 12 MB.** They'd expect a clear message ("use JPG ou PNG" / "máx. 12 MB"),
   not a generic error. → Task 4 (HEIC refused on upload) and Task 7 (oversized refused before any call).
3. **A document with no planning content for this course** (e.g. the Área II calendar when the course isn't in it).
   They'd expect "A IA não encontrou planejamento desta disciplina neste arquivo", the draft unchanged, and the cost
   shown. → Task 7.
4. **A scanned PDF with no text layer.** The rules give an empty draft; "Ler com IA" must still be offered and
   estimated by page count. → Task 7 (estimate) and Task 10 (button prominence).
5. **A course with 2 units, or 4.** A 2-unit draft must confirm into exactly 2 units, with nothing assuming 3.
   → Task 6.

---

## File map

**Backend** (`_app/backend/estudos/`):

| File | Change | Responsibility |
|---|---|---|
| `agente/modelo.py` | modify | `LeitorIA` protocol, `GeminiLeitor`, `LeitorFalso` |
| `config.py`, `../../config.toml` | modify | The four `importacao_ia_*` settings, plus the price check |
| `db/migracoes/0008_leitura_ia.sql` | create | `leitura_ia` table, `importacao.leitura_ia_id` |
| `modelos.py` | modify | `LeituraIA` dataclass; `Importacao.leitura_ia_id` |
| `repos/leituras_ia.py` | create | Store and load reads |
| `repos/importacoes.py` | modify | `vincular_leitura`, `pendentes_da_fonte`, read the new column |
| `importacao/formatos.py` | create | Detect the upload format; read text files safely |
| `importacao/pipeline.py` | modify | Non-PDF upload, `reprocessar` without `abrir_pdf`, pending re-upload, sibling helper |
| `importacao/ia_rascunhos.py` | create | Validate and normalize the AI output; convert it into drafts |
| `importacao/ia.py` | create | Schema, prompt, estimate, `ler_com_ia` |
| `importacao/prompts/planejamento.md` | create | System instruction (Portuguese) |
| `api/importacoes.py`, `api/respostas.py` | modify | Upload formats, `ler-com-ia`, `estimativa-ia`, `leitura_ia` in the output |
| `rag/indexador.py`, `api/fontes.py` | modify | Skip / refuse non-PDF sources |
| `avaliacao/importacao_ia.py`, `avaliacao/__main__.py` | create / modify | Evaluation against confirmed data |

The `pyproject.toml` `package-data` gains `importacao/prompts/*.md`.

**Frontend** (`_app/frontend/src/`):

| File | Change | Responsibility |
|---|---|---|
| `api/proposta.ts` | modify | Draft types: `revisar` on topics; `LeituraIA` |
| `componentes/PropostaCalendario.svelte` | modify | Expandable date list; edit, move, remove; keys |
| `componentes/PropostaPrograma.svelte` | modify | Rename, remove; "conferir" mark |
| `componentes/PropostaTurma.svelte` | modify | Edit professor, email, criteria; remove items |
| `componentes/LerComIA.svelte` | create | Button, estimate, cap dialog, busy state, badge, note, siblings |
| `componentes/AreaSoltar.svelte` | modify | New formats; Ctrl+V; "Colar texto" |
| `componentes/FilaImportacao.svelte` | modify | Type next to the file name |
| `rotas/Importacao.svelte` | modify | Mount `LerComIA`; pass `alterar` to the calendar and course-info views |
| `componentes/VisualizadorPdf.svelte` | modify | Image and text sources |
| `api/tipos.gerados.ts` | regenerate | — |

---

### Task 1: The Gemini JSON reader

**Files:**
- Modify: `_app/backend/estudos/agente/modelo.py`
- Test: `_app/backend/tests/test_agente_leitor.py`

**Interfaces:**
- Consumes: `Uso`, `ErroModelo`, `_motivo_http`, `_URL` pattern in `agente/modelo.py`.
- Produces:
  - `class LeitorIA(Protocol)`, with `nome: str` and `def ler_json(self, sistema: str, partes: list[dict], esquema: dict) -> tuple[dict, Uso]`;
  - `class GeminiLeitor(chave: str, modelo: str, tempo_limite_s: int, transporte: httpx.BaseTransport | None = None)`;
  - `class LeitorFalso(respostas: list[dict | ErroModelo], uso: Uso = Uso(1000, 500), nome: str = "gemini-3.8-flash")`,
    which records each call in `.pedidos: list[tuple[str, list[dict], dict]]`.

- [ ] **Step 1: Write the failing tests** with `httpx.MockTransport`:
  - `test_pedido_em_modo_json`: the POST URL ends in `:generateContent` (not `stream`);
    `generationConfig.responseMimeType == "application/json"`; `generationConfig.responseSchema` is the schema
    passed in; `generationConfig.temperature == 0`; `generationConfig.thinkingConfig.thinkingBudget == 1024`;
    `systemInstruction.parts[0].text` is the system text; `contents[0].parts` equals the `partes` passed in.
  - `test_le_json_e_uso`: a response whose parts are `[{"thought": True, "text": "pensando"}, {"text": "{\"a\": 1}"}]`,
    with `usageMetadata = {"promptTokenCount": 100, "candidatesTokenCount": 20, "thoughtsTokenCount": 5}`, returns
    `({"a": 1}, Uso(100, 25))`.
  - `test_json_invalido_leva_o_uso`: text `"{nao e json"` raises `ErroModelo` with `motivo == "resposta_invalida"`
    and `e.uso == Uso(100, 25)`.
  - `test_max_tokens_leva_o_uso`: `finishReason == "MAX_TOKENS"` raises `ErroModelo("resposta_invalida")` with the
    `uso` attached.
  - `test_erros_http`: 403 → `chave_invalida`; 429 → `limite_de_uso`; 500 → `indisponivel`.
  - `test_tempo_esgotado`: a transport that raises `httpx.ReadTimeout` → `ErroModelo("tempo_esgotado")`.
  - `test_leitor_falso`: returns the queued dicts in order, records `pedidos`, and raises a queued `ErroModelo`.

- [ ] **Step 2: Run them to verify they fail.**
  Run: `.venv/Scripts/python.exe -m pytest tests/test_agente_leitor.py -q`. Expected: ImportError on `GeminiLeitor`.

- [ ] **Step 3: Implement `LeitorIA`, `GeminiLeitor` and `LeitorFalso`** in `agente/modelo.py`.
  - URL: `https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent`, key in the
    `x-goog-api-key` header (same as the streaming client).
  - Parse `candidates[0].content.parts`, joining the `text` of the parts without `thought`.

- [ ] **Step 4: Run the tests to verify they pass.** Same command. Expected: all pass.

- [ ] **Step 5: Commit:** `feat(ia): leitor do Gemini em modo JSON para a importação`.

---

### Task 2: Settings for the AI read

**Files:**
- Modify: `_app/backend/estudos/config.py`, `_app/config.toml`
- Test: `_app/backend/tests/test_config_camadas.py`

**Interfaces:**
- Produces these `Settings` fields:
  - `importacao_ia_modelo: str = "gemini-3.8-flash"`;
  - `importacao_ia_tempo_limite_s: int = 75`;
  - `importacao_ia_max_paginas: int = 20`;
  - `importacao_ia_max_mb: int = 12`.

  They're read from `[importacao]` keys `ia_modelo`, `ia_tempo_limite_s`, `ia_max_paginas` and `ia_max_mb`.

- [ ] **Step 1: Write the failing tests:**
  - `test_defaults_da_leitura_ia`: `carregar_settings(tmp/_app, ambiente={})` has the four defaults above.
  - `test_leitura_ia_pelo_config_toml`: `[importacao]` with `ia_modelo = "gemini-4-neon"` and
    `ia_max_paginas = 10` → both read.
  - `test_modelo_sem_preco_recusa`: `[importacao] ia_modelo = "modelo-x"` → `carregar_settings` raises `ValueError`
    whose message contains `"modelo-x"` and `"[agente.precos]"`.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement.**
  - Add the four fields and the `_MAPA_TOML["importacao"]` entries.
  - The price check goes at the end of `carregar_settings`:
    `if s.importacao_ia_modelo not in s.agente_precos: raise ValueError(...)`.
  - Document the four keys, commented with their defaults, in `_app/config.toml` under `[importacao]`.

- [ ] **Step 4: Run the tests to verify they pass;** then the whole backend suite (the price check must not break
  existing configs).

- [ ] **Step 5: Commit:** `feat(ia): configuração da leitura com IA`.

---

### Task 3: Storing a read (`leitura_ia`)

**Files:**
- Create: `_app/backend/estudos/db/migracoes/0008_leitura_ia.sql` (exactly the SQL in spec §5.6),
  `_app/backend/estudos/repos/leituras_ia.py`
- Modify: `_app/backend/estudos/modelos.py`, `_app/backend/estudos/repos/importacoes.py`,
  `_app/backend/estudos/api/importacoes.py` (`_saida`), `_app/backend/estudos/api/respostas.py`
- Test: `_app/backend/tests/test_repos_leituras_ia.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class LeituraIA`, with fields `id: int`, `fonte_id: int`, `modelo: str`,
    `tokens_entrada: int`, `tokens_saida: int`, `custo_brl: float`, `resultado: dict`, `avisos: list[str]` and
    `lida_em: str`;
  - `Importacao.leitura_ia_id: int | None = None`, added as the **last** field so existing constructors still work;
  - `leituras_ia.registrar(con, fonte_id: int, modelo: str, tokens_entrada: int, tokens_saida: int, custo_brl: float, resultado: dict, avisos: list[str]) -> int`;
  - `leituras_ia.obter(con, leitura_id: int) -> LeituraIA`;
  - `importacoes.vincular_leitura(con, importacao_id: int, leitura_id: int) -> None`;
  - `importacoes.pendentes_da_fonte(con, fonte_id: int) -> list[Importacao]`: state `proposta`, oldest first;
  - `ImportacaoSaida.leitura_ia: LeituraIAResumo | None`, where
    `LeituraIAResumo = {modelo: str, custo_brl: float, lida_em: str, observacoes: str, avisos: list[str]}`.
    `observacoes` comes from `resultado.get("observacoes", "")`;
  - `_saida(imp, con)` now takes the connection, and every caller in `api/importacoes.py` is updated.

- [ ] **Step 1: Write the failing tests:**
  - `test_migracao_em_banco_existente`: a subject created before (migration 0007 only) opens fine, and
    `importacoes.obter(...).leitura_ia_id is None`.
  - `test_registrar_e_obter`: round-trips every field; `resultado` and `avisos` come back as `dict` / `list`.
  - `test_vincular_e_saida`: after `vincular_leitura`, `GET /importacoes/{id}` has
    `leitura_ia == {"modelo": ..., "custo_brl": ..., "lida_em": ..., "observacoes": "nota", "avisos": ["a"]}`. Without
    a read, `leitura_ia` is `None`.
  - `test_pendentes_da_fonte`: two imports of one source (one `proposta`, one `confirmada`) → only the pending one,
    in id order.
  - `test_apagar_fonte_apaga_leitura`: deleting the `fonte` row cascades the read.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement.** Writes go directly through `con`, outside `operacao`, like `importacoes.criar`.

- [ ] **Step 4: Run the tests to verify they pass;** then `test_api_importacoes.py`, `test_importacao_pipeline.py`
  and `test_openapi_tipado.py`.

- [ ] **Step 5: Commit:** `feat(ia): tabela leitura_ia e a leitura na saída da importação`.

---

### Task 4: Uploading images and text

**Files:**
- Create: `_app/backend/estudos/importacao/formatos.py`
- Modify: `_app/backend/estudos/api/importacoes.py` (`enviar`), `_app/backend/estudos/importacao/pipeline.py`
- Test: `_app/backend/tests/test_importacao_formatos.py`, `_app/backend/tests/test_api_importacoes.py`

**Interfaces:**
- Consumes: `importacoes.pendentes_da_fonte` (Task 3).
- Produces:
  - `formatos.detectar(inicio: bytes, nome: str) -> str`, returning `"pdf" | "imagem" | "texto"`. It raises
    `DadoInvalido` when the extension and the content disagree, or the format is unknown.
  - `formatos.mime(caminho: Path) -> str`: `application/pdf`, `image/jpeg`, `image/png`, `image/webp` or
    `text/plain`.
  - `formatos.ler_texto(caminho: Path) -> str`: UTF-8 (with BOM), falling back to cp1252. It raises
    `DadoInvalido("O texto tem caracteres que não são de texto.")` on NUL or other control bytes (other than tab,
    newline and carriage return).
  - `pipeline.receber_arquivo(con, raiz, origem, nome_original, settings, formato: str = "pdf") -> Importacao`.
  - `pipeline.rascunho_vazio(tipo: str) -> dict`: the empty draft of each type, the same shape the rule parsers
    return when they find nothing.

- [ ] **Step 1: Write the failing tests:**
  - **`test_detectar`:**
    - `%PDF` + `a.pdf` → `pdf`;
    - JPEG (`\xff\xd8\xff`), PNG (`\x89PNG`) and WEBP (`RIFF....WEBP`) with matching extensions → `imagem`;
    - `a.txt` with plain bytes → `texto`;
    - `%PDF` + `a.png` → `DadoInvalido`;
    - `a.exe` → `DadoInvalido`;
    - `a.heic` → `DadoInvalido` whose message contains `"JPG ou PNG"` (review focus 2).
  - **`test_ler_texto`:** UTF-8 with BOM, and cp1252 `"Geometria Analítica"`, both decode; `b"a\x00b"` →
    `DadoInvalido`.
  - **`test_enviar_imagem`** (API, multipart): a PNG returns 201, `tipo == "outro"`, `pendencias >= 1`; the file is
    stored under `fontes/documentos/` with the `.png` extension; `fonte.paginas == 1`.
  - **`test_enviar_texto_cp1252`:** a cp1252 `.txt` returns 201.
  - **`test_enviar_texto_binario_recusado`:** returns 422, and no `fonte` row is created.
  - **`test_pdf_continua_igual`:** an existing PDF upload test still passes, with the same draft.
  - **`test_reenvio_com_rascunho_pendente_qualquer`:** create a sibling import for the same source with
    `importacoes.criar`; confirm the newer one; upload the same file again → returns the older pending one (200).
  - **`test_reprocessar_imagem_sem_abrir_pdf`:** `POST …/tipo {"tipo": "calendario"}` on a PNG import returns 200
    with `rascunho_vazio("calendario")` plus the classification. Then `{"tipo": "outro"}` returns a draft with
    `pendencias == 0`, so "Guardar como referência" works.
  - **`test_reprocessar_imagem_como_livro_recusado`:** `{"tipo": "livro"}` on a PNG → 422 with
    `"Livros e listas precisam ser PDF."`.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement.**
  - **`enviar`:** keep the first 16 bytes; after streaming to the temporary file (named with the detected
    extension), call `formatos.detectar`. For `texto`, also call `ler_texto` to validate. Pass `formato` on.
    Remove the "só PDFs" error.
  - **`receber_arquivo`:**
    - **re-upload:** use `pendentes_da_fonte(...)[0]` for any pending import;
    - **non-PDF:** no `abrir_pdf` and no classifier. Register the `fonte` as `tipo="outro"` with `paginas=1`, in
      `PASTA_POR_TIPO["outro"]`. The draft is the "outro" draft plus
      `"observacao": "Use \"Ler com IA\" para extrair o planejamento."` and `"revisar": True`.
  - **`reprocessar`:**
    - a non-PDF source with type `livro`/`lista`/`slides`/`prova` → `DadoInvalido("Livros e listas precisam ser
      PDF.")`;
    - a non-PDF source with any other type → `rascunho_vazio(tipo)` with no file opened (the `leitura_ia` branch
      comes in Task 7);
    - a PDF → unchanged.

- [ ] **Step 4: Run the tests to verify they pass;** then the whole backend suite.

- [ ] **Step 5: Commit:** `feat(importacao): fotos e textos no envio, sem abrir como PDF`.

---

### Task 5: Image and text sources across the app

**Files:**
- Modify: `_app/backend/estudos/rag/indexador.py`, `_app/backend/estudos/api/fontes.py`,
  `_app/frontend/src/componentes/VisualizadorPdf.svelte`
- Test: `_app/backend/tests/test_rag_indexador.py`, `_app/backend/tests/test_api_fontes_historico.py`,
  `_app/frontend/src/componentes/VisualizadorPdf.test.ts`

**Interfaces:**
- Consumes: sources registered as `outro` with `.png`/`.jpg`/`.webp`/`.txt` paths (Task 4).

- [ ] **Step 1: Write the failing tests:**
  - **`test_fonte_imagem_indexada_uma_vez_sem_aviso`:** a PNG source; sync twice. The first sync records it in
    `estado`; neither sync adds a warning mentioning the file; the second sync doesn't reread it.
  - **`test_pagina_de_fonte_nao_pdf`:** `GET …/fontes/{id}/pagina/1` on a `.txt` source → 422, with
    `"não é um PDF"`.
  - **Frontend:**
    - `VisualizadorPdf` with `fonte.caminho = "fontes/documentos/x.png"` renders an `<img>` whose `src` contains
      `/arquivos/`;
    - with `.txt`, it renders a link with the text "abrir" to the file;
    - with `.pdf`, it behaves as before.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement.**
  - **Indexer:** in the source reader, before `ler_paginas_limpas`, a suffix other than `.pdf` returns `0`.
  - **Page image:** in `pagina_em_png`, the same suffix check raises `DadoInvalido("Esta fonte não é um PDF.")`.
  - **Viewer:** branch on the file extension.

- [ ] **Step 4: Run the tests to verify they pass;** then the backend suite and `npx vitest run`.

- [ ] **Step 5: Commit:** `fix: fontes de imagem e texto na busca, na página e na Biblioteca`.

---

### Task 6: Validating and converting the AI output

**Files:**
- Create: `_app/backend/estudos/importacao/ia_rascunhos.py`
- Test: `_app/backend/tests/test_importacao_ia_rascunhos.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class ContextoLeitura`, with fields `nome_materia: str`, `periodo: str | None`,
    `ano_padrao: int` and `unidades: list[tuple[int, str]]`;
  - `janela_semestre(periodo: str | None, ano_padrao: int) -> tuple[date, date]`:
    - anchored at `YYYY-04-01` (`.1`), `YYYY-10-01` (`.2`), otherwise `YYYY-07-01` of `ano_padrao`;
    - runs from 6 months before to 12 months after the anchor;
  - `validar(saida: dict, ctx: ContextoLeitura) -> tuple[dict, list[str]]`: the normalized output, in the same
    shape as the schema, plus warnings in Portuguese. Rules are in spec §5.5;
  - `para_rascunhos(saida: dict) -> dict[str, dict]`: maps `"programa"`, `"calendario"` and `"turma"` to the draft
    in the exact shapes `_propor_programa`, `_propor_calendario` and `_propor_turma` produce. Only non-empty parts
    are included. Every item carries `revisar`;
  - `mais_rica(rascunhos: dict[str, dict]) -> str`: the type with the most dates plus topics. Ties go in the order
    `calendario`, `programa`, `turma`.

- [ ] **Step 1: Write the failing tests** (pure functions, no database). Use `ctx = ContextoLeitura("Cálculo 2",
  "2026.2", 2026, [])` unless the test says otherwise.
  - **`test_janela`:**
    - `("2026.2", 2026)` → `(2026-04-01, 2027-10-01)`;
    - `("2026.1", 2026)` → `(2025-10-01, 2027-04-01)`;
    - `(None, 2026)` → `(2026-01-01, 2027-07-01)`.
  - **`test_data_fora_da_janela_fica_para_conferir`:** a class on `2028-01-10` is kept with `revisar: True`, plus a
    warning.
  - **`test_data_absurda_sai`:** `2029-03-01`, more than 2 years from 2026, is dropped, with a warning.
  - **`test_semestre_2_dezembro_janeiro`:** `2026-12-15` and `2027-01-20` are kept with `revisar: False`.
  - **`test_descartes`:** these are dropped, each with a warning:
    - an event type `"palestra"`;
    - unit `0` and unit `13`;
    - an invalid date `"2026-02-30"`;
    - `criterios` as a string;
    - an empty topic title.
  - **`test_duplicados`:** two classes with the same `(data, unidade)` collapse into one.
  - **`test_horarios`:** `"8h"` → `None`; `"08:00"` is kept.
  - **`test_certeza`:** `certeza: "baixa"` → `revisar: True`; `"alta"` → `False`.
  - **`test_colocacao`:**
    - a class with `unidade: 2` goes into unit 2's `aulas`;
    - a class with `unidade: null` goes into `eventos` with `tipo == "aula"`;
    - a `feriado` with `unidade: 1` goes into unit 1's `aulas`;
    - an exam with `unidade: 3` goes to unit 3's `prova`;
    - `segunda_chamada` goes into `eventos`;
    - `ano` is the year of the first date.
  - **`test_turma`:** `dia` from 0 to 6 is kept; 7 is dropped. `papel` is `principal`/`complementar`.
    `horarios == [[0, "08:00", "10:00"]]`; `criterios == ["a", "b"]`.
  - **`test_rascunhos_confirmam`** (uses the `con` / `materia` fixtures):
    - each draft from `para_rascunhos` goes through `pipeline.derivar` and `pipeline._aplicar` without error;
    - the program gives units and topics with the same titles;
    - the calendar gives the same event count;
    - the course info gives one criterion row per item.
  - **`test_duas_unidades`** (review focus 5): a program with units 1 and 2 confirms into exactly 2 units.
  - **`test_parte_vazia_nao_entra`:** a calendar with no classes, exams or events is absent from `para_rascunhos`.
  - **`test_mais_rica`:** a calendar with 10 dates beats a program with 6 topics; equal counts → `calendario`.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement `ia_rascunhos.py`.** Absurd means more than 730 days from
  `date(ctx.ano_padrao, 7, 1)`. Text limits: titles 200 characters, `descricao` 300 characters.

- [ ] **Step 4: Run the tests to verify they pass.**

- [ ] **Step 5: Commit:** `feat(ia): validação da leitura e conversão para os rascunhos`.

---

### Task 7: `ler_com_ia`: the read itself

**Files:**
- Create: `_app/backend/estudos/importacao/ia.py`, `_app/backend/estudos/importacao/prompts/planejamento.md`
- Modify: `_app/backend/estudos/importacao/pipeline.py` (`reprocessar`, sibling helper),
  `_app/backend/pyproject.toml` (`package-data`: `"importacao/prompts/*.md"`)
- Test: `_app/backend/tests/test_importacao_ia.py`

**Interfaces:**
- Consumes:
  - `LeitorIA`, `LeitorFalso`, `ErroModelo`, `Uso` (Task 1);
  - the settings fields (Task 2);
  - `leituras_ia.*`, `importacoes.vincular_leitura`, `pendentes_da_fonte` (Task 3);
  - `formatos.mime`, `formatos.ler_texto`, `rascunho_vazio` (Task 4);
  - `ContextoLeitura`, `validar`, `para_rascunhos`, `mais_rica` (Task 6);
  - `Gasto` (`agente/gasto.py`), `ler_chave` (`agente/segredos.py`), `custo_brl` (`agente/custo.py`).
- Produces:
  - `ESQUEMA: dict`: spec §5.3 in the OpenAPI subset (`nullable`, `enum`);
  - `@dataclass(frozen=True) class Estimativa(paginas: int, custo_estimado_brl: float)`;
  - `estimar(con, raiz: Path, imp: Importacao, settings) -> Estimativa`:
    - input tokens = pages × 800 + 1 500 (a `.txt` counts `len(texto) // 4 + 1 500`);
    - output tokens = 3 000;
    - priced with `custo_brl(settings, settings.importacao_ia_modelo, ...)`;
  - `@dataclass(frozen=True) class ResultadoLeitura`, with fields `importacao: Importacao | None`,
    `irmas: list[int]`, `custo_brl: float`, `avisos: list[str]`, `motivo: str | None = None`,
    `total_mes: float | None = None` and `teto: float | None = None`;
  - `ler_com_ia(con, raiz: Path, importacao_id: int, settings, cliente: LeitorIA, tipo: str | None = None, confirmado: bool = False, hoje: date | None = None) -> ResultadoLeitura`;
  - `parte_da_leitura(con, imp: Importacao, tipo: str) -> dict | None`: the converted draft of that type from the
    import's read, or `None`;
  - `pipeline.criar_ou_atualizar_irma(con, fonte_id: int, tipo: str, rascunho: dict, leitura_id: int) -> int`;
  - exceptions:
    - `Conflito` when the import isn't `proposta` before or after the call;
    - `DadoInvalido("Arquivo grande demais para a leitura com IA (máx. 20 páginas / 12 MB).")`, with the numbers
      from the settings;
    - `ErroModelo`, passed through after recording its cost.

- [ ] **Step 1: Write the failing tests** with `LeitorFalso` and a subject from fixtures (an import created by
  uploading a small PDF through `receber_arquivo`).
  - **Gates (no call made unless noted):**
    - `test_sem_chave`: no key → `ResultadoLeitura(motivo="sem_chave")`, and `leitor.pedidos == []`.
    - `test_teto_rigido`: `teto_rigido=True`, with the month's total + the estimate over the cap →
      `motivo="teto_atingido"`; no call.
    - `test_confirmar`: the same without `teto_rigido` → `motivo="confirmar"`. With `confirmado=True`, it calls the
      model.
    - `test_estimativa_no_teto`: the cap uses `estimar(...)`, not `Gasto.estimativa()`. Pre-load `gasto_ia.db`
      with a R$ 5,00 tutor turn and set the cap at total + R$ 0,05. A R$ 0,02 estimate passes.
    - `test_arquivo_grande`: a 21-page PDF, or a file over 12 MB → `DadoInvalido` with the message above; no call.
  - **The request:**
    - `test_pedido_pdf`: the parts are `[{"inlineData": {"mimeType": "application/pdf", "data": <base64>}},
      {"text": "Extraia o planejamento desta disciplina."}]`.
    - The system text contains the subject name, `ano_padrao`, and the existing units.
    - `test_pedido_texto`: for a `.txt`, the first part is `{"text": <the file's text>}`.
  - **The result:**
    - `test_le_e_preenche`: a canned output with a calendar →
      - the import's draft equals `pipeline.derivar(...)` of `para_rascunhos(...)["calendario"]`;
      - `leitura_ia_id` is set; there's one `leitura_ia` row;
      - `custo_brl == custo_brl(settings, "gemini-3.8-flash", 1000, 500)`;
      - `gasto_ia.db` has one row with that cost.
    - `test_tipo_escolhido`: `tipo="programa"` with an output that has both a calendar and a program → the current
      import gets the program, and the calendar becomes a sibling.
    - `test_irmas`: program plus calendar plus course info, with no type chosen → the current import gets
      `mais_rica`; 2 siblings, `estado == "proposta"`, all pointing to the same read; `len(leitor.pedidos) == 1`.
    - `test_ler_de_novo_atualiza_irma`: reading the same import twice → still 2 siblings (updated); 2
      `leitura_ia` rows; the drafts point to the newest.
    - `test_nada_encontrado` (review focus 3): an output with no non-empty part →
      - the draft is unchanged and `irmas == []`;
      - `avisos` contains `"A IA não encontrou planejamento desta disciplina neste arquivo."`;
      - the cost is recorded, and the read is stored.
  - **Errors:**
    - `test_saida_invalida_registra_custo`: the fake raises `ErroModelo("resposta_invalida", uso=Uso(800, 40))` →
      re-raised; `gasto_ia.db` has the cost of 800/40; no `leitura_ia` row; the draft is unchanged.
    - `test_descartada_durante_a_chamada`: the fake discards the import when called → `Conflito`; the cost is
      recorded; nothing else written.
  - **Changing the type:** `test_reprocessar_usa_a_leitura`: after reading, `POST …/tipo {"tipo": "turma"}` →
    the draft equals `parte_da_leitura(con, imp, "turma")`, with no new call.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Write `prompts/planejamento.md`** with the rules in spec §5.3, using `{nome_materia}`,
  `{ano_padrao}` and `{unidades}` placeholders filled with `str.format`.

- [ ] **Step 4: Implement `ia.py`,** following the eight steps of spec §5.2.
  - The context comes from `materia.obter(con)` and `pipeline._ano_padrao(con, nome_do_arquivo)`, plus the existing
    units.
  - The type is retyped with the same `fonte.tipo` update `reprocessar` does.
  - **Before writing:** re-read the import with `importacoes.obter`. If it isn't `proposta` → raise `Conflito`.
  - **`reprocessar`:** when the import has `leitura_ia_id`, use `parte_da_leitura`; if it returns `None`, use
    `rascunho_vazio(tipo)`.

- [ ] **Step 5: Run the tests to verify they pass;** then the whole backend suite.

- [ ] **Step 6: Commit:** `feat(ia): ler o planejamento com o Gemini e preencher os rascunhos`.

---

### Task 8: API endpoints

**Files:**
- Modify: `_app/backend/estudos/api/importacoes.py`, `_app/backend/estudos/api/respostas.py`
- Test: `_app/backend/tests/test_api_importacoes_ia.py`

**Interfaces:**
- Consumes: `ia.estimar`, `ia.ler_com_ia`, `ResultadoLeitura` (Task 7); `GeminiLeitor` (Task 1).
- Produces:
  - `POST /api/materias/{uid}/importacoes/{id}/ler-com-ia`:
    - body `LerComIAEntrada(tipo: str | None = None, confirmado: bool = False)`;
    - answers `LeituraIASaida` = `{importacao: ImportacaoSaida | None, irmas: list[int], custo_brl: float,
      avisos: list[str], motivo: str | None, total_mes: float | None, teto: float | None}`;
  - `GET /api/materias/{uid}/importacoes/{id}/estimativa-ia` → `EstimativaIA` =
    `{paginas: int, custo_estimado_brl: float, pode: bool, motivo: str | None}`. `pode` is false with
    `"sem_chave"`, `"teto_atingido"` or `"grande_demais"`;
  - the reader factory: `request.app.state.leitor_ia` when set (tests), otherwise
    `GeminiLeitor(ler_chave(settings.estado_dir), settings.importacao_ia_modelo, settings.importacao_ia_tempo_limite_s)`.

- [ ] **Step 1: Write the failing tests** (TestClient, with `app.state.leitor_ia = LeitorFalso(...)`):
  - `test_ler_com_ia_ok`: 200; `importacao.leitura_ia.modelo == "gemini-3.8-flash"`; `custo_brl > 0`.
  - `test_motivos_sem_gasto`: no key → 200 with `motivo == "sem_chave"` and `importacao is None`.
  - `test_erros`:
    - `ErroModelo("tempo_esgotado")` → 504, with `{"erro", "motivo": "tempo_esgotado"}`;
    - `ErroModelo("indisponivel")` → 502;
    - a confirmed import → 409;
    - an oversized file → 422.
  - `test_ja_lendo`: with the `(materia_uid, id)` key already in the guard set → 409 with `"já está lendo"`.
  - `test_mesmo_id_em_duas_materias`: two subjects, each with import id 1, read at the same time (guard
    pre-populated for subject A only) → subject B reads fine.
  - `test_estimativa`: a 4-page PDF → `paginas == 4`, `pode is True`. Without a key → `pode is False`,
    `motivo == "sem_chave"`.
  - **`test_openapi_tipado`:** extend `ROTAS_DO_FRONTEND` with `("post", "…/ler-com-ia")` and
    `("get", "…/estimativa-ia")`.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement.**
  - **Guard:** module-level `_lendo: set[tuple[str, int]]` plus `_trava = threading.Lock()`, released in `finally`.
  - **Error mapping:** `ErroModelo` → `JSONResponse({"erro": e.detalhe or e.motivo, "motivo": e.motivo})`, with
    status 504 for `tempo_esgotado`, otherwise 502.

- [ ] **Step 4: Run the tests to verify they pass;** then the whole backend suite.

- [ ] **Step 5: Commit:** `feat(ia): rotas ler-com-ia e estimativa-ia`.

---

### Task 9: Correcting drafts on the review screen

**Files:**
- Modify:
  - `_app/frontend/src/componentes/PropostaCalendario.svelte`;
  - `_app/frontend/src/componentes/PropostaPrograma.svelte`;
  - `_app/frontend/src/componentes/PropostaTurma.svelte`;
  - `_app/frontend/src/api/proposta.ts` (`TopicoProposto.revisar?: boolean`);
  - `_app/frontend/src/rotas/Importacao.svelte`: pass `alterar` to the calendar and course-info views.
- Test: `_app/frontend/src/componentes/PropostaCalendario.test.ts`, `PropostaPrograma.test.ts`,
  `PropostaTurma.test.ts`
- Backend test: `_app/backend/tests/test_api_importacoes.py`

**Interfaces:**
- Consumes: the `alterar<T>(mudar: (p: T) => void)` pattern already used by `PropostaPrograma`.
- Produces:
  - `PropostaCalendario` props: `{ proposta: PropostaCalendario; alterar: (mudar: (p: PropostaCalendario) => void) => void; unidades: number[] }`.
    `unidades` drives the "move a class" select; `Importacao.svelte` already computes it;
  - `PropostaTurma` props: `{ proposta: PropostaTurma; alterar: (mudar: (p: PropostaTurma) => void) => void }`.

Every edit sets `revisar: false` on the edited item. The UI copy is exact: `"conferir"`, `"remover"`, `"N aulas ▸"`,
`"Gerais"`.

- [ ] **Step 1: Write the failing tests** (Testing Library plus `userEvent`).
  - **`PropostaCalendario.test.ts`:**
    - `lista as datas ao expandir`: a unit with 3 classes shows `"3 aulas ▸"`; clicking it shows 3 rows with
      `dd/mm`.
    - `unidade com dúvida já abre`: a unit with one `revisar` class starts expanded; that row has `"conferir"`.
    - `editar data`: changing a row's date input calls `alterar`. The resulting draft has the new ISO date and
      `revisar: false`.
    - `mover de unidade`: choosing unit 2 in a class's select moves it from `unidades[0].aulas` to
      `unidades[1].aulas`.
    - `remover`: "remover" on a row takes it out of the draft; the exam's "remover" sets `prova: null`.
    - `mesma data não quebra`: two events with the same `tipo` and `data` both render.
    - `prova e gerais com dúvida`: `u.prova.revisar` and a `revisar` course-level event both show `"conferir"`.
  - **`PropostaPrograma.test.ts`:**
    - `renomear`: editing a topic's title input → the draft has the new title and `revisar: false`;
    - `remover tópico`: removes the topic and its children;
    - `renomear unidade`;
    - `tópico com dúvida`: a topic with `revisar` shows `"conferir"`.
  - **`PropostaTurma.test.ts`:**
    - edit the professor and email fields;
    - remove a class time, a reference and a criterion;
    - edit a criterion's text.

    Each change goes through `alterar`.
  - **Backend (`test_api_importacoes.py`):** `test_rascunho_corrigido_confirma_o_corrigido`: `PUT` a calendar
    draft with a changed date, a class moved to another unit and a removed row, then confirm → the `evento` table
    has exactly the edited data. `PUT` a program draft with a renamed topic → after `GET`, that topic's `secoes`
    were recalculated for the new title.

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement the three views.**
  - **Keys:** `{#each}` loops are keyed by index.
  - **Layout:** rows stay one line each (date input, time inputs, unit select, "remover"), in the existing visual
    style. Collapsed by default except units with `revisar` items.

- [ ] **Step 4: Run them to verify they pass;** then `npm run check` and `npx vitest run`.

- [ ] **Step 5: Commit:** `feat(importacao): corrigir datas, tópicos e turma na revisão`.

---

### Task 10: Upload, paste, the "Ler com IA" button

**Files:**
- Create: `_app/frontend/src/componentes/LerComIA.svelte`, `_app/frontend/src/componentes/LerComIA.test.ts`,
  `_app/frontend/src/componentes/AreaSoltar.test.ts`
- Modify: `AreaSoltar.svelte`, `FilaImportacao.svelte` (and its test), `rotas/Importacao.svelte`,
  `api/proposta.ts`, `api/tipos.gerados.ts` (regenerated)

**Interfaces:**
- Consumes: the Task 8 endpoints and types.
- Produces:
  - `LerComIA` props: `{ base: string; imp: ImportacaoSaida; onlida: (r: LeituraIASaida) => void; onabrir: (id: number) => void }`;
  - `AreaSoltar` keeps `onarquivos`; paste produces `File` objects passed to the same callback.

- [ ] **Step 1: Write the failing tests.**
  - **`AreaSoltar.test.ts`:**
    - `accept` is exactly `application/pdf,.pdf,image/jpeg,image/png,image/webp,.txt,text/plain`;
    - a `paste` event with an image file calls `onarquivos` with one `File` named `colado-AAAA-MM-DD-HHMM.png`;
    - a paste with text of 20+ characters → one `.txt` `File` with that content;
    - text of 19 characters → no call;
    - a paste whose target is an `<input>` or `<textarea>` → no call;
    - "Colar texto" opens a textarea, and "Enviar" calls `onarquivos` with a `.txt` file.
  - **`LerComIA.test.ts`** (mock `requisitar`):
    - **prominence:** for an `outro` import, the button has the primary class; for a calendar, the secondary; for
      a `livro`, no button;
    - **estimate:** the label shows `"≈ R$ 0,04 · 4 páginas"` from `estimativa-ia`; `pode: false` with
      `sem_chave` shows `"Configure a chave do Gemini"` and disables the button;
    - **busy:** clicking shows `"Lendo com a IA…"` and a second click does nothing;
    - **confirm:** an answer with `motivo: "confirmar"` opens the confirm dialog, and accepting it re-posts with
      `confirmado: true`;
    - **replacing** (review focus 1): with a draft that already has content (`propostaVazia(...) === null` and
      type ≠ `outro`), clicking first asks `"Substituir o rascunho atual pela leitura da IA?"`. Cancelling sends
      nothing;
    - **badge:** after the read, it shows `"lido pela IA · gemini-3.8-flash · R$ 0,03"`, the `observacoes`, the
      warnings, and one link per sibling. Clicking a link calls `onabrir(id)`.
  - **`FilaImportacao.test.ts`:** each row shows the type name next to the file name (e.g. `"Calendário"`).

- [ ] **Step 2: Run them to verify they fail.**

- [ ] **Step 3: Implement.**
  - **`LerComIA`** reuses the tutor's confirm wording. `Importacao.svelte` mounts it in the review header, and on
    `onlida` calls `abrir(r.importacao)` and `versao++`.
  - **The regenerated types:** dump `openapi.json` with a TestClient script into the scratch folder, then run
    `npm run tipos -- <file>`.

- [ ] **Step 4: Run them to verify they pass;** then `npm run check`, `npx vitest run` and `npm run build`.

- [ ] **Step 5: Commit:** `feat(importacao): colar, enviar fotos e textos, botão Ler com IA`.

---

### Task 11: Evaluation with real documents

**Files:**
- Create: `_app/backend/estudos/avaliacao/importacao_ia.py`
- Modify: `_app/backend/estudos/avaliacao/__main__.py` (subcommand `importacao-ia`)
- Output: `docs/avaliacoes/2026-12-xx-importacao-ia.md`

**Interfaces:**
- Consumes: `ia.ler_com_ia` with a real `GeminiLeitor`, on a **copy** of the workspace (`_dev-dados`, restored from
  the backup, or a temporary copy). It never touches the server's data.
- Produces: `python -m estudos.avaliacao importacao-ia --workspace <copy>`. For each document in spec §6.2, it:
  1. uploads the document into a scratch subject;
  2. reads it with the AI;
  3. compares with the confirmed data of the original subject.

  It prints and writes a table with: exam-date match %, class-date match %, topic match % (normalized), rows from
  other courses, invented exams, cost and seconds.

- [ ] **Step 1: Write a test with `LeitorFalso`** (`test_avaliacao_importacao_ia.py`): given canned outputs equal to
  the ground truth → 100% on every metric; one wrong exam date → 50% on a 2-exam document.
- [ ] **Step 2: Implement it,** and run the test.
- [ ] **Step 3: Ask Enzo before the real run.** It costs about R$ 0,10 × 8 documents with his key. With his
  go-ahead, run it, and record the numbers.
- [ ] **Step 4: Check the targets:**
  - ≥ 90% exam dates, ≥ 85% class dates, ≥ 85% topics;
  - 0 rows from other courses; 0 invented exams;
  - ≤ R$ 0,10 and ≤ 40 s per document.

  Tune `prompts/planejamento.md` (and the thinking budget) until they pass, re-running only the failing documents.
  If the time target can't be met, stop and report: the background job (spec §5.2) becomes a new task.
- [ ] **Step 5: Commit** the script, the results and the prompt changes: `test(ia): avaliação com documentos reais`.

---

### Task 12: Docs, full verification, pull request

**Files:**
- Modify: `docs/guia.md` (a "Ler com IA" section: when to use it, the cost, how to correct the draft, paste),
  `docs/servidor.md` (the `[importacao] ia_*` settings), `_app/servidor/README.md` (nothing to install; migration
  0008 applies on its own)

- [ ] **Step 1: Write the docs.**
- [ ] **Step 2: Run everything:**
  - the backend suite;
  - `npm run check`, `npx vitest run`, `npm run build`;
  - `python -m estudos` locally on `_dev-dados`: drop a photo, Ctrl+V a text, "Ler com IA", correct a date, confirm.
    Screenshots in light and dark.
- [ ] **Step 3: Commit:** `docs: guia da leitura com IA`.
- [ ] **Step 4: Push the branch and open the PR into `main`,** with the evaluation numbers in the description.
