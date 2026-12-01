# Avaliação da leitura com IA — 2026-12-01

`python -m estudos.avaliacao importacao-ia`, modelo `gemini-3.8-flash`, chave do Enzo. Compara o que a IA leu com o
que já estava **confirmado** nas matérias arquivadas (Cálculo 2, Geometria Analítica). Gasto total das rodadas de
hoje: cerca de **R$ 0,60**.

## Rodada final (esquema com todas as partes obrigatórias)

| Documento | Provas | Tópicos | Outras matérias | Provas inventadas | Lido | Custo | Segundos |
|---|---|---|---|---|---|---|---|
| Calendario.pdf (Cálculo 2) | 100% | — | 0 | 2 ¹ | 5 provas, 29 aulas | R$ 0,063 | 48,6 |
| Programa.pdf (Cálculo 2) | — | 26% ² | 0 | 0 | 32 tópicos | R$ 0,028 | 46 |
| info_S3.pdf (Cálculo 2) | — | — | 0 | 0 | turma | R$ 0,024 | 10,1 |
| Calendário de Provas da Área II (GA) | 100% | — | **0** | 0 | 5 provas | R$ 0,017 | 48,2 |
| Cronograma de aulas.pdf (GA) | — | 62% ² | 0 | 0 | 30 tópicos | R$ 0,049 | 23,7 |
| PlanejamentoAulas SD (lixeira) | — | — | 0 | 0 | 6 provas, 25 aulas, 19 tópicos | R$ 0,058 | 51,5 |
| Calendario.pdf como imagem | 67% ³ | — | 0 | 0 | 2 provas, 20 aulas | R$ 0,033 | 55,1 |
| Calendario.pdf como texto colado | — | — | — | — | **tempo esgotado (75 s)** | — | 75,4 |

¹ Não são inventadas: o PDF traz *Segunda chamada 09/12* e *Exame final 14/12*, que nunca foram confirmados na matéria.
² O confirmado são tópicos reescritos e juntados à mão (ex.: "Funções de várias variáveis – gráficos – curvas de
nível"); a IA segue o texto do documento, então a comparação exata subestima. Conferir de olho.
³ A imagem é só a 1ª página do PDF, que tem 2 das 3 provas.

Aulas: nenhuma das matérias tem aulas confirmadas, então não há como medir; as contagens batem com os documentos
(Cálculo 2: 29 datas no PDF, 29 lidas).

## O que mudou entre as rodadas

1. **Primeira rodada:** Cronograma (GA), Sistemas Digitais e a imagem voltaram **vazios**. A resposta crua mostrou que
   o modelo mandava só `turma` e `observacoes`: com as partes opcionais no esquema, ele deixava de fora o calendário
   e o programa. **Correção:** `programa`, `calendario`, `turma` e `tipos_encontrados` obrigatórios (listas vazias
   quando o documento não tem), e uma regra no prompt para preencher todas as partes.
2. Forçar a ordem das propriedades (nota por último) piorou a Área II (1 de 5 provas, nota "test"); foi desfeito.
3. **Orçamento de pensamento:** com 0, o texto colado perdeu provas e não ficou mais rápido (27 s contra 25 s); fica
   1024.

## Metas (spec §6.2)

| Meta | Resultado |
|---|---|
| ≥ 90% das provas | **ok** (100% nos dois calendários em PDF) |
| ≥ 85% das aulas | sem dado confirmado para medir |
| ≥ 85% dos tópicos | não medível com o confirmado atual (reescrito à mão) |
| 0 linhas de outras disciplinas | **ok** |
| 0 provas inventadas | **ok** (as 2 "a mais" estão no PDF) |
| ≤ R$ 0,10 por documento | **ok** (R$ 0,01 a 0,06) |
| ≤ 40 s por documento | **não**: 24 a 55 s, e o texto colado estourou 75 s duas vezes |

O tempo vem da velocidade de saída do modelo (≈ 2 200 tokens em ~25 s numa chamada isolada) e da variação entre
chamadas, não do pensamento. Pela spec (§5.2 e pergunta 4), isso pede a leitura em segundo plano (thread + consulta),
que fica como próxima tarefa.
