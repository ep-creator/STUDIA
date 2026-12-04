# Tecnologia e evolução

[← README](../README.md) · [Guia de uso](guia.md) · [A ideia do projeto](ideia.md) · **Tecnologia e evolução** · [O servidor](servidor.md)

---

## Visão geral

```text
navegador (PC, tablet, celular) ──► interface (Svelte 5, compilada em _app/frontend/dist)
                │  fetch / NDJSON  (fora do PC: HTTPS pelo Cloudflare Tunnel + login)
                ▼
              motor (FastAPI, porta 8790; no PC ou num contêiner Docker no servidor)
                ├── importação por regras ── PDFs ──► propostas para revisar
                │     └── Ler com IA ── PDF, foto ou texto ──► Gemini (JSON) ──► os mesmos rascunhos
                ├── provas antigas ── PDFs ──► questões recortadas ──► Gemini (lotes) ──► tópicos atuais
                ├── repositórios + histórico ──► materia.db (SQLite, um por matéria)
                ├── índice de busca (SQLite FTS5) ──► <matéria>/.indice/
                └── agente ──► Gemini (REST, streaming) + ferramentas locais
```

## A stack

| Parte | Tecnologia |
|---|---|
| Motor | Python 3.13, FastAPI, Uvicorn, Pydantic v2 |
| Banco | SQLite: um `materia.db` por matéria, com migrações em `estudos/db/migracoes/` |
| PDFs | PyMuPDF (leitura por fonte e posição, com tabelas para as fontes matemáticas dos livros) |
| Busca | SQLite FTS5 (BM25) sobre radicais das palavras; embeddings locais opcionais (`fastembed`, ONNX, só CPU) |
| Assistente | Gemini por REST (`httpx`, SSE), com chamadas de função |
| Calculadora do assistente | SymPy e SciPy, num processo separado com tempo limite |
| Interface | Svelte 5 (runes), Vite, TypeScript |
| Texto e fórmulas | markdown-it, KaTeX, DOMPurify |
| Testes | pytest (motor), Vitest + Testing Library (interface), Playwright (ponta a ponta) |
| Servidor | Ubuntu Server, Docker Compose, Cloudflare Tunnel (`cloudflared`), backup com `restic`, `smartd` no disco |

### Pastas

```text
_app/
├── config.toml           # porta, limiares, busca, modelos de IA, preços e teto
├── servidor/             # deploy, backup, alertas e restauração (o runbook está no README da pasta)
├── backend/estudos/
│   ├── api/              # rotas HTTP (inclusive login e provas)
│   ├── db/               # conexão, transações, migrações
│   ├── repos/            # acesso aos dados de cada tabela
│   ├── historico.py      # toda escrita passa por aqui (e pode ser desfeita)
│   ├── progresso.py      # progresso derivado (datas do plano, marcações, resoluções)
│   ├── conta.py          # a conta e o login para acessar fora do PC
│   ├── seguranca.py      # hosts e proxies aceitos, caminhos seguros
│   ├── recorte.py        # recorte da questão na página do PDF (livro, lista ou prova)
│   ├── importacao/       # classificador, parsers, vínculos, leitura de PDF e Ler com IA
│   ├── provas/           # classificação das provas antigas pelos tópicos atuais
│   ├── rag/              # índice, corte dos livros, busca
│   ├── ia/               # embeddings (opcionais)
│   ├── agente/           # modelo, papéis, contexto, ferramentas, laço, custo
│   └── avaliacao/        # gabaritos e o comando que mede busca, vínculos, contexto e as leituras com IA
└── frontend/src/
    ├── rotas/            # uma tela por área (Hoje, Tópicos, Praticar, Biblioteca…)
    ├── componentes/
    ├── estado/           # estado compartilhado (matéria, tema, IA…)
    └── temas/temas.css   # paleta Editorial e as classes de ação
```

## Como as peças funcionam

### Dados e histórico

Cada matéria é uma pasta com `materia.db` (unidades, tópicos, listas, questões, marcações, cronograma, fórmulas,
vínculos), `fontes/` (PDFs) e `conteudo/` (Markdown com frontmatter). Toda escrita acontece dentro de uma **operação**
do histórico: ela grava, numa transação, o que mudou no banco e nos arquivos. Desfazer reaplica o estado anterior. O
assistente grava pelo mesmo caminho, então tudo o que ele faz também se desfaz.

### Importação por regras

Um PDF passa por quatro etapas:

1. **Classificação** por pontos: datas e dias da semana sugerem calendário; "Unidade" e tópicos, programa; sumário,
   livro; "Questão 1.", lista.
2. **Extração** por parsers de regras explícitas: unidades, provas, tópicos, seções do livro (pelos marcadores do PDF
   ou pela página de sumário), questões com linha 1 e linha 2.
