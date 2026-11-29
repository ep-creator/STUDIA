---
target: fluxo de estudo (Painel, Listas, Tópicos, gaveta da IA)
total_score: 26
max_score: 40
na_heuristics: 
p0_count: 1
p1_count: 3
target_identity: "file:C:\\Antigravity\\Refatoração Site Estudos\\_app\\frontend\\src"
timestamp: 2026-11-05T18-17-32Z
slug: app-frontend-src
---
# Crítica: fluxo de estudo do STUDIA
Method: dual-agent (A: revisão de design · B: detector + navegador). Telas: Matérias, Painel, Listas com questão aberta, Tópicos, gaveta da IA; 1440×900; claro e escuro.

## Nota de saúde do design
| # | Heurística | Nota | Problema principal |
|---|---|---|---|
| 1 | Visibilidade do estado | 3 | Troca de unidade mostra dados da anterior por um instante, sem sinal de carregamento |
| 2 | Língua do aluno | 3 | "15.4 ↗ · 15.4" em Tópicos junta seção e código de lista sem rótulo |
| 3 | Controle e liberdade | 3 | N1–N4 e Plano de revisão gastam com um clique; N4 sem confirmação |
| 4 | Consistência | 2 | Busca Ctrl K e contador com contorno; duas IAs com o mesmo texto de campo |
| 5 | Prevenção de erros | 2 | 1/2/3/0 marcam num toque; estado do tópico avança sem toast |
| 6 | Reconhecer vs lembrar | 2 | N1–N4 sem nome visível; dica de teclas some |
| 7 | Atalhos | 3 | Falta atalho para gaveta, N1–N4 e próximo erro |
| 8 | Visual enxuto | 3 | Contagem da prova duas vezes no Painel; unidade três vezes em Tópicos |
| 9 | Recuperação de erros | 3 | Branco sobre vermelho de erro no escuro: 2,4:1 |
| 10 | Ajuda | 2 | Nada explica N1–N4, "próxima", "· L5" |
| **Total** | | **26/40** | **Aceitável** |

## Design specificity
Autoral: papel creme, Fraunces, números soltos com traço, fio de progresso, número grande da prova, abertura em máquina de escrever. Estrutura convencional. Restos de estilo antigo: busca Ctrl K (caixa, pílulas com contorno), contador de matérias com borda, campo de nova matéria com borda.
Detector: 3 achados no código (side-tab em PainelIA.svelte:296 e Documentos.svelte:186; overused-font em temas.css:69, falso positivo). No navegador: 26 rótulos .rotulo a 10,5px; contraste baixo no placeholder (3,4:1 e 3,9:1) e no "Ctrl K" (4,1:1); custo a 11,7px; straggler e ritmo de títulos em Listas.

## Priority issues
- [P0] Foco invisível nos números de questão (GradeQuestoes.svelte:198 vence :focus-visible). Fix: .questao:focus-visible com outline brasa 70%. /impeccable harden
- [P1] Contraste das cores de estado: dúvida 1,68:1, brasa texto 3,3:1, ok 4,37:1, branco sobre err no escuro 2,4:1, placeholder padrão. Fix: tons de texto mais escuros no claro, --fundo sobre erro, placeholder --suave. /impeccable colorize
- [P1] Ações pagas da IA a um clique ambíguo (PainelIA.svelte:212): N1–N4 sem nome, N4 sem confirmação, Plano de revisão. Fix: nomes curtos e confirmação no N4. /impeccable clarify
- [P1] Gaveta é o estrategista geral mas diz "Pergunte sobre o que está aberto…" (GavetaIA.svelte:318). Fix: dizer o contexto no topo e trocar o placeholder. /impeccable clarify
- [P2] Painel não responde "o que fazer agora?": contagem duplicada, campo de zeros, Para revisar sem peso. Fix: tirar uma contagem, subir Para revisar perto da prova, tom da contagem muda. /impeccable layout

## Persona red flags
- Alex: sem atalho para gaveta/N1–N4; dica 1/2/3/0 some; sem pular para próximo erro; estado de tópico só em ciclo.
- Sam: foco invisível na grade; dúvida 1,68:1; CartaoMateria tira o outline (CartaoMateria.svelte:47); seletor com outro anel.
- Enzo na véspera: início não mostra erros abertos; Para revisar sem enunciado nem livro; Plano de revisão escondido; contagem igual em 25 dias e amanhã; tecla solta remarca.

## Minor observations
Vários sinais brasa por região (cartão de matéria, Ctrl K, tela inicial); selo de importação amarelo cheio (BarraLateral.svelte:191); questão aberta perde a cor semântica; Desempenho mistura semestres; "Sem aula" como próxima aula; grade de matérias em 2 colunas; EstadoVazio centralizado; entrada animada repete.

## Questions
1. Painel com quatro números e nenhum verbo: e se a primeira linha fosse uma frase?
2. N1–N4 só depois de marcar Errei ou Dúvida?
3. A contagem pode mudar de tom perto da prova?
