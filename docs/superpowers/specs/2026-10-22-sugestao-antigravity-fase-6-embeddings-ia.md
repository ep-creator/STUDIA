# Proposta Arquitetural para a Fase 6: RAG com Embeddings, IA Zero-Waste e Motor Visual (2D/3D/3Blue1Brown)

> [!IMPORTANT]
> **AVISO DE AUTORIA E STATUS DO DOCUMENTO**
> - **Autor:** Antigravity (Assistente de Engenharia — Google DeepMind)
> - **Data:** 22 de outubro de 2026
> - **Status:** **APENAS SUGESTÃO / PROPOSTA TÉCNICA (NÃO É O PLANO DEFINITIVO).**
> - **Contexto:** Este documento registra as sugestões arquiteturais elaboradas pelo Antigravity a pedido do usuário para avaliação futura na implementação da **Fase 6**, complementando o documento de trabalho `2026-10-22-reestruturacao-inteligencia.md`. Nenhum arquivo de código existente foi alterado.

---

## Visão Geral da Proposta

A proposta divide a evolução da **Fase 6** em **3 pilares integrados**, construídos diretamente sobre a fundação já existente em `_app/backend/estudos/rag/` e `_app/frontend/src/componentes/`:

1. **RAG Híbrido com Embeddings + Recuperação Multi-Dimensional ("Pacote 4D")** — indo muito além da simples busca por palavras ou divisão básica por seção/assunto.
2. **Reestruturação das IAs de Resposta para Corte Radical de Custos ("1-Turn Pre-Fetch + Post-Stream Save")** — projetada para reduzir entre **70% e 85%** o consumo de tokens e cortar o tempo até o primeiro token (TTFT) pela metade.
3. **Motor Visual Declarativo (Gráficos 2D/3D, Cenas estilo 3Blue1Brown e Matemática Colorida Semântica)** — gerando visualizações interativas ricas e vídeos Manim gastando apenas ~80 a 150 tokens por bloco.

---

## Pilar 1: Embeddings no RAG — Além da Divisão Básica por Assunto

Atualmente, o índice `.indice/indice.db` (`estudos/rag/indice.py`) utiliza apenas busca léxica via SQLite FTS5 (`unicode61`). Em disciplinas de exatas, o FTS5 puro falha quando:
- O aluno descreve o problema com vocabulário intuitivo (*"quando a ordem de derivar não altera o resultado?"*) e o livro usa o nome formal (*"Teorema de Clairaut"*).
- Uma questão da **Unidade 3** (ex.: Integrais Triplas) exige uma técnica algébrica ou geométrica vista na **Unidade 1** (ex.: Superfícies Quádricas) ou em outra matéria (*Cálculo 1* / *Geometria Analítica*).

### 1.1. Armazenamento Vetorial Leve no Próprio `indice.db` (Zero Servidor Externo)

Um livro didático completo de ~1.000 páginas gera cerca de **3.000 a 4.000 trechos** (`LIMITE_TRECHO = 1600` caracteres em `estudos/rag/trechos.py`).
- **Pegada em disco:** 4.000 vetores de `768` dimensões em `float32` normalizado ocupam apenas **~12 MB** dentro de `<Materia>/.indice/indice.db`.
- **Latência de busca:** Carregar a matriz de vetores da matéria em memória com NumPy (`np.frombuffer(blob, dtype=np.float32)`) e calcular o produto escalar (`vetores @ vetor_consulta`) leva **menos de `1.5 ms`** na CPU, sem depender de servidores externos (Qdrant/Chroma) nem de extensões C nativas que possam falhar no Windows.
- **Extensão de schema sugerida para `estudos/rag/indice.py` (`VERSAO_INDICE = 2`):**
  ```sql
  CREATE TABLE IF NOT EXISTS trecho_vetor (
      trecho_id INTEGER PRIMARY KEY REFERENCES trecho(id) ON DELETE CASCADE,
      papel_pedagogico TEXT NOT NULL, -- 'definicao_teorema' | 'exemplo_resolvido' | 'metodo' | 'visual_geometrico' | 'conceito'
      conceitos_chave TEXT,           -- ex: "jacobiano, coordenadas polares, disco"
      vetor BLOB NOT NULL             -- float32[768] normalizado (norma L2 = 1.0)
  );
  ```
