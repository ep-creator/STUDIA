<script lang="ts">
  import { untrack } from 'svelte'
  import { requisitar } from '../api/cliente'
  import type {
    ClassificacaoProvasEstado, Documento, EstimativaProvasSaida, Painel, ProvaSaida,
    ProvasSaida, QuestaoProvaSaida,
  } from '../api/tipos'
  import { citaSecao, codigoQuebravel, ordinal } from '../apresentacao'
  import DetalheQuestao from './DetalheQuestao.svelte'
  import { digitando } from '../estado/ajuda.svelte'
  import { avisar, erro } from '../estado/avisos.svelte'
  import { marcaDe, marcar, SIMBOLO, type Marca } from '../estado/marcacoes.svelte'
  import { montarHash } from '../rotas/rota'

  let { painel, questao = null, intervalo = 2000 }: {
    painel: Painel
    questao?: number | null
    intervalo?: number
  } = $props()

  const uid = $derived(painel.materia.uid)
  const unidade = $derived(painel.unidade)
  const reais = (v: number) => `R$ ${v.toFixed(2).replace('.', ',')}`
  const esperar = (ms: number) => new Promise((r) => setTimeout(r, ms))
  const MOTIVO: Record<string, string> = {
    sem_chave: 'Configure a chave do Gemini',
    teto_atingido: 'O teto do mês foi atingido',
  }

  let dados = $state<ProvasSaida | null>(null)
  let estimativa = $state<EstimativaProvasSaida | null>(null)
  let estadoIA = $state<ClassificacaoProvasEstado | null>(null)
  let teto = $state<{ total: number; teto: number; reclassificar: boolean } | null>(null)
  let aviso = $state('')
  let carregando = $state(true)

  // Só 2 controles no filtro: escopo de tópico/unidade + "Só não feitas"
  let filtro = $state<string>('unidade')
  let soNaoFeitas = $state(false)
  let selecionada = $state<number | null>(null)
  let menu = $state<HTMLElement>()

  // Recém-importadas (nada classificado ainda): o filtro da unidade viria vazio, então começa em "Sem tópico"
  // e volta para a unidade quando a classificação terminar (se a pessoa não tiver trocado o filtro nesse meio-tempo).
  let filtroAutomatico = false
  function ajustarFiltroInicial(p: ProvasSaida) {
    const algumaClassificada = p.provas.some((pr) => pr.questoes.some((q) => q.classificada))
    if (!algumaClassificada && p.total_questoes > 0 && filtro === 'unidade') {
      filtro = 'sem'
      filtroAutomatico = true
    } else if (algumaClassificada && filtroAutomatico) {
      if (filtro === 'sem') filtro = 'unidade'
      filtroAutomatico = false
    }
  }

  let vez = 0
  async function carregarTudo(recarregarEst = true) {
    const u = uid
    const [p, est] = await Promise.all([
      requisitar<ProvasSaida>('GET', `/api/materias/${encodeURIComponent(u)}/provas`),
      recarregarEst
        ? requisitar<EstimativaProvasSaida>('GET', `/api/materias/${encodeURIComponent(u)}/provas/classificacao/estimativa`).catch(() => null)
        : Promise.resolve(estimativa),
    ])
    if (uid !== u) return
    untrack(() => ajustarFiltroInicial(p))
    dados = p
    if (est !== null) estimativa = est
  }

  async function acompanhar(minha: number) {
    const u = uid
    try {
      for (;;) {
        await esperar(intervalo)
        if (vez !== minha || uid !== u) return
        const e = await requisitar<ClassificacaoProvasEstado>('GET', `/api/materias/${encodeURIComponent(u)}/provas/classificacao`)
        if (vez !== minha || uid !== u) return
        if (e.estado !== 'classificando') {
          await carregarTudo(true)
          if (vez !== minha || uid !== u) return
          estadoIA = e
          if (e.estado === 'pronto' && e.motivo && e.motivo !== 'confirmar') {
            aviso = MOTIVO[e.motivo] ?? e.motivo
          }
          return
        }
        estadoIA = e
      }
    } catch (e) {
      if (vez === minha) erro(e)
    }
  }

  $effect(() => {
    const u = uid
    const minha = ++vez
    dados = null
    estimativa = null
    estadoIA = null
    teto = null
    aviso = ''
    filtroAutomatico = false
    carregando = true
    Promise.all([
      carregarTudo(true),
      requisitar<ClassificacaoProvasEstado>('GET', `/api/materias/${encodeURIComponent(u)}/provas/classificacao`).catch(() => null),
    ]).then(([, e]) => {
      if (vez !== minha || uid !== u) return
      if (e) {
        estadoIA = e
        if (e.estado === 'classificando') void acompanhar(minha)
      }
    }, erro).finally(() => { if (vez === minha) carregando = false })
    return () => { vez++ }
  })

  // Trocar de unidade no topo redefine o filtro de tópico específico se ele era da outra unidade
  $effect(() => {
    void unidade
    if (untrack(() => filtro.startsWith('t:'))) filtro = 'unidade'
  })

  const classificando = $derived(estadoIA?.estado === 'classificando')

  async function iniciarClassificacao(reclassificar: boolean, confirmado: boolean) {
    if (classificando) return
    const minha = vez
    teto = null
    aviso = ''
    try {
      const e = await requisitar<ClassificacaoProvasEstado>(
        'POST', `/api/materias/${encodeURIComponent(uid)}/provas/classificacao`, { reclassificar, confirmado },
      )
      if (vez !== minha) return
      estadoIA = e
      if (e.estado === 'classificando') {
        void acompanhar(minha)
      } else if (e.motivo === 'confirmar' && e.total_mes !== null && e.teto !== null) {
        teto = { total: e.total_mes, teto: e.teto, reclassificar }
      } else if (e.motivo) {
        aviso = MOTIVO[e.motivo] ?? e.motivo
      }
    } catch (e) {
      erro(e)
    }
  }

  const resolucoesPorQuestao = $derived.by(() => {
    const mapa = new Map<number, Documento>()
    for (const d of Object.values(dados?.resolucoes ?? {})) mapa.set(d.questao_id as number, d)
    for (const d of painel.documentos) {
      if (d.tipo === 'resolucao' && d.questao_id !== null && !mapa.has(d.questao_id)) mapa.set(d.questao_id, d)
    }
    return mapa
  })

  const resolvidas = $derived(new Set(
    [...resolucoesPorQuestao.values()].filter((d) => d.origem !== 'agente' && d.questao_id !== null).map((d) => d.questao_id as number),
  ))
  const trabalhada = (id: number) => !!painel.marcacoes[String(id)] || resolvidas.has(id)

  function combina(q: QuestaoProvaSaida): boolean {
    if (soNaoFeitas && trabalhada(q.id)) return false
    if (filtro === 'todas') return !q.fora_ementa && q.topicos.length > 0
    if (filtro === 'sem') return !q.fora_ementa && q.topicos.length === 0
    if (filtro === 'fora') return q.fora_ementa
    if (filtro.startsWith('t:')) {
      const tid = Number(filtro.slice(2))
      return q.topicos.some((t) => t.id === tid)
    }
    // padrão 'unidade': questões com pelo menos um tópico da unidade ativa
    return unidade !== null && q.topicos.some((t) => t.unidade === unidade)
  }

  const visiveis = $derived(
    (dados?.provas ?? [])
      .map((p) => ({ ...p, questoes: p.questoes.filter(combina) }))
      .filter((p) => p.questoes.length > 0),
  )

  const ordemVisivel = $derived(visiveis.flatMap((p) => p.questoes.map((q) => q.id)))

  const achada = $derived.by(() => {
    if (!dados || selecionada === null) return null
    for (const p of dados.provas) {
      const q = p.questoes.find((x) => x.id === selecionada)
      if (q) return { prova: p, questao: q }
    }
    return null
  })

  // Link profundo (Hoje → Para revisar ou URL direta): seleciona a questão e ajusta o filtro se estiver oculta
  $effect(() => {
    if (questao === null || !dados) return
    let alvo: { p: ProvaSaida; q: QuestaoProvaSaida } | null = null
    for (const p of dados.provas) {
      const q = p.questoes.find((x) => x.id === questao)
      if (q) { alvo = { p, q }; break }
    }
    if (!alvo) return
    selecionada = alvo.q.id
    if (!untrack(() => combina(alvo!.q))) {
      if (alvo.q.fora_ementa) filtro = 'fora'
      else if (alvo.q.topicos.length === 0) filtro = 'sem'
      else filtro = 'todas'
      if (soNaoFeitas && trabalhada(alvo.q.id)) soNaoFeitas = false
    }
  })

  // Mantém a questão aberta no endereço (com ?aba=provas)
  $effect(() => {
    if (!achada || unidade === null) return
    const alvo = montarHash({ tela: 'materia', uid, unidade, area: 'listas', questao: achada.questao.id, aba: 'provas' })
    if (location.hash !== alvo) history.replaceState(history.state, '', alvo)
  })

  $effect(() => {
    void selecionada
    menu?.scrollTo?.({ top: 0 })
  })

  const passo = (delta: number) => {
    const i = ordemVisivel.indexOf(selecionada ?? -1)
    const alvo = ordemVisivel[i + delta]
    if (alvo !== undefined) selecionada = alvo
  }

  const proximaNaoTrabalhada = () => {
    const i = ordemVisivel.indexOf(selecionada ?? -1)
    return [...ordemVisivel.slice(i + 1), ...ordemVisivel.slice(0, i + 1)].find((id) => id !== selecionada && !trabalhada(id))
  }

  function aoMarcar(questaoId: number, marca: Marca) {
    const anterior = marcaDe(questaoId)
    void marcar(questaoId, marca)
    const item = dados?.provas.flatMap((p) => p.questoes.map((q) => ({ p, q }))).find((x) => x.q.id === questaoId)
    if (item) {
      const texto = marca ? `marcada ${SIMBOLO[marca]}` : 'sem marcação'
      avisar(`Questão ${item.p.codigo} #${item.q.rotulo} ${texto}`, { rotulo: 'Desfazer', executar: () => void marcar(questaoId, anterior) })
    }
  }

  function tecla(e: KeyboardEvent) {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || digitando(e.target)) return
    if (document.querySelector('[role="dialog"]')) return
    const MARCA_TECLA: Record<string, Marca> = { '1': 'ok', '2': 'err', '3': 'dub', '0': null }
    if (achada && e.key in MARCA_TECLA) {
      e.preventDefault()
      aoMarcar(achada.questao.id, MARCA_TECLA[e.key])
    } else if (achada && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      const alvo = ordemVisivel[ordemVisivel.indexOf(achada.questao.id) + (e.key === 'ArrowRight' ? 1 : -1)]
      if (alvo !== undefined) {
        e.preventDefault()
        selecionada = alvo
      }
    } else if (e.key.toLowerCase() === 'n') {
      const prox = proximaNaoTrabalhada()
      if (prox !== undefined) {
        e.preventDefault()
        selecionada = prox
      }
    }
  }

  async function salvarTopicos(q: QuestaoProvaSaida, topico_ids: number[], fora_ementa: boolean) {
    try {
      const atualizada = await requisitar<QuestaoProvaSaida>(
        'PUT', `/api/materias/${encodeURIComponent(uid)}/provas/questoes/${q.id}/topicos`, { topico_ids, fora_ementa },
      )
      if (!dados) return
      dados = {
        ...dados,
        provas: dados.provas.map((p) => ({
          ...p,
          questoes: p.questoes.map((x) => (x.id === q.id ? atualizada : x)),
        })),
        pendentes_classificacao: dados.provas.reduce(
          (acc, p) => acc + p.questoes.reduce((s, x) => s + ((x.id === q.id ? atualizada : x).classificada ? 0 : 1), 0),
          0,
        ),
      }
    } catch (e) {
      erro(e)
    }
  }

  const topicoPorId = $derived(new Map((dados?.topicos ?? []).map((t) => [t.id, t])))
  const secaoAtiva = $derived.by(() => {
    if (!achada) return null
    for (const t of achada.questao.topicos) {
      const s = topicoPorId.get(t.id)?.secao
      if (s) return s
    }
    return null
  })
  const resumoAtivo = $derived(secaoAtiva ? painel.documentos.find((d) => d.tipo === 'resumo' && d.secao_id === secaoAtiva.secao_id) ?? null : null)
  const formulasAtivas = $derived(secaoAtiva ? painel.formulas.filter((f) => f.secao_id === secaoAtiva.secao_id || citaSecao(f.titulo, secaoAtiva.codigo)) : [])
  const NOME_MARCA: Record<string, string> = { ok: 'acerto', err: 'erro', dub: 'dúvida' }
