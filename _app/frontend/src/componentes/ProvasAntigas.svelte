<script lang="ts">
  import { untrack } from 'svelte'
  import { requisitar } from '../api/cliente'
  import type {
    ClassificacaoProvasEstado, Documento, EstimativaProvasSaida, Painel, ProvaSaida,
    ProvasSaida, QuestaoProvaSaida,
  } from '../api/tipos'
  import { citaSecao, codigoQuebravel, ordinal } from '../apresentacao'
  import DetalheQuestao from './DetalheQuestao.svelte'
  import Seletor from './Seletor.svelte'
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
  let editandoTopicos = $state(false)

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

  // As provas vêm da mais recente para a mais antiga: um rótulo por semestre e, na linha, só o tipo (EE1, 2Ch, Final…)
  const porSemestre = $derived.by(() => {
    const grupos: { semestre: string | null; provas: typeof visiveis }[] = []
    for (const p of visiveis) {
      const ultimo = grupos.at(-1)
      if (ultimo && ultimo.semestre === p.semestre) ultimo.provas.push(p)
      else grupos.push({ semestre: p.semestre, provas: [p] })
    }
    return grupos
  })

  // "EE1 21.1 (A)" debaixo do rótulo 2021.1 vira "EE1 (A)"; sem semestre reconhecido, o código fica inteiro
  function semSemestre(p: ProvaSaida): string {
    const m = p.semestre?.match(/^20(\d{2})\.([12])$/)
    if (!m) return p.codigo
    const curto = p.codigo.replace(new RegExp(`\\s*\\b(?:20)?${m[1]}[._-]${m[2]}\\b`), '').replace(/\s{2,}/g, ' ').trim()
    return curto || p.codigo
  }

  const opcoesFiltro = $derived([
    ...(unidade !== null
      ? [{ valor: 'unidade', rotulo: `Todos os tópicos da ${ordinal(unidade)} unidade` },
         ...painel.topicos.map((t) => ({ valor: `t:${t.id}`, rotulo: t.titulo }))]
      : []),
    { valor: 'todas', rotulo: 'Todas as unidades' },
    { valor: 'sem', rotulo: 'Sem tópico' },
    { valor: 'fora', rotulo: 'Fora da ementa' },
  ])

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
    editandoTopicos = false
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
  <div class="barra">
    <div class="filtro">
      <Seletor rotulo="Filtrar questões por tópico" opcoes={opcoesFiltro} valor={filtro} onmudar={(v) => (filtro = v)} />
    </div>
    <label class="check">
      <input type="checkbox" bind:checked={soNaoFeitas} />
      Só não feitas
    </label>
    {#if dados.pendentes_classificacao > 0 || classificando || estadoIA?.estado === 'erro' || aviso}
      <div class="ia" role="status">
        {#if classificando}
          <span class="suave numeros-tab">Classificando com IA · {estadoIA?.classificadas ?? 0}/{estadoIA?.total_questoes ?? dados.pendentes_classificacao}</span>
        {:else if estimativa?.motivo === 'sem_topicos'}
          <span class="suave">Importe o programa da matéria para classificar as questões.</span>
        {:else if dados.pendentes_classificacao > 0}
          <span class="suave numeros-tab">{dados.pendentes_classificacao} {dados.pendentes_classificacao === 1 ? 'questão sem tópico' : 'questões sem tópico'}</span>
          <span class="acao-ia">
            <button class="acao-suave" disabled={estimativa !== null && !estimativa.pode} onclick={() => void iniciarClassificacao(false, false)}>
              Classificar com IA
            </button>
            {#if estimativa && !estimativa.pode}
              <span class="suave">{MOTIVO[estimativa.motivo ?? ''] ?? estimativa.motivo}</span>
            {:else if estimativa}
              <span class="suave custo">≈ {reais(estimativa.custo_estimado_brl)}</span>
            {/if}
          </span>
        {/if}
        {#if estadoIA?.estado === 'erro' && estadoIA.erro}<span class="erro">{estadoIA.erro}</span>{/if}
        {#if aviso}<span class="suave">{aviso}</span>{/if}
      </div>
    {/if}
  </div>
  {#if teto}
    {@const tc = teto}
    <p class="alerta" role="alert">
      <span>Passaria do teto de {reais(tc.teto)} no mês (já foram {reais(tc.total)}).</span>
      <button class="acao-suave" onclick={() => void iniciarClassificacao(tc.reclassificar, true)}>Continuar</button>
      <button class="acao-texto" onclick={() => (teto = null)}>Cancelar</button>
    </p>
  {/if}

  <div class="provas-grade" class:com-aberta={!!achada}>
    <div class="coluna lista-provas">
      {#if visiveis.length === 0}
        <p class="suave">Nenhuma questão encontrada neste filtro.</p>
      {:else}
        {#each porSemestre as g (g.semestre ?? '')}
          <section class="semestre" aria-label={g.semestre ? `Provas de ${g.semestre}` : 'Provas sem semestre'}>
            <h2 class="rotulo">{g.semestre ?? 'Sem semestre'}</h2>
            {#each g.provas as p (p.id)}
              {@const feitas = p.questoes.filter((q) => trabalhada(q.id)).length}
              <div class="prova">
                <span class="codigo" title={p.codigo}>{codigoQuebravel(semSemestre(p))}</span>
                <span class="numeros">
                  {#each p.questoes as q (q.id)}
                    {@const m = (painel.marcacoes[String(q.id)] as Marca) ?? null}
                    {@const rot = `${p.codigo} #${q.rotulo}${m ? `, ${NOME_MARCA[m]}` : ''}`}
                    <button
                      class="questao {m ?? ''}"
                      class:selecionada={selecionada === q.id}
                      class:resolvida={resolvidas.has(q.id)}
                      title={resolvidas.has(q.id) ? 'resolução gravada' : undefined}
                      aria-label={rot}
                      aria-current={selecionada === q.id ? 'true' : undefined}
                      onclick={() => (selecionada = q.id)}
                    >{q.rotulo}</button>
                  {/each}
                </span>
                <span class="placar" title={`${feitas} de ${p.questoes.length} questões feitas`}>{feitas}/{p.questoes.length}</span>
              </div>
            {/each}
          </section>
        {/each}
      {/if}
      {#if dados.total_questoes > dados.pendentes_classificacao && !classificando && estimativa?.motivo !== 'sem_topicos'}
        <p class="rodape-lista">
          <button class="acao-texto" onclick={() => void iniciarClassificacao(true, false)}>Reclassificar todas</button>
        </p>
      {/if}
    </div>

    <div class="coluna menu" bind:this={menu}>
      {#if achada}
        {@const q = achada.questao}
        <button class="acao-texto voltar-grade" onclick={() => (selecionada = null)}>← Todas as questões</button>
        {#snippet topicosDaQuestao()}
          <div class="topicos-questao" role="region" aria-label="Tópicos da questão">
            {#if !editandoTopicos}
              <p class="resumo-topicos">
                {#if q.topicos.length}
                  {q.topicos.map((t) => t.titulo).join(' · ')}
                {:else if q.fora_ementa}
                  Fora da ementa
                {:else}
                  Sem tópico
                {/if}
                <button class="acao-texto" onclick={() => (editandoTopicos = true)}>editar</button>
              </p>
            {:else}
              <ul class="chips">
                {#each q.topicos as t (t.id)}
                  <li>
                    {t.titulo}
                    <button
                      type="button"
                      class="tirar"
                      aria-label={`Remover tópico ${t.titulo}`}
                      onclick={() => void salvarTopicos(q, q.topicos.filter((x) => x.id !== t.id).map((x) => x.id), false)}
                    ><svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 3.5 8.5 8.5M8.5 3.5 3.5 8.5" /></svg></button>
                  </li>
                {/each}
                {#if q.fora_ementa && q.topicos.length === 0}<li class="fora">Fora da ementa</li>{/if}
              </ul>
              <div class="acoes-topicos">
                <div class="adicionar">
                  <Seletor
                    rotulo="Adicionar tópico"
                    variante="compacto"
                    vazio="+ tópico"
                    valor={null}
                    opcoes={dados!.topicos.filter((t) => !q.topicos.some((x) => x.id === t.id)).map((t) => ({ valor: String(t.id), rotulo: t.titulo, detalhe: `${t.unidade}ª` }))}
                    onmudar={(v) => void salvarTopicos(q, [...q.topicos.map((t) => t.id), Number(v)], false)}
                  />
                </div>
                <button type="button" class="acao-texto" onclick={() => void salvarTopicos(q, [], !q.fora_ementa)}>
                  {q.fora_ementa ? 'Está na ementa' : 'Fora da ementa'}
                </button>
                <button type="button" class="acao-texto" onclick={() => (editandoTopicos = false)}>pronto</button>
              </div>
            {/if}
          </div>
        {/snippet}
        <DetalheQuestao
          {uid}
          lista={achada.prova}
          questao={q}
          marca={marcaDe(q.id)}
          secao={secaoAtiva}
          resolucao={resolucoesPorQuestao.get(q.id) ?? null}
          resumo={resumoAtivo}
          hrefResumo={resumoAtivo ? montarHash({ tela: 'materia', uid, unidade: unidade ?? 1, area: 'documentos', documento: resumoAtivo.id }) : ''}
          formulas={formulasAtivas}
          ehProva={true}
          abaixoDoTitulo={topicosDaQuestao}
          onmarcar={aoMarcar}
          onanterior={ordemVisivel.indexOf(q.id) > 0 ? () => passo(-1) : undefined}
          onproxima={ordemVisivel.indexOf(q.id) < ordemVisivel.length - 1 ? () => passo(1) : undefined}
        />
      {:else}
        <p class="dica">Escolha uma questão.</p>
      {/if}
    </div>
  </div>
{/if}

<style>
  .vazio { display: grid; gap: 0.4rem; justify-items: start; }
  /* filtro, "só não feitas" e a IA numa linha só, acima das duas colunas */
  .barra { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1.5rem; margin-bottom: 1.1rem; font-size: 0.92rem; }
  .filtro { width: min(20rem, 100%); }
  .check { display: inline-flex; gap: 0.4rem; align-items: center; color: var(--suave); cursor: pointer; }
  .check input { accent-color: var(--destaque); margin: 0; }
  .ia { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem 0.75rem; margin-left: auto; }
  .numeros-tab, .custo { font-variant-numeric: tabular-nums; }
  .acao-ia { display: inline-flex; align-items: baseline; gap: 0.6rem; white-space: nowrap; }
  .custo { font-size: 0.85rem; }
  .erro { color: var(--err); }
  .alerta { display: flex; flex-wrap: wrap; gap: 0.4rem 0.9rem; align-items: center; margin: -0.4rem 0 1.1rem; font-size: 0.92rem; }
  .provas-grade { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(17rem, 0.8fr) minmax(0, 1.5fr); gap: 1.75rem; }
  .coluna { min-height: 0; overflow-y: auto; overflow-x: hidden; padding-right: 0.6rem; }
  .menu { border-left: 1px solid var(--fio); padding-left: 2rem; }
  .semestre { display: grid; gap: 0.35rem; }
  .semestre + .semestre { margin-top: 1.2rem; }
  .semestre h2 { margin: 0 0 0.1rem; font-weight: 400; }
  /* tipo da prova · números · placar, como as listas: os números começam todos na mesma coluna */
  .prova { display: grid; grid-template-columns: minmax(3.2rem, 6.5rem) minmax(0, 1fr) auto; align-items: first baseline; column-gap: 0.9rem; }
  .codigo { font-family: var(--fonte-titulo); font-size: 1.05rem; text-wrap: balance; overflow-wrap: anywhere; }
  .numeros { display: flex; flex-wrap: wrap; gap: 0.3rem 1rem; }
  .placar { font-size: 0.85rem; color: var(--suave); font-variant-numeric: tabular-nums; white-space: nowrap; }
  /* número solto, como em GradeQuestoes: a marca pela cor e pelo traço embaixo; a questão aberta em negrito */
  .questao { min-width: 1.6rem; padding: 0 2px; background: none; border: 0; border-bottom: 2px solid transparent; font: inherit; font-size: 1rem; font-variant-numeric: tabular-nums; color: var(--suave); cursor: pointer; transition: color var(--transicao); }
  .questao:hover { color: var(--destaque-texto); }
  .questao.ok { color: var(--ok); border-bottom-color: var(--ok); }
  .questao.err { color: var(--err); border-bottom: 3px double var(--err); }
  .questao.dub { color: var(--dub-texto); border-bottom: 2px dashed var(--dub); }
  .questao.selecionada { font-weight: 600; }
  .questao.selecionada:not(.ok):not(.err):not(.dub) { color: var(--texto); }
  .questao.resolvida:not(.ok):not(.err):not(.dub) { color: var(--texto); border-bottom: 2px dotted var(--suave); }
  .rodape-lista { margin: 1.5rem 0 0; font-size: 0.85rem; }
  /* os tópicos da questão: uma linha de texto sob o título; editar abre os controles no mesmo lugar */
  .topicos-questao { margin: 0.2rem 0 0.9rem; font-size: 0.85rem; color: var(--suave); }
  .resumo-topicos { margin: 0; text-wrap: pretty; }
  .resumo-topicos .acao-texto { margin-left: 0.6rem; }
  .chips { list-style: none; margin: 0 0 0.5rem; padding: 0; display: flex; flex-wrap: wrap; gap: 0.35rem 0.5rem; }
  .chips li { display: inline-flex; align-items: center; gap: 0.25rem; padding: 0.15rem 0.35rem 0.15rem 0.7rem; border-radius: 999px; background: var(--leve); color: var(--texto); }
  .chips li.fora { padding-right: 0.7rem; color: var(--suave); }
  .tirar { display: inline-grid; place-items: center; width: 1.3rem; height: 1.3rem; border: 0; border-radius: 999px; background: none; color: var(--suave); cursor: pointer; }
  .tirar:hover { color: var(--texto); background: color-mix(in srgb, var(--texto) 9%, transparent); }
  .tirar svg { width: 0.7rem; height: 0.7rem; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; }
  .acoes-topicos { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem 1.1rem; }
  .adicionar { width: min(16rem, 100%); }
  .dica { margin: 0; font-family: var(--fonte-titulo); font-size: 1.3rem; }
  .voltar-grade { display: none; margin-bottom: 0.8rem; font-size: 0.92rem; }
  @media (max-width: 900px) {
    .provas-grade { grid-template-columns: 1fr; gap: 1rem; }
    .coluna { overflow: visible; padding-right: 0; }
    .menu { border-left: 0; padding-left: 0; }
    .provas-grade.com-aberta .lista-provas { display: none; }
    .voltar-grade { display: inline-block; }
    .ia { margin-left: 0; }
  }
  @media (hover: none), (pointer: coarse) {
    .questao { padding: 0.25rem 0.35rem; min-width: 2rem; }
  }
</style>