3. **Vínculos** por semelhança de texto (Jaccard ponderado por IDF sobre radicais): tópico ↔ seção do livro, lista ↔
   tópico, documento ↔ seção.
4. **Revisão**: tudo vira uma proposta. Cada item tem uma nota de confiança de 0 a 1; abaixo de `limiar_confianca`
   (0,75) ele aparece como **conferir**, e abaixo de `limiar_vinculo` (0,35) a ligação nem é proposta.

Nenhum dado de uma disciplina específica está no código: sem números de seção, nomes de livro ou quantidade de
unidades fixos.

### Leitura com IA

As regras não dão conta de todo documento de planejamento: cada disciplina organiza o seu de um jeito (tabelas,
Google Docs exportados, prints, o calendário de provas da área inteira). Para programa, calendário e informações da
turma, **Ler com IA** (`importacao/ia.py`) manda o arquivo original (PDF ou foto, inline em base64) ou o texto colado
ao Gemini em **modo JSON**, com um esquema que obriga todas as partes (programa, calendário, turma, mesmo vazias).

A resposta não entra direto: ela é **conferida** (`ia_rascunhos.validar`: datas fora do semestre, provas sem data,
outras disciplinas) e **convertida nos mesmos rascunhos das regras**, então passa pela mesma tela de revisão, com
**conferir** onde a IA não teve certeza. Um arquivo com mais de um tipo vira um rascunho para cada. A leitura roda em
segundo plano e fica numa tabela própria (`leitura_ia`), com o modelo, o custo e as observações; o custo entra no
mesmo total do mês do assistente e respeita o mesmo teto.

O modelo foi escolhido medindo contra o que já estava confirmado nas matérias reais
(`docs/avaliacoes/2026-12-01-importacao-ia.md`): o `gemini-4-neon` lê melhor o programa e o texto colado que o
`gemini-3.8-flash`, que esgotava o tempo.

### Provas antigas

Uma prova é uma **lista** com `tipo = 'prova'` e um semestre (migração `0009`). A importação continua sem IA: o parser
de provas (`importacao/parsers/prova.py`) lê o código (EE1, 2Ch, Final…), o semestre e divide o PDF em questões
`1..N`; o recorte (`recorte.py`) tem um modo para provas, que acompanha as figuras da questão. Prova escaneada, só com
imagem, fica como referência na Biblioteca.

**Classificar** (`provas/classificar.py`) liga as questões aos **tópicos atuais** da matéria, que podem não ser os do
semestre da prova. Vai em lotes de texto puro (25 questões por pedido), com estimativa antes e o teto do mês. A
ligação fica em `questao_topico`, com confiança e origem; o que a IA não acha na ementa vira **fora da ementa** em vez
de um vínculo forçado, e o que você decidiu à mão (`classificacao_origem = 'manual'`) a IA não toca mais. Na avaliação
(`docs/avaliacoes/2026-12-01-provas-ia.md`) o `gemini-3.8-flash` empatou com o `gemini-4-neon` em 24 questões
conferidas à mão, a um quinto do custo, e virou o padrão.

Em cima disso: **mais cobrados** conta em quantas provas cada tópico caiu, **simulados** ficam gravados na tabela
`simulado` (migração `0010`) com a nota estimada e o tempo, e o progresso (`progresso.py`) deixa as questões de prova
**fora** das porcentagens das unidades, mas põe as ✗ e ? na revisão da tela Hoje.

### Busca

O índice guarda **trechos** de livros, slides, listas e documentos. Os livros são **cortados em teoria, exercícios e
respostas**: a busca olha a teoria, e os exercícios do livro aparecem à parte (é assim que "Ver no livro" acha o
enunciado original e a resposta do gabarito). A leitura dos PDFs é feita por fonte e posição, com tabelas que traduzem
as fontes matemáticas dos livros (letras gregas, operadores) em texto legível.

A busca padrão é **BM25** (FTS5) sobre radicais, com filtros exatos de unidade, seção e tipo. Embeddings e busca híbrida
existem, mas ficam desligados por padrão (veja a evolução).

### Assistente

O assistente tem três **papéis**, cada um num arquivo de texto em `estudos/agente/papeis/`:

| Papel | Onde aparece | Ferramentas |
|---|---|---|
| tutor | questão aberta (N1–N4) | buscar, ler seção, exercício do livro, calcular, salvar resolução |
| resumidor | seção do livro | buscar, ler seção, calcular, salvar resumo, adicionar fórmula |
| estrategista | gaveta da IA (a matéria) | buscar, ler seção |

A cada pedido:

1. **O app monta o contexto antes do modelo.** Pela tela aberta, ele já sabe o que importa: para uma questão, junta o
   enunciado, o exercício original do livro com a resposta, a teoria da seção ligada, o resumo e a resolução gravada.
   Cada pedaço vai com um rótulo para citar (ex.: *[Stewart p. 312]*).