- **Indexação incremental barata/gratuita:** Como `assinatura_fonte()` e `assinatura_documento()` em `estudos/rag/indexador.py` já garantem que apenas arquivos novos ou modificados sejam processados, os embeddings são gerados uma única vez em lotes (`batch_size=100`). Pode-se usar um provedor configurável (`estudos/rag/embeddings.py`):
  - **Modo API Batch:** `gemini-embedding-001` / `text-embedding-004` com Matryoshka (`output_dimensionality=768`) — custo zero no tier gratuito ou poucos centavos para um livro inteiro.
  - **Modo Local Offline:** ONNX Runtime (`fastembed` com `BAAI/bge-m3` ou `multilingual-e5-small`), rodando localmente na CPU sem PyTorch pesado.

### 1.2. Contextual Header Injection + Classificação de Papel Pedagógico

Para que o vetor capture a estrutura acadêmica e a função didática de cada trecho:

1. **Injeção de Cabeçalho Contextual antes da vetorização:**
   Um parágrafo isolado como *"Substituindo na equação (3), obtemos $\nabla f = \lambda \nabla g$"* perde contexto fora da seção. Antes de calcular o embedding, prefixamos:
   ```text
   [Matéria: Cálculo 2 | Seção 14.8: Multiplicadores de Lagrange | Papel: Exemplo Resolvido]
   <texto do trecho>
   ```
2. **Classificação de `papel_pedagogico` (Zero-IA, via heurística determinística em `trechos.py`):**
   Durante a divisão em trechos, cada bloco recebe uma etiqueta baseada em padrões estruturais do texto:
   - `definicao_teorema`: contém *"Teorema"*, *"Definição"*, *"Proposição"*, *"Lema"*, *"Corolário"*.
   - `exemplo_resolvido`: contém *"Exemplo \d+"*, *"Solução:"*, ou vem de documento com `tipo = 'resolucao'`.
   - `metodo`: contém *"Passo 1"*, *"Estratégia"*, *"Procedimento"*, *"Como calcular"*.
   - `visual_geometrico`: contém *"Figura \d+"*, *"gráfico"*, *"superfície"*, *"esboce a região"*, *"curvas de nível"*.

### 1.3. O "Pacote de Contexto 4D" (Recuperação Multi-Facetada)

Em vez de uma busca única que retorna apenas trechos da mesma seção, `estudos/rag/busca.py` combina **FTS5 BM25 + Similaridade de Cosseno via Reciprocal Rank Fusion (RRF)**:

$$\text{score}_{\text{RRF}}(d) = \frac{1}{60 + \text{rank}_{\text{FTS}}(d)} + \frac{1}{60 + \text{rank}_{\text{Vetor}}(d)}$$

E monta automaticamente **4 lentes semânticas** para alimentar a IA:

```mermaid
flowchart LR
    Q["Enunciado da Questão\nou Tópico do Resumo"] --> V["Vetor da Consulta\n(768 dims)"]
    
    V --> L1["1. Lente Teórica Direta\n(Mesma Seção/Tópico)\npapel = definicao_teorema"]
    V --> L2["2. Lente de Exemplo Gêmeo\n(Todo o Livro + Resoluções Salvas)\npapel = exemplo_resolvido"]
    V --> L3["3. Lente de Pré-Requisito Transversal\n(Outras Unidades + Outras Matérias)\nsimilaridade > 0.78 fora da seção"]
    V --> L4["4. Lente de Dificuldades do Aluno\n(Cruza vetor com questões marcadas\ncomo 'errei' ou 'duvida' no materia.db)"]

    L1 & L2 & L3 & L4 --> P["Prompt Cirúrgico (~2.000 tokens)\nInjetado no Turno 1"]
```

