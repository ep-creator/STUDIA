<div align="center">

# STUDIA

**Uma plataforma de estudos para a faculdade, construída inteira conversando com uma IA.**

Você solta os PDFs, fotos e prints da matéria. Ela monta as unidades, os tópicos e as listas, abre cada dia na sessão
de estudo certa, transforma as provas antigas em simulados e tem uma IA que ajuda nas questões citando o livro.

![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Svelte 5](https://img.shields.io/badge/Svelte-5-FF3E00?logo=svelte&logoColor=white)
![Gemini](https://img.shields.io/badge/IA-Gemini-8E75B2?logo=googlegemini&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Testes](https://img.shields.io/badge/testes-1000%2B-2E7D32)

[Guia de uso](docs/guia.md) · [A ideia do projeto](docs/ideia.md) · [Tecnologia e evolução](docs/tecnologia.md) · [O servidor](docs/servidor.md)

<br>

<img src="docs/imagens/hoje.png" alt="Tela Hoje de Cálculo 2: a sessão do dia (15.5 Aplicações) com o livro, o resumo, as fórmulas e as questões; o que revisar; os próximos 7 dias e os tópicos da unidade com o progresso" width="900">

</div>

## Por que existe

Estudar uma disciplina de exatas é juntar coisa espalhada: o programa e o calendário da turma, um ou dois livros,
listas de exercícios, slides, provas de semestres passados, anotações. Saber o que cai na prova, o que já foi feito e
o que precisa ser revisado vira um trabalho em si.

O STUDIA junta tudo por matéria e por unidade, e guarda tudo **em arquivos simples** (um SQLite e uma pasta por
matéria). Roda no próprio PC ou num servidor de casa, aberto de qualquer lugar pelo navegador. E é também um
experimento: **nenhuma linha foi escrita à mão**. Cada tela, teste e decisão saiu de conversas com o Claude, com o
autor aprovando cada passo. A história completa está em [A ideia do projeto](docs/ideia.md).

## O que ele faz

### Organiza a matéria: regras primeiro, IA quando elas não dão conta

Solte os arquivos (programa, calendário, livros, listas, provas antigas) e o app propõe as unidades, as datas das
provas, os tópicos, as questões e as seções do livro. Cada item vem com uma nota de confiança, e o que ele não tem
certeza aparece para você conferir antes de gravar. Essa parte roda por regras, sem IA e sem custo.

Quando o documento foge do padrão (uma **foto**, um texto **colado** do SIGAA ou do WhatsApp, um calendário de várias
disciplinas), **Ler com IA** manda o arquivo para o Gemini e preenche o rascunho. A estimativa de custo aparece antes,
e tudo o que a IA leu ainda passa pela mesma revisão: dá para corrigir datas, aulas e tópicos antes de confirmar.

<img src="docs/imagens/importar.png" alt="Tela Adicionar material com a área grande para soltar os PDFs" width="760">

### Abre o dia na sessão certa

A tela **Hoje** mostra a sessão do plano de estudo: a seção no livro, o resumo, as fórmulas e as questões daquela
sessão, cada um a um clique. Embaixo, o que você errou em todas as unidades (inclusive nas provas antigas); ao lado,
os próximos 7 dias e cada tópico com o progresso, que se calcula sozinho pelas datas do plano, pelas marcações e pelas
resoluções (nada de marcar à mão). Com 7 dias ou menos até a prova, entra a **reta final**.

Cada tópico tem uma página própria: o resumo para ler no centro e, ao lado, as questões, as fórmulas e as resoluções.

<img src="docs/imagens/topico.png" alt="Página do tópico Polares (fim) · aplicações: o resumo da seção 15.4 no centro e, ao lado, as questões com as marcações e as fórmulas" width="760">

### Transforma provas antigas em simulados

Em **Praticar → Provas antigas** ficam as provas de semestres anteriores (EE1, EE2, EE3, 2ª chamada, Final), das mais
recentes para as mais antigas.

- **Importar é de graça**: o app divide cada PDF em questões no próprio computador, recortando cada uma da página.
- **Classificar com IA** liga as questões aos tópicos do programa atual, em lotes, com estimativa antes. O que saiu da
  ementa fica marcado como **fora da ementa**, em vez de forçado num tópico errado.
- **Mais cobrados** mostra em quantas provas cada tópico caiu, ao lado do seu desempenho nele; **Para revisar** junta
  as questões erradas e com dúvida.
- **Simulado**: uma prova antiga inteira, com relógio e uma questão por vez, ou um simulado **montado com os tópicos
  que caem na sua prova** deste semestre. No fim, você corrige e sai a **nota estimada** pelos pontos de cada questão,
  com o que refazer por tópico e o histórico dos simulados feitos.

As questões de prova não inflam o progresso das unidades, mas os erros entram na revisão do dia.

| | |
|---|---|
| <img src="docs/imagens/provas.png" alt="Provas antigas de Geometria Analítica: as provas por semestre com os números das questões e, à direita, as questões da 1ª unidade feitas, os tópicos mais cobrados com o desempenho em cada um e os botões de simulado" width="430"> | <img src="docs/imagens/prova-questao.png" alt="A questão 1 da EE1 26.1 aberta: os tópicos ligados pela IA, a questão recortada do PDF da prova com a figura, as marcações e a ajuda da IA" width="430"> |
| As provas por semestre, os tópicos mais cobrados e o simulado | A questão recortada da prova, com os tópicos ligados pela IA |

### Ajuda nas questões, do jeito que você pedir

Em **Praticar**, a questão aberta mostra o enunciado recortado do livro ou da lista. A ajuda vem em níveis:
**Dica**, **Caminho**, **Esboço** e **Resolução** completa (que pergunta antes e fica gravada). O assistente já recebe
o exercício original, a teoria da seção e o seu resumo, e cita de onde tirou cada coisa. Ele também escreve resumos
de seção e monta um plano de revisão até a prova, com o custo de cada resposta à vista e um teto mensal que vale para
toda a IA do app.

| | |
|---|---|
| <img src="docs/imagens/praticar.png" alt="Praticar: a grade de questões à esquerda e a questão 14.1 #46 aberta, com o enunciado do livro, a marcação e a ajuda da IA em abas" width="430"> | <img src="docs/imagens/gaveta.png" alt="A IA da matéria aberta numa gaveta por cima da tela Hoje" width="430"> |
| Praticar: a questão e a ajuda em abas | A IA da matéria, numa gaveta por cima de qualquer tela |

> As respostas nas fotos vêm do **modo de demonstração**, que roda sem chamar o Gemini.

### E o resto do dia a dia

- o **plano** de aulas e sessões de estudo, a **Biblioteca** de resumos, PDFs e fotos, e a **folha de fórmulas** para
  imprimir;
- **busca** na matéria inteira com Ctrl K, abrindo o PDF na página certa;
- **desfazer** qualquer alteração (Ctrl Z) e um **histórico** de tudo o que mudou;
- **tablet e celular**: login fora do PC, instalável como app no Android, e fotos ou prints de resoluções direto para a IA;
- tema **claro e escuro**.

| | |
|---|---|
| <img src="docs/imagens/inicio-claro.png" alt="Tela inicial no tema claro, com a próxima prova e as matérias" width="430"> | <img src="docs/imagens/hoje-claro.png" alt="Tela Hoje no tema claro" width="430"> |
| Tela inicial, tema claro | Hoje, tema claro |

## Começar

### No próprio PC (Windows)

Precisa de **Python 3.13** e **Node.js**.

1. Dê dois cliques em **`abrir.bat`**, na raiz. Na primeira vez ele prepara o ambiente, o que leva alguns minutos.
2. O app abre em **http://127.0.0.1:8790**. Crie uma matéria e solte os arquivos em **＋ Adicionar material**.
3. Para usar a IA, crie uma chave no Google AI Studio e cole em **IA › → API key**. Sem chave, todo o resto funciona.

O passo a passo de cada tela está no **[Guia de uso](docs/guia.md)**. Para abrir no celular a partir do PC (conta e
túnel), veja **[Tablet e celular](docs/acesso-movel.md)**.

### Num servidor de casa (Linux + Docker)

É assim que o autor usa hoje: um notebook antigo com Ubuntu Server roda o STUDIA em Docker, sem nenhuma porta aberta
em casa (o acesso vem por um Cloudflare Tunnel), com backup criptografado toda noite e uma cópia semanal no PC.

```bash
/opt/studia-app/_app/servidor/deploy.sh   # backup, git pull, imagem nova, confere a saúde
```

A montagem inteira, o porquê de cada escolha e como operar estão em **[O servidor](docs/servidor.md)** e no runbook
**[`_app/servidor/README.md`](_app/servidor/README.md)** (deploy, backup, restauração e alertas do disco).

## Documentação

| Página | O que tem |
|---|---|
| **[Guia de uso](docs/guia.md)** | abrir, criar uma matéria, ler com IA, cada tela, provas antigas, busca, desfazer e o assistente |
| **[Tablet e celular](docs/acesso-movel.md)** | conta, túnel e app instalável no Android; fotos e prints para a IA |
| **[O servidor](docs/servidor.md)** | o STUDIA no notebook de casa: Docker, túnel, segurança e backup (em inglês) |
| **[Runbook do servidor](_app/servidor/README.md)** | pastas, variáveis, deploy, backup e restauração, comando a comando |
| **[A ideia do projeto](docs/ideia.md)** | o experimento de construir tudo com IA, os princípios e o método de trabalho |
| **[Tecnologia e evolução](docs/tecnologia.md)** | a stack, como cada peça funciona e como a tecnologia mudou, inclusive por que o RAG ficou menor |

Também no repositório: as especificações e os planos de cada fase em [`docs/superpowers/`](docs/superpowers/), as
medições que decidiram as trocas de tecnologia e de modelo em [`docs/avaliacoes/`](docs/avaliacoes/) (busca, vínculos,
contexto, leitura com IA e classificação de provas) e as revisões do plano do servidor em
[`docs/revisoes/`](docs/revisoes/).

## Situação

Usado no dia a dia do autor desde o semestre de Cálculo 2 e Geometria Analítica, agora rodando 24 horas no servidor de
casa e aberto pelo PC, tablet e celular. Os modelos de IA foram escolhidos por avaliações pagas com documentos reais:
o **Gemini 4 Neon** para o assistente e a leitura de documentos, e o **Gemini 3.8 Flash** para classificar provas
(empatou com o Neon a um quinto do custo).

Próximos passos:

- usar o assistente por mais tempo com o Gemini de verdade e ajustar os papéis pelo que aparecer;
- abrir uma segunda instância para um amigo testar, com chave e teto de gasto próprios;
- rever como tópicos, seções e documentos são ligados (hoje por regras de semelhança de texto);
- melhorar o contexto que o assistente recebe na Geometria Analítica.

## Estrutura de pastas

```text
├── abrir.bat               # abre o STUDIA no PC
├── abrir-remoto.bat        # abre com login, para acessar do celular pelo túnel
├── Dockerfile              # imagem do app para o servidor
├── docker-compose.yml      # o app e o túnel da Cloudflare
├── _app/
│   ├── config.toml         # porta, limiares, busca, modelos de IA, preços e teto de gasto
│   ├── backend/            # motor: Python, FastAPI e SQLite
│   ├── frontend/           # interface: Svelte 5, Vite e TypeScript
│   └── servidor/           # scripts do servidor: deploy, backup, alertas, restauração no PC
├── _modelo-materia/        # esqueleto de uma matéria nova
├── <Matéria>/              # uma por matéria: materia.db, fontes/ (PDFs e fotos), conteudo/ (Markdown)
└── docs/                   # guia, ideia, tecnologia, servidor, imagens, especificações, medições e revisões
```

No servidor, as matérias ficam fora do código, em `/srv/studia`; no PC, ficam na raiz do projeto, fora do Git.

## Desenvolvimento

```bash
# motor (em _app/backend)
.venv/Scripts/python.exe -m pytest -q

# interface (em _app/frontend)
npm test          # Vitest
npm run check     # svelte-check e TypeScript
npm run e2e       # Playwright, ponta a ponta
```

Mais comandos (avaliações, fotos do README) em [Tecnologia e evolução](docs/tecnologia.md#desenvolvimento).

<div align="center">
<sub>Feito por Enzo Priori, conversando com o <a href="https://claude.com/claude-code">Claude Code</a>.</sub>
</div>