2. **O modelo responde em streaming** e pode pedir ferramentas. O app executa só as permitidas para o papel e devolve o
   resultado, até 6 rodadas.
3. **A resposta chega na tela em pedaços** (NDJSON): texto, aviso de ferramenta, "gravado", erro e fim.
4. **O custo é calculado** com os tokens do Gemini e os preços em `config.toml` (em dólar, convertidos pela cotação), e
   somado ao total do mês. Passar do teto pede confirmação.

A **calculadora** nunca executa código vindo do modelo. A conta passa por uma lista branca de caracteres, funções e
nomes de variável, vira expressão do SymPy e roda num processo separado com tempo limite; integral que não fecha vai
para a integração numérica do SciPy.

### Interface

Svelte 5 com runes, sem biblioteca de componentes. Um tema só (**Editorial**, claro e escuro) e três tipos de ação sem
contorno: texto, suave e forte. Um teste (`scripts/estilo.test.ts`) prende as regras do estilo: falha se voltar um botão
com contorno, o tema antigo ou mais de uma ação forte por tela.

A interface também é um **app instalável** (PWA) no Android, e no celular as páginas de PDF chegam como imagem, para
não depender do leitor de PDF do navegador.

### Acesso de fora do PC e o servidor

No próprio PC (`127.0.0.1`) o app abre direto. De fora, duas camadas em `seguranca.py`: só passam os **hosts**
liberados (o domínio próprio, `*.trycloudflare.com`, `*.ts.net`, IPs privados), e toda rota pede a **sessão** da
conta (`conta.py`: senha com scrypt, cookie assinado com HMAC, limite de tentativas). O IP real e o HTTPS só são lidos
dos cabeçalhos quando a conexão vem de um proxy confiável, para ninguém se passar pelo PC.

Desde 29/11/2026 os dados de verdade moram num notebook antigo com Ubuntu Server. O app roda num contêiner Docker
(`Dockerfile`, `docker-compose.yml`), e um segundo contêiner com o `cloudflared` mantém o túnel: o notebook liga para
fora, nenhuma porta fica aberta em casa. O código fica em `/opt/studia-app` e os dados em `/srv/studia`, fora da
imagem (o estado da instância, com a conta, a chave e o gasto, em `_estado/`). O `deploy.sh` faz backup antes de
tudo, porque as migrações rodam sozinhas ao abrir cada matéria. O backup é `restic` criptografado, no próprio notebook
toda noite e copiado para o PC toda semana. Os detalhes, com cada comando que rodou, estão em [O servidor](servidor.md)
e no runbook `_app/servidor/README.md`.

## A evolução

### Fase 0: a primeira versão

Um app só para Cálculo 2: dados num JSON, um agente Gemini que buscava em tudo ("multi-busca") e um índice de busca
próprio em dois níveis. Funcionava, mas a organização dependia de valores fixos no código e do próprio agente.

### Fases 1 a 5: a plataforma

| Fase | O que entrou |
|---|---|
| 1. Fundação | motor novo, segurança (só local), SQLite com migrações, repositórios, histórico com desfazer |
| 2. Migração | Cálculo 2 levado da primeira versão para o banco novo, por regras, com relatório de conferência |
| 3. Importação por regras | classificador, parsers, vínculos com nota de confiança, tela de revisão |
| 4. Busca | índice incremental, livros por seção, busca com filtros |
| 5. Interface | todas as telas em Svelte, com fórmulas, edição e desfazer; criar matéria só com cliques |

### Fase 6: a inteligência, e por que o RAG ficou menor

O plano original da Fase 6 era reforçar o RAG: **embeddings locais**, **busca híbrida** (texto + sentido, fundidos por
Reciprocal Rank Fusion) e embeddings também nos vínculos da importação. A regra era medir antes de trocar, com
gabaritos de perguntas reais revisados pelo autor.

**A primeira medição favoreceu a híbrida.** Com perguntas escritas à mão, a híbrida (modelo `multilingual-e5-small`)
subiu o acerto em paráfrases de 65% para 75%, sem perder nas buscas exatas.

**A medição de uso real virou o jogo.** Quando o gabarito passou a ter as perguntas do dia a dia (161 perguntas, a
maioria gerada das próprias questões das listas, do tipo "me ajude nesta questão"), a busca por texto ganhou: **91% de acerto contra 84%** da híbrida, com indexação
quase 10 vezes mais rápida. Nos vínculos, os embeddings também não ajudaram: **51 de 58 contra 52 de 58** das regras,
porque o modelo acha quase todo par de textos de matemática parecido.