1. **Lente 1 — Base Teórica Direta (Mesma Seção):** Traz a definição e o teorema exatos da seção vinculada para que a IA adote rigorosamente a mesma notação do livro do professor.
2. **Lente 2 — "Exemplo Gêmeo" (`papel_pedagogico = 'exemplo_resolvido'`):** Busca em todo o livro e nas resoluções já salvas no banco qual exemplo resolvido tem a maior similaridade estrutural com a questão atual. Funciona como um *few-shot dinâmico perfeito* extraído do próprio material da disciplina.
3. **Lente 3 — Ponte Transversal (Outras Unidades e Outras Matérias):** Busca vetorial **fora da seção atual** (incluindo outras unidades da matéria e, opcionalmente, os `.indice/indice.db` de outras matérias do workspace como *Cálculo 1* ou *Geometria Analítica*) com limiar alto ($\text{sim} > 0.78$).
   - *Exemplo:* Ao resolver uma integral tripla limitada por um cone e uma esfera na Unidade 3, a Lente 3 recupera a equação padrão do cone em coordenadas esféricas vista na Unidade 1.
4. **Lente 4 — Memória de Dificuldades do Aluno:** Cruza o vetor da consulta atual com os enunciados das questões marcadas pelo aluno com `status = 'errei'` ou `status = 'duvida'` na tabela `questao` do `materia.db`.
   - Se encontrar questões similares onde o aluno teve dificuldade, adiciona um alerta curto ao prompt: *"Nota pedagógica: o aluno marcou dúvida/erro recentemente na Questão 14 da Lista 2.1 sobre inversão de ordem de integração. Explique essa passagem com atenção redobrada."*

---

## Pilar 2: Reestruturação das IAs de Resposta & Corte Radical de Custos

Os 3 maiores fatores de custo e demora em agentes baseados em LLM são:
1. **Múltiplos turnos de Tool Calling para leitura:** Cada turno reenvia todo o System Prompt e o histórico acumulado.
2. **Injeção de páginas inteiras de PDF** em vez de trechos selecionados.
3. **Tools de escrita (`criar_documento`):** Obrigam o LLM a gerar o documento inteiro dentro de um JSON de `tool_call` (pagando tokens caros de output) e depois repetir a explicação na resposta do chat.

### 2.1. Pipeline "1-Turn Pre-Fetch + Post-Stream Save" (Economia de ~75% a 85%)

Para todas as ações estruturadas (**Resolver Questão**, **Gerar Resumo**, **Explicar Tópico**), elimina-se o ciclo multi-turno de leitura e escrita:

| Etapa | Modelo de Agente Multi-Turno Tradicional | Arquitetura Proposta (Zero-Turn-Waste) |
| :--- | :--- | :--- |
| **1. Coleta de Contexto** | 2 a 3 turnos de API (LLM chama tools `ler_questao`, `buscar_trechos`) | **0 chamadas de IA (< 15 ms em Python):** O backend lê `questao`/`secao` no `materia.db` e monta o **Pacote 4D via Embedding** (`~1.800 tokens` cirúrgicos em vez de `15.000 tokens` de páginas brutas). |
| **2. Geração da Resposta** | Turno 3 ou 4 do LLM (com histórico inflado) | **1 Único Turno em Streaming SSE:** O LLM recebe o Pacote 4D pronto e transmite o Markdown imediatamente na interface (`TTFT < 1s`). |
| **3. Persistência do `.md`** | LLM chama tool `criar_documento(corpo="...")` (paga output em dobro) | **0 tokens de IA:** Ao fim do stream SSE, o backend Python empacota o Markdown gerado com frontmatter YAML e grava via `repos/documentos.py` dentro de `historico.operacao()` (com suporte imediato ao botão **Desfazer**). |

