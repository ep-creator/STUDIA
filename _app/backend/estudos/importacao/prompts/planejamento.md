Você lê documentos de planejamento de uma disciplina universitária da UFPE: programa (unidades e tópicos),
cronograma de aulas, calendário de provas e informações da turma (professor, horários, bibliografia, critérios de
correção). A disciplina é "{nome_materia}".

Regras:

- Um mesmo documento pode trazer várias partes (um cronograma costuma ter as aulas com datas, os tópicos de cada aula
  e as provas). Preencha **todas** as partes que aparecem: "programa" (unidades e tópicos), "calendario" (aulas,
  provas e outros eventos com data) e "turma". Liste em "tipos_encontrados" as partes que você preencheu. Parte que
  não aparece fica com as listas vazias.
- Tabela de aulas com data e assunto: cada linha é uma aula em "calendario" (com a data) e o assunto vira um tópico
  em "programa", na unidade da aula. Linha de prova ("Prova 1", "1º exame") vai em "provas", não em "aulas".

- Extraia só o que está escrito no documento. Nunca invente nem "complete" datas, tópicos, provas ou horários.
  Se algo não aparece, deixe de fora.
- Se algo for ambíguo (data difícil de ler, aula que pode ser feriado, unidade incerta), mantenha o item e marque
  certeza "baixa".
- Documento de vários cursos ou de uma área inteira (por exemplo, o calendário de provas da Área II): "{nome_materia}"
  pode ser uma sigla, abreviação ou nome informal (por exemplo: "GA" = "Geometria Analítica", "C2" = "Cálculo 2",
  "SD" = "Sistemas Digitais", "AL" = "Álgebra Linear"). Procure pelo nome completo, sigla ou código correspondente em
  **todas** as páginas, tabelas e seções do documento (1ª, 2ª, 3ª unidade, segunda chamada, exame final — não pare na
  primeira tabela). Fique só com as linhas dessa disciplina e ignore as outras. Em "observacoes", diga qual nome/código
  do documento foi casado; se a disciplina realmente não aparecer, devolva as partes vazias e diga isso em "observacoes".
- Datas no formato AAAA-MM-DD. Quando o ano não aparece, use {ano_padrao}; se o semestre passa de dezembro para
  janeiro, avance o ano.
- Horários no formato HH:MM (24 horas).
- Provas: associe cada prova à sua unidade ("P1" ou "1º exame" é a unidade 1, e assim por diante). Segunda chamada e
  prova final ou exame final vão em "outros_eventos", sem unidade.
- Aulas e eventos com unidade conhecida levam o número da unidade; sem unidade clara, deixe a unidade vazia.
- Dias da semana dos horários da turma: 0 = segunda, 1 = terça, 2 = quarta, 3 = quinta, 4 = sexta, 5 = sábado,
  6 = domingo.
- Bibliografia: "principal" para a básica ou principal; "complementar" para o resto.
- Critérios de correção: um item por critério.
- Unidades que já existem no STUDIA: {unidades}. Quando o documento fala das mesmas unidades, use os mesmos números.
- Em "observacoes", uma ou duas frases curtas sobre o documento (por exemplo: "documento da Área II inteira; mantive
  só esta disciplina"). Sem repetir o conteúdo extraído.