</script>

<svelte:window onkeydown={tecla} />

{#if carregando}
  <p class="suave">Carregando…</p>
{:else if !dados || dados.total_questoes === 0}
  <div class="vazio">
    <p class="suave">Nenhuma prova antiga importada ainda.</p>
    <a class="acao-texto" href={montarHash({ tela: 'importar', uid })}>Importar provas →</a>
  </div>
{:else}
  {#if dados.pendentes_classificacao > 0 || classificando || estadoIA?.estado === 'erro' || teto || aviso}
    <div class="ia-linha" role="status">
      {#if classificando}
        <span class="suave">Classificando lote {estadoIA?.lote_atual ?? 0} de {estadoIA?.total_lotes ?? 0} ({estadoIA?.classificadas ?? 0}/{estadoIA?.total_questoes ?? dados.pendentes_classificacao} questões)…</span>
      {:else if estimativa?.motivo === 'sem_topicos'}
        <span class="suave">Importe ou crie o programa da matéria antes de classificar as provas.</span>
      {:else if dados.pendentes_classificacao > 0}
        <span class="suave">
          {dados.pendentes_classificacao} {dados.pendentes_classificacao === 1 ? 'questão sem tópico' : 'questões sem tópico'} ·
          <button class="acao-texto" disabled={estimativa !== null && !estimativa.pode} onclick={() => void iniciarClassificacao(false, false)}>
            Classificar com IA
          </button>
          {#if estimativa && !estimativa.pode}
            <span>({MOTIVO[estimativa.motivo ?? ''] ?? estimativa.motivo})</span>
          {:else if estimativa}
            <span>≈ {reais(estimativa.custo_estimado_brl)}</span>
          {/if}
        </span>
      {/if}
      {#if estadoIA?.estado === 'erro' && estadoIA.erro}
        <span class="erro">{estadoIA.erro}</span>
      {/if}
      {#if aviso}<span class="suave">{aviso}</span>{/if}
      {#if teto}
        {@const tc = teto}
        <div class="alerta" role="alert">
          <span>Esta classificação passaria do teto de {reais(tc.teto)} no mês (já foram {reais(tc.total)}).</span>
          <button class="acao-suave" onclick={() => void iniciarClassificacao(tc.reclassificar, true)}>Continuar</button>
          <button class="acao-texto" onclick={() => (teto = null)}>Cancelar</button>
        </div>
      {/if}
    </div>
  {/if}

  <div class="filtros">
    <select aria-label="Filtrar questões por tópico" bind:value={filtro}>
      {#if unidade !== null}
        <option value="unidade">Todos os tópicos da {ordinal(unidade)} unidade</option>
        {#each painel.topicos as t (t.id)}
          <option value={`t:${t.id}`}>{t.titulo}</option>
        {/each}
      {/if}
      <option value="todas">Todas as unidades</option>
      <option value="sem">Sem tópico</option>
      <option value="fora">Fora da ementa</option>
    </select>
    <label class="check">
      <input type="checkbox" bind:checked={soNaoFeitas} />
      Só não feitas
    </label>
  </div>

  <div class="provas-grade" class:com-aberta={!!achada}>
    <div class="coluna lista-provas">
      {#if visiveis.length === 0}
        <p class="suave">Nenhuma questão encontrada neste filtro.</p>
      {:else}
        {#each visiveis as p (p.id)}
          <section class="prova">
            <header>
              <span class="codigo">{codigoQuebravel(p.codigo)}</span>
              <span class="numeros">
                {#each p.questoes as q (q.id)}
                  {@const m = (painel.marcacoes[String(q.id)] as Marca) ?? null}
                  {@const rot = `${p.codigo} #${q.rotulo}${m ? `, ${NOME_MARCA[m]}` : ''}`}
                  <button
                    class="numero {m ?? ''}"
                    class:ativa={selecionada === q.id}
                    class:resolvida={resolvidas.has(q.id) && !m}
                    aria-label={rot}
                    aria-current={selecionada === q.id ? 'true' : undefined}
                    onclick={() => (selecionada = q.id)}
                  >{q.rotulo}</button>
                {/each}
              </span>
            </header>
          </section>
        {/each}
      {/if}
      {#if dados.total_questoes > dados.pendentes_classificacao && !classificando && estimativa?.motivo !== 'sem_topicos'}
        <p class="rodape-lista">
          <button class="acao-texto suave" onclick={() => void iniciarClassificacao(true, false)}>Reclassificar todas</button>
        </p>
      {/if}
    </div>

    <div class="coluna menu" bind:this={menu}>
      {#if achada}
        <button class="acao-texto voltar-grade" onclick={() => (selecionada = null)}>← Todas as questões</button>
        <div class="topicos-questao" role="region" aria-label="Tópicos da questão">
          {#each achada.questao.topicos as t (t.id)}
            <span class="chip">
              {t.titulo}
              <button
                type="button"
                aria-label={`Remover tópico ${t.titulo}`}
                onclick={() => void salvarTopicos(achada!.questao, achada!.questao.topicos.filter((x) => x.id !== t.id).map((x) => x.id), false)}
              >×</button>
            </span>
          {/each}
          {#if achada.questao.fora_ementa && achada.questao.topicos.length === 0}
            <span class="chip fora">fora da ementa</span>
          {/if}
          <select
            aria-label="Adicionar tópico"
            value=""
            onchange={(e) => {
              const id = Number(e.currentTarget.value)
              e.currentTarget.value = ''
              if (!id || achada!.questao.topicos.some((t) => t.id === id)) return
              void salvarTopicos(achada!.questao, [...achada!.questao.topicos.map((t) => t.id), id], false)
            }}
          >
            <option value="">+ tópico</option>
            {#each dados.topicos.filter((t) => !achada!.questao.topicos.some((x) => x.id === t.id)) as t (t.id)}
              <option value={String(t.id)}>{t.unidade}ª · {t.titulo}</option>
            {/each}
          </select>
          <button
            type="button"
            class="acao-texto suave"
            onclick={() => void salvarTopicos(achada!.questao, [], !achada!.questao.fora_ementa)}
          >{achada.questao.fora_ementa ? 'na ementa' : 'fora da ementa'}</button>
        </div>
        <DetalheQuestao
          {uid}
          lista={achada.prova}
          questao={achada.questao}
          marca={marcaDe(achada.questao.id)}
          secao={secaoAtiva}
          resolucao={resolucoesPorQuestao.get(achada.questao.id) ?? null}
          resumo={resumoAtivo}
          hrefResumo={resumoAtivo ? montarHash({ tela: 'materia', uid, unidade: unidade ?? 1, area: 'documentos', documento: resumoAtivo.id }) : ''}
          formulas={formulasAtivas}
          ehProva={true}
          onmarcar={aoMarcar}
          onanterior={ordemVisivel.indexOf(achada.questao.id) > 0 ? () => passo(-1) : undefined}
          onproxima={ordemVisivel.indexOf(achada.questao.id) < ordemVisivel.length - 1 ? () => passo(1) : undefined}
        />
      {:else}
        <p class="dica">Escolha uma questão.</p>
      {/if}
    </div>
  </div>
{/if}

<style>
  .vazio { display: grid; gap: 0.4rem; justify-items: start; }
  .ia-linha { margin-bottom: 0.6rem; font-size: 0.9rem; display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; align-items: baseline; }
  .erro { color: var(--err); }
  .alerta { display: flex; flex-wrap: wrap; gap: 0.4rem 0.9rem; align-items: center; padding: 0.35rem 0; border-top: 1px solid var(--fio); border-bottom: 1px solid var(--fio); }
  .filtros { display: flex; flex-wrap: wrap; gap: 0.6rem 1.2rem; align-items: center; margin-bottom: 0.8rem; }
  .filtros select { font: inherit; font-size: 0.92rem; color: var(--texto); background: var(--fundo); border: 1px solid var(--fio); border-radius: var(--raio); padding: 0.25rem 0.5rem; max-width: 100%; min-width: 0; text-overflow: ellipsis; }
  .check { display: inline-flex; gap: 0.4rem; align-items: center; font-size: 0.92rem; color: var(--suave); cursor: pointer; }
  .provas-grade { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(17rem, 0.8fr) minmax(0, 1.5fr); gap: 1.75rem; }
  .coluna { min-height: 0; overflow-y: auto; overflow-x: hidden; padding-right: 0.6rem; }
  .menu { border-left: 1px solid var(--fio); padding-left: 2rem; }
  .prova { padding: 0.45rem 0; border-top: 1px solid var(--fio); }
  .prova:first-child { border-top: 0; }
  .prova header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.35rem 0.9rem; }
  .codigo { font-family: var(--fonte-titulo); font-size: 1.02rem; }
  .numeros { display: inline-flex; flex-wrap: wrap; gap: 0.2rem 0.7rem; margin-left: auto; }
  .numero { background: none; border: 0; border-bottom: 2px solid transparent; padding: 0 2px; min-width: 1.4rem; font: inherit; font-variant-numeric: tabular-nums; color: var(--texto); cursor: pointer; }
  .numero:hover { color: var(--destaque-texto); }
  .numero.ativa { font-weight: 600; color: var(--destaque-texto); }
  .numero.ok { color: var(--ok); border-bottom-color: var(--ok); }
  .numero.err { color: var(--err); border-bottom: 3px double var(--err); }
  .numero.dub { color: var(--dub-texto); border-bottom: 2px dashed var(--dub); }
  .numero.resolvida:not(.ok):not(.err):not(.dub) { border-bottom: 2px dotted var(--suave); }
  .rodape-lista { margin-top: 1rem; font-size: 0.85rem; }
  .topicos-questao { display: flex; flex-wrap: wrap; gap: 0.35rem 0.6rem; align-items: center; margin-bottom: 0.75rem; font-size: 0.85rem; }
  .chip { display: inline-flex; gap: 0.35rem; align-items: center; padding: 0.1rem 0.5rem; border-radius: 999px; background: var(--leve); }
  .chip.fora { color: var(--suave); }
  .chip button { background: none; border: 0; padding: 0; font: inherit; color: var(--suave); cursor: pointer; line-height: 1; }
  .topicos-questao select { font: inherit; font-size: 0.85rem; border: 0; border-bottom: 1px solid var(--fio); background: transparent; color: var(--suave); max-width: 12rem; }
  .dica { margin: 0; font-family: var(--fonte-titulo); font-size: 1.3rem; }
  .voltar-grade { display: none; margin-bottom: 0.8rem; font-size: 0.92rem; }
  @media (max-width: 900px) {
    .provas-grade { grid-template-columns: 1fr; gap: 1rem; }
    .coluna { overflow: visible; padding-right: 0; }
    .menu { border-left: 0; padding-left: 0; }
    .provas-grade.com-aberta .lista-provas { display: none; }
    .voltar-grade { display: inline-block; }
  }
</style>