### 2.2. Estrutura de Prefixo Estático para Prompt Caching (50% a 90% de Desconto)

As mensagens enviadas ao provedor seguem sempre uma ordem determinística de estabilidade:
1. **Bloco 1 (100% Fixo):** `System Prompt + Regras de Formatação Matemática + Gramática dos Blocos Visuais`.
2. **Bloco 2 (Estável por Seção/Unidade):** `Trechos Teóricos da Seção (Lente 1)`.
3. **Bloco 3 (Variável por Questão/Mensagem):** `Enunciado da Questão + Lentes 2, 3 e 4`.

Ao resolver várias questões da mesma lista ou seção em sequência, os Blocos 1 e 2 atingem **Cache Hit automático** nos provedores compatíveis.

---

## Pilar 3: Gráficos 2D/3D, Vídeos 3Blue1Brown e Matemática Padronizada (Baixo Uso de Tokens)

Pedir que a IA escreva centenas de linhas de código imperativo (JavaScript Three.js/Plotly ou Python Manim) em cada resposta custa milhares de tokens de output e gera código sujeito a bugs de sintaxe.

**A solução:** A IA escreve **Blocos Declarativos compactos (8 a 15 linhas YAML, ~80 a 150 tokens)** dentro do Markdown, e o frontend Svelte / backend Python renderiza esses blocos.

### 3.1. Formatação Matemática Estilo 3Blue1Brown (Cores Semânticas + `aligned` Justificado)

No componente `_app/frontend/src/componentes/Markdown.svelte`, configuram-se macros KaTeX globais curtas (que economizam tokens de output e mantêm consistência visual entre equações e gráficos):

- `\cA{...}` (**Ciano `#58C4DD`**) $\to$ Função principal / Integrando / Superfície $f(x,y)$
- `\cB{...}` (**Coral `#FC6255`**) $\to$ Transformação / Jacobiano / Restrição $g(x,y)$
- `\cC{...}` (**Verde `#83C167`**) $\to$ Limites de integração / Domínio $D$ / Vetor Normal
- `\cD{...}` (**Amarelo `#F4D03F`**) $\to$ Ponto crítico / Constante / Resultado destacado

**Regras do Golden Template Matemático:**
1. **Cadeias algébricas sempre justificadas:** Uso obrigatório de `\begin{aligned}` com a justificativa de cada passagem alinhada à direita (`&&\quad \text{(...)}`).
2. **Identidade cromática entre equação e gráfico:** A cor `\cA` usada para destacar um termo na fórmula é a mesma cor `"A"` atribuída à superfície ou curva correspondente nos blocos `plot2d` e `plot3d`.