Resultado: os embeddings **ficaram no código, mas desligados** (`embeddings = false`, `busca = "texto"`,
`vinculos_com_embeddings = false` em `config.toml`). A melhoria veio por outro caminho:

- **Dados mais limpos em vez de busca mais esperta.** Os livros passaram a ser cortados em teoria, exercícios e
  respostas, e a leitura dos PDFs passou a entender as fontes matemáticas.
- **Contexto montado pelo app em vez de buscado pelo modelo.** Em vez de um agente que procura tudo (como na primeira
  versão), o app já sabe, pelos vínculos do banco, qual seção, exercício e resumo pertencem à questão aberta, e entrega
  isso pronto. A busca continua existindo, mas como **ferramenta** que o modelo usa quando falta algo.

Medido: em Cálculo 2, **98%** das perguntas de questão (118 de 121) já têm a resposta certa no contexto inicial, sem o
modelo precisar buscar. Na Geometria Analítica, que tem menos vínculos, são **55%**: é o próximo ponto a melhorar.

Os números e as regras de decisão (fixadas antes de medir) estão em `docs/avaliacoes/`.

### Depois da Fase 6

- **Assistente**: os três papéis, ferramentas, calculadora segura, custo e teto, conversas por questão e seção.
- **Redesenho minimalista**: tema único, sem caixas, menos texto, a IA numa gaveta por cima da página.
- **Redesenho pela sessão de estudo** (crítica com o Impeccable): a casa da matéria vira **Hoje**, com a sessão do plano
  em foco e o material a um clique; o progresso passa a ser **derivado** no motor (`estudos/progresso.py`: datas do
  plano, marcações e resoluções, sem registro manual); quatro áreas (Hoje, Tópicos com página por tópico, Praticar,
  Biblioteca); uma IA só por contexto (a da questão na questão, a da matéria na gaveta) e a página do Assistente sai.
- **Tablet e celular** (29/11): conta e login fora do PC, túnel HTTPS, app instalável no Android, páginas em imagem e
  fotos de resoluções mandadas para a IA.
- **Servidor de casa** (29/11, PRs 19 e 20), planejado e revisado em rodadas com um segundo modelo (as revisões estão
  em `docs/revisoes/`): primeiro a segurança (Fase 0: o login não se contorna pelo cabeçalho `Host`, `/arquivos` só
  abre as pastas da tela), depois o app no Docker com o estado fora do código, saúde, backup e alertas (Fase A).
- **Ler com IA** (1/12, PR 21): o Gemini lê o planejamento que as regras não entendem e preenche os mesmos rascunhos
  da revisão; fotos, textos colados e Ctrl+V entram na importação.
- **Provas antigas** (1 e 2/12, PR 23 e seguintes): o banco de provas da área, importado de graça e classificado pelos
  tópicos atuais; mais cobrados, revisão dos erros e simulados com nota estimada. A tela passou por várias rodadas de
  crítica com o Impeccable até chegar num começo enxuto: o tópico, um número e a próxima ação.

### O que ainda falta

- seguir ajustando os papéis do assistente pelo uso real; o modelo e os preços em `config.toml` foram conferidos na
  página do Gemini em 25/11/2026 e mudam com o tempo (o 3.8 Flash dobra de preço em 1/1/2027);
- **Fase B** do servidor: uma segunda instância para um amigo testar, com chave e teto rígido próprios; contas de
  verdade (Fase C) só no terceiro usuário;
- testar a detecção de **fora da ementa** com mais casos (a avaliação teve só um);
- medir de novo o contexto da Geometria Analítica, agora que a questão chega na seção pelo tópico;
- rever a forma de ligar tópicos, seções e documentos (hoje por regras de semelhança de texto);
- levar o backup também para fora de casa (Cloudflare R2), contra roubo, incêndio ou surto de energia.

## Desenvolvimento

```bash
# motor (em _app/backend)
.venv/Scripts/python.exe -m pytest -q

# interface (em _app/frontend)
npm test          # Vitest
npm run check     # svelte-check e TypeScript
npm run e2e       # Playwright, ponta a ponta
npm run build
node scripts/fotos-readme.mjs http://127.0.0.1:8795 <uid> ../../docs/imagens   # fotos do README (cópia da matéria, ESTUDOS_AGENTE_FALSO=1)

# avaliação de busca, vínculos e contexto (em _app/backend)
.venv/Scripts/python.exe -m estudos.avaliacao --help
# avaliação das leituras com IA, com documentos reais (gasta: usa a chave do Gemini)
.venv/Scripts/python.exe -m estudos.avaliacao importacao-ia --help
.venv/Scripts/python.exe -m estudos.avaliacao provas-ia --help
```

As especificações e os planos de cada fase ficam em `docs/superpowers/`; as medições, em `docs/avaliacoes/`.
