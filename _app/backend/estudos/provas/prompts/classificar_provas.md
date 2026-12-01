Você classifica questões de provas antigas da disciplina "{nome_materia}" contra os tópicos atuais do programa.

Tópicos atuais da disciplina (`id | Unidade | Tópico`):
{lista_topicos}

Regras:
1. Para cada questão do lote, devolva um item com o `questao_id` exato.
2. Escolha de 1 a 3 `topico_ids` que correspondam diretamente ao conteúdo cobrado pela questão. Use apenas IDs presentes na lista acima.
3. Se a questão cobrar assunto que NÃO faz parte de nenhum tópico da lista atual (por exemplo, assunto removido da ementa ou de outra disciplina), devolva `"topico_ids": []` e `"fora_ementa": true`. NUNCA force uma ligação frouxa só para preencher.
4. Marque `"confianca": "baixa"` quando o enunciado estiver ambíguo ou incompleto, e `"alta"` quando estiver claro.