Exemplo de renderização:
$$
\begin{aligned}
\iint_{\textcolor{#83C167}{D}} \textcolor{#58C4DD}{(x^2 + y^2)}\,dA 
  &= \int_{\textcolor{#83C167}{0}}^{\textcolor{#83C167}{2\pi}} \int_{\textcolor{#83C167}{0}}^{\textcolor{#83C167}{2}} \textcolor{#58C4DD}{r^2} \cdot \textcolor{#FC6255}{r\,dr\,d\theta} 
  &&\quad \text{(Polares: } \textcolor{#58C4DD}{x^2+y^2=r^2},\; \textcolor{#FC6255}{dA = r\,dr\,d\theta}\text{)} \\[6pt]
  &= \int_{0}^{2\pi} \left[ \frac{r^4}{4} \right]_{0}^{2} d\theta 
  &&\quad \text{(Primitiva em } r\text{)} \\[6pt]
  &= \int_{0}^{2\pi} 4\,d\theta = \boxed{8\pi}
\end{aligned}
$$

### 3.2. Gráficos 2D e 3D Interativos Inline (`plot2d` e `plot3d`)

No `Markdown.svelte`, blocos de código cercados por ```` ```plot2d ```` e ```` ```plot3d ```` são substituídos por componentes interativos (`Grafico2D.svelte` e `Grafico3D.svelte`):

````markdown
```plot3d
titulo: "Interseção do Paraboloide com o Cilindro"
dominio: { x: [-2, 2], y: [-2, 2], z: [0, 4] }
camadas:
  - tipo: superficie
    expr: "x^2 + y^2"
    cor: "A"
    legenda: "z = x² + y²"
  - tipo: cilindro
    raio: 1.5
    cor: "B"
    opacidade: 0.45
    legenda: "x² + y² = 9/4"
  - tipo: ponto
    coord: [1, 1, 2]
    cor: "D"
    rotulo: "P(1,1,2)"
  - tipo: plano_tangente
    expr: "2*x + 2*y - 2"
    cor: "C"
```
````

- **Custo para a IA:** Apenas ~85 tokens.
- **Recursos interativos no navegador:**
  - **2D (`Grafico2D.svelte`):** Curvas explícitas, paramétricas e polares, sombreado de regiões de integração dupla (`regiao_entre` com indicação de fatias Tipo I / Tipo II), curvas de nível com slider para variar a constante $c$ e campo de vetores gradiente.
  - **3D (`Grafico3D.svelte`):** Superfícies $z=f(x,y)$, quádricas, cilindros, planos tangentes, vetores normais, rotação orbital livre com o mouse, *toggle* de visibilidade por camada e **sliders de planos de corte** ($x=k, y=k, z=k$) para visualizar as curvas de interseção (traços).

### 3.3. Animações e Vídeos Estilo 3Blue1Brown (`cena3b1b`) em Duas Camadas

Para entregar animações passo a passo estilo 3Blue1Brown sem custo alto de tokens e sem travar a resposta esperando renderização de vídeo, o bloco ```` ```cena3b1b ```` opera em **2 camadas**:

```mermaid
flowchart TD
    IA["IA gera bloco declarativo ```cena3b1b (~150 tokens)\nLista de quadros: { narracao, formula_katex, objetos_visuais }"]
    
    IA --> C1["Camada 1: Player 3B1B Interativo (Instantâneo no Navegador)\nComponente Cena3B1B.svelte (Fundo #0f1419, Canvas 60fps + KaTeX Morph)\nControles: Play/Pause, Passo Anterior/Próximo, Slider de parâmetros"]
    
    C1 -- "Se o usuário clicar em 'Exportar MP4 (Manim)'" --> C2["Camada 2: Compilador de Templates Manim no Backend\nestudos/ia/manim_compiler.py\nTraduz o YAML validado para classes Manim pré-testadas -> MP4"]
```

1. **Camada 1 — Player 3B1B Interativo no Navegador (`Cena3B1B.svelte` — 0s de espera):**
   - Renderiza imediatamente um palco escuro (`#0f1419`) com controles `Play/Pause`, `Passo Anterior / Próximo` e indicador de etapas.
   - Sincroniza a evolução da fórmula KaTeX no topo com a transição geométrica suave no Canvas (ex.: mostrar o domínio no plano $xy$ $\to$ erguer prismas de Riemann $\to$ refinar a partição $\to$ exibir o sólido contínuo).
2. **Camada 2 — Exportação para Vídeo MP4 via Templates Manim (`manim_compiler.py` — Sob Demanda):**
   - Se o aluno clicar em *"Renderizar MP4 (Manim)"*, o backend recebe o mesmo bloco `cena3b1b` já validado e o compila através de classes Manim pré-testadas em Python (`TemplateIntegralDupla`, `TemplateCurvasNivel`, `TemplateGradiente`, `TemplateMudancaCoordenadas`).
   - **Zero chamadas extras de LLM** e **zero risco de erro de sintaxe Manim**.
