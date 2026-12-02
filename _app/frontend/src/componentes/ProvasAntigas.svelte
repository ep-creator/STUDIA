<script lang="ts">
  // Praticar → Provas antigas. Antes de uma prova a pergunta é "o que eu faço agora?": a tela abre num bloco de
  // começo (quantas questões desta unidade, quantas feitas, quantas para revisar e o botão para a próxima), com o
  // índice das provas ao lado, da mais recente para a mais antiga. O filtro é de estudo (unidade/tópico e situação);
  // "sem tópico" e "fora da ementa" são arrumação e ficam no pé da lista.
  import { untrack } from 'svelte'
  import { requisitar } from '../api/cliente'
  import type {
    ClassificacaoProvasEstado, Documento, EstimativaProvasSaida, Painel, ProvaSaida,
    ProvasSaida, QuestaoProvaSaida,
  } from '../api/tipos'
  import { citaSecao, codigoQuebravel, ordinal, provaPerto, textoTopoProva } from '../apresentacao'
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
  // títulos do programa vêm do PDF com "R^2"; na tela, o expoente de verdade
  const legivel = (t: string) => t.replace(/\^2\b/g, '²').replace(/\^3\b/g, '³').replace(/\^n\b/g, 'ⁿ')
  // títulos do programa chegam a 90 letras; no menu, até a primeira pausa ou ~44 letras
  const curto = (t: string) => {
    const pausa = t.search(/[:;(]/)
    const base = pausa > 12 ? t.slice(0, pausa).trim() : t
    return base.length > 44 ? `${base.slice(0, 42).trimEnd()}…` : base
  }

  let dados = $state<ProvasSaida | null>(null)
  let estimativa = $state<EstimativaProvasSaida | null>(null)
  let estadoIA = $state<ClassificacaoProvasEstado | null>(null)
  let teto = $state<{ total: number; teto: number; reclassificar: boolean } | null>(null)
  let pedidoReclassificar = $state<EstimativaProvasSaida | null>(null)
  let alertaReclassificar = $state<HTMLElement>()
  $effect(() => { if (pedidoReclassificar) alertaReclassificar?.scrollIntoView?.({ block: 'nearest' }) })
  let aviso = $state('')
  let carregando = $state(true)

  // O que estudar: a unidade (ou um tópico dela) ou todas; e a situação. "sem"/"fora" só pelo pé da lista.
  type Escopo = 'unidade' | 'todas' | 'sem' | 'fora'
  type Situacao = 'todas' | 'naoFeitas' | 'revisar'
  let escopo = $state<Escopo>('unidade')
  let topico = $state<number | null>(null)
  let situacao = $state<Situacao>('todas')
  let soRecentes = $state(false)
  let recentesDecidido = false
  let recentesAutomatico = $state(false)
  let selecionada = $state<number | null>(null)
  let menu = $state<HTMLElement>()
  let editandoTopicos = $state(false)

  // Recém-importadas (nada classificado ainda): a unidade viria vazia, então começa em "sem tópico" e volta para a
  // unidade quando a classificação terminar (se a pessoa não tiver trocado nesse meio-tempo).
  let escopoAutomatico = false
  function ajustarEscopoInicial(p: ProvasSaida) {
    const algumaClassificada = p.provas.some((pr) => pr.questoes.some((q) => q.classificada))
    if (!algumaClassificada && p.total_questoes > 0 && escopo === 'unidade') {
      escopo = 'sem'
      escopoAutomatico = true
    } else if (algumaClassificada && escopoAutomatico) {
      if (escopo === 'sem') escopo = 'unidade'
      escopoAutomatico = false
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
    untrack(() => ajustarEscopoInicial(p))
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
    pedidoReclassificar = null
    aviso = ''
    escopoAutomatico = false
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

  // Trocar de unidade no topo desfaz o tópico escolhido (era da outra unidade)
  let unidadeAnterior: number | null | undefined
  $effect(() => {
    const u = unidade
    untrack(() => {
      if (unidadeAnterior !== undefined && unidadeAnterior !== u) {
        topico = null
        if (escopo !== 'unidade') escopo = 'unidade'
        if (recentesAutomatico || !soRecentes) {
          const perto = provaPerto(provaDaUnidade, new Date()) && desdeAno !== null
          soRecentes = perto
          recentesAutomatico = perto
        }
        selecionada = null
      }
      unidadeAnterior = u
    })
  })

  const classificando = $derived(estadoIA?.estado === 'classificando')

  async function iniciarClassificacao(reclassificar: boolean, confirmado: boolean) {
    if (classificando) return
    const minha = vez
    teto = null
    pedidoReclassificar = null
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

  // reclassificar mexe em todas as questões e custa: primeiro mostra quantas e quanto, numa linha, e só depois faz
  async function pedirReclassificar() {
    try {
      pedidoReclassificar = await requisitar<EstimativaProvasSaida>(
        'GET', `/api/materias/${encodeURIComponent(uid)}/provas/classificacao/estimativa?reclassificar=true`,
      )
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
  const marcaQ = (id: number) => (painel.marcacoes[String(id)] as Marca) ?? null
  const trabalhada = (id: number) => !!marcaQ(id) || resolvidas.has(id)
  const paraRevisar = (id: number) => marcaQ(id) === 'err' || marcaQ(id) === 'dub'

  // semestre de cada questão (para o recorte das provas recentes) e o ano a partir do qual uma prova é "recente"
  const semestreDe = $derived(new Map((dados?.provas ?? []).flatMap((p) => p.questoes.map((q) => [q.id, p.semestre] as const))))
  const desdeAno = $derived.by(() => {
    const anos = (dados?.provas ?? []).map((p) => Number(p.semestre?.slice(0, 4))).filter((a) => a > 0)
    return anos.length ? Math.max(...anos) - 1 : null
  })
  const ehRecente = (id: number) => desdeAno !== null && Number(semestreDe.get(id)?.slice(0, 4)) >= desdeAno

  function noEscopo(q: QuestaoProvaSaida): boolean {
    if (soRecentes && (escopo === 'unidade' || escopo === 'todas') && !ehRecente(q.id)) return false
    if (escopo === 'todas') return !q.fora_ementa && q.topicos.length > 0 && (topico === null || q.topicos.some((t) => t.id === topico))
    if (escopo === 'sem') return !q.fora_ementa && q.topicos.length === 0
    if (escopo === 'fora') return q.fora_ementa
    if (topico !== null) return q.topicos.some((t) => t.id === topico)
    return unidade !== null && q.topicos.some((t) => t.unidade === unidade)
  }

  function naSituacao(q: QuestaoProvaSaida): boolean {
    // a questão aberta fica na lista mesmo depois de marcada: "Próxima" anda a partir dela, sem pular para o topo
    if (q.id === selecionada) return true
    if (situacao === 'naoFeitas') return !trabalhada(q.id)
    if (situacao === 'revisar') return paraRevisar(q.id)
    return true
  }

  // ordem dentro do semestre: EE1, EE2, EE3, 2ª chamada, final (o motor manda em ordem alfabética)
  function ordemTipo(codigo: string): number {
    const c = codigo.toLowerCase()
    const ee = c.match(/^ee(\d)/)
    if (ee) return Number(ee[1])
    if (c.startsWith('2ch')) return 8
    if (c.startsWith('final')) return 9
    return 10
  }

  // "EE1 21.1 (A)" debaixo do rótulo 2021.1 vira "EE1 (A)"; sem semestre reconhecido, o código fica inteiro
  function semSemestre(p: ProvaSaida): string {
    const m = p.semestre?.match(/^20(\d{2})\.([12])$/)
    if (!m) return p.codigo
    const curto = p.codigo.replace(new RegExp(`\\s*\\b(?:20)?${m[1]}[._-]${m[2]}\\b`), '').replace(/\s{2,}/g, ' ').trim()
    return curto || p.codigo
  }

  // provas com questões no escopo; em cada uma, quais estão no escopo e quais aparecem com a situação escolhida
  const doEscopo = $derived(
    (dados?.provas ?? [])
      .map((p) => ({ prova: p, escopo: p.questoes.filter(noEscopo) }))
      .filter((x) => x.escopo.length > 0),
  )
  const visiveis = $derived(
    (dados?.provas ?? [])
      .map((p) => ({
        prova: p,
        escopo: p.questoes.filter(noEscopo),
        visiveis: p.questoes.filter((q) => q.id === selecionada || (noEscopo(q) && naSituacao(q))),
      }))
      .filter((x) => x.visiveis.length > 0),
  )

  const porSemestre = $derived.by(() => {
    const grupos: { semestre: string | null; provas: typeof visiveis }[] = []
    for (const x of visiveis) {
      const ultimo = grupos.at(-1)
      if (ultimo && ultimo.semestre === x.prova.semestre) ultimo.provas.push(x)
      else grupos.push({ semestre: x.prova.semestre, provas: [x] })
    }
    for (const g of grupos) g.provas.sort((a, b) => ordemTipo(semSemestre(a.prova)) - ordemTipo(semSemestre(b.prova)) || a.prova.codigo.localeCompare(b.prova.codigo))
    return grupos
  })

  const ordemVisivel = $derived(porSemestre.flatMap((g) => g.provas.flatMap((x) => x.visiveis.map((q) => q.id))))
  const posicao = $derived(selecionada === null ? -1 : ordemVisivel.indexOf(selecionada))

  // o índice acompanha: volta ao topo (a prova mais recente) quando o recorte muda, e mostra a questão aberta
  let indice = $state<HTMLElement>()
  $effect(() => {
    void escopo; void topico; void situacao; void unidade
    untrack(() => indice?.scrollTo?.({ top: 0 }))
  })
  $effect(() => {
    if (selecionada === null) return
    const id = selecionada
    requestAnimationFrame(() => {
      const el = indice?.querySelector<HTMLElement>(`[data-questao="${id}"]`)
      el?.scrollIntoView?.({ block: 'nearest' })
      if (document.activeElement instanceof HTMLElement && document.activeElement.matches('.lista-provas button.questao')) el?.focus()
    })
  })

  // o placar do escopo inteiro (não muda com a situação escolhida)
  const contas = $derived.by(() => {
    const ids = doEscopo.flatMap((x) => x.escopo.map((q) => q.id))
    return { total: ids.length, feitas: ids.filter(trabalhada).length, revisar: ids.filter(paraRevisar).length }
  })
  // o escopo na ordem do índice: da prova mais recente para a mais antiga, EE1 → EE3 → 2ª chamada → final
  const escopoOrdenado = $derived(
    [...doEscopo]
      .sort((a, b) => (b.prova.semestre ?? '').localeCompare(a.prova.semestre ?? '') || ordemTipo(semSemestre(a.prova)) - ordemTipo(semSemestre(b.prova)))
      .flatMap((x) => x.escopo.map((q) => ({ id: q.id, semestre: x.prova.semestre }))),
  )
  // o que conta como "a fazer" depende da situação: em "Só ✗ e ?" são as marcadas para revisar
  const aFazer = (id: number) => (situacao === 'revisar' ? paraRevisar(id) : !trabalhada(id))
  const proximaDoEscopo = $derived(escopoOrdenado.find((q) => aFazer(q.id))?.id ?? null)

  // ritmo para a reta final: das provas dos dois últimos anos, quantas há e quantas faltam neste recorte
  const recentes = $derived.by(() => {
    if (desdeAno === null) return null
    const ids = escopoOrdenado.filter((q) => ehRecente(q.id)).map((q) => q.id)
    return { desde: desdeAno, ate: desdeAno + 1, total: ids.length, faltam: ids.filter((id) => !trabalhada(id)).length }
  })

  // a prova da unidade já passou? então o título não diz "para a prova"
  const hojeISO = new Date().toLocaleDateString('sv-SE')
  const provaDaUnidade = $derived.by(() => {
    const u = painel.unidades.find((x) => x.numero === unidade)
    if (!u) return null
    const e = painel.eventos.find((ev) => ev.tipo === 'prova' && ev.unidade_id === u.id)
    return e ? { data: e.data, hora_inicio: e.hora_inicio } : u.data_prova ? { data: u.data_prova, hora_inicio: null } : null
  })
  const provaJaFoi = $derived(!!provaDaUnidade && provaDaUnidade.data < hojeISO)
  // com a prova a uma semana ou menos, começa só nas provas recentes (uma vez; depois a escolha é da pessoa)
  $effect(() => {
    if (!dados || recentesDecidido) return
    recentesDecidido = true
    if (provaPerto(provaDaUnidade, new Date()) && desdeAno !== null) untrack(() => { soRecentes = true; recentesAutomatico = true })
  })

  const contagemFora = $derived((dados?.provas ?? []).reduce((n, p) => n + p.questoes.filter((q) => q.fora_ementa).length, 0))
  const contagemSem = $derived((dados?.provas ?? []).reduce((n, p) => n + p.questoes.filter((q) => !q.fora_ementa && q.topicos.length === 0).length, 0))

  const topicosDaUnidade = $derived(painel.topicos)
  // por tópico: quantas questões de prova antiga e quantas marcadas ✗/?
  const porTopico = $derived.by(() => {
    const m = new Map<number, { provas: Set<number>; revisar: number }>()
    for (const p of dados?.provas ?? []) for (const q of p.questoes) for (const t of q.topicos) {
      if (soRecentes && !ehRecente(q.id)) continue
      const c = m.get(t.id) ?? { provas: new Set<number>(), revisar: 0 }
      c.provas.add(p.id)
      if (paraRevisar(q.id)) c.revisar++
      m.set(t.id, c)
    }
    return m
  })
  const detalheTopico = (id: number, unidadeTopico?: number) => {
    const c = porTopico.get(id)
    const n = c?.provas.size ?? 0
    const base = `em ${n} ${n === 1 ? 'prova' : 'provas'}${c?.revisar ? ` · ${c.revisar} para revisar` : ''}`
    return unidadeTopico ? `${unidadeTopico}ª · ${base}` : base
  }
  const opcoesTopico = $derived(
    escopo === 'todas'
      ? (dados?.topicos ?? []).map((t) => ({ valor: String(t.id), rotulo: curto(legivel(t.titulo)), detalhe: detalheTopico(t.id, t.unidade) }))
      : topicosDaUnidade.map((t) => ({ valor: String(t.id), rotulo: curto(legivel(t.titulo)), detalhe: detalheTopico(t.id) })),
  )
  // os que mais caem na unidade: em quantas das provas (do recorte) o tópico apareceu
  const maisCobrados = $derived.by(() => {
    if (escopo !== 'unidade' || topico !== null) return []
    const idsUnidade = new Set(topicosDaUnidade.map((t) => t.id))
    const provasCom = new Map<number, Set<number>>()
    const provasDaUnidade = new Set<number>()
    for (const p of dados?.provas ?? []) for (const q of p.questoes) {
      if (soRecentes && !ehRecente(q.id)) continue
      for (const t of q.topicos) if (idsUnidade.has(t.id)) {
        provasDaUnidade.add(p.id)
        if (!provasCom.has(t.id)) provasCom.set(t.id, new Set())
        provasCom.get(t.id)!.add(p.id)
      }
    }
    return topicosDaUnidade
      .map((t) => ({ id: t.id, titulo: legivel(t.titulo), provas: provasCom.get(t.id)?.size ?? 0, de: provasDaUnidade.size, revisar: porTopico.get(t.id)?.revisar ?? 0 }))
      .filter((t) => t.provas > 0)
      .sort((a, b) => b.provas - a.provas)
      .slice(0, 3)
  })
  const rotuloEscopo = $derived.by(() => {
    if (escopo === 'sem') return 'Sem tópico'
    if (escopo === 'fora') return 'Fora da ementa'
    const t = topico !== null ? topicosDaUnidade.find((x) => x.id === topico) : null
    const tt = topico !== null ? (dados?.topicos ?? []).find((x) => x.id === topico) : null
    if (t || tt) return legivel((t ?? tt)!.titulo)
    if (escopo === 'todas') return 'Todas as unidades'
    if (unidade === null) return 'Esta unidade'
    return provaJaFoi ? `Questões da ${ordinal(unidade)} unidade` : `Para a prova da ${ordinal(unidade)} unidade`
  })

  const achada = $derived.by(() => {
    if (!dados || selecionada === null) return null
    for (const p of dados.provas) {
      const q = p.questoes.find((x) => x.id === selecionada)
      if (q) return { prova: p, questao: q }
    }
    return null
  })

  // Link profundo (Hoje → Para revisar ou URL direta): seleciona a questão e alarga o escopo se ela estiver fora
  $effect(() => {
    if (questao === null || !dados) return
    let alvo: QuestaoProvaSaida | null = null
    for (const p of dados.provas) {
      const q = p.questoes.find((x) => x.id === questao)
      if (q) { alvo = q; break }
    }
    if (!alvo) return
    selecionada = alvo.id
    if (!untrack(() => noEscopo(alvo!))) {
      escopo = alvo.fora_ementa ? 'fora' : alvo.topicos.length === 0 ? 'sem' : 'todas'
      topico = null
    }
  })

  // Mantém a questão aberta no endereço (com ?aba=provas)
  $effect(() => {
    if (unidade === null) return
    const alvo = montarHash({ tela: 'materia', uid, unidade, area: 'listas', questao: achada?.questao.id ?? null, aba: 'provas' })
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

  const proximaAFazer = () => {
    const i = ordemVisivel.indexOf(selecionada ?? -1)
    return [...ordemVisivel.slice(i + 1), ...ordemVisivel.slice(0, i + 1)].find((id) => id !== selecionada && aFazer(id))
  }

  // já marcada (ou resolvida)? o "Próxima" do cabeçalho pula para a próxima a fazer: no toque não há a tecla N
  function proximaDepoisDeMarcar(id: number): (() => void) | null {
    if (!trabalhada(id)) return null
    const alvo = proximaAFazer()
    return alvo === undefined ? null : () => { selecionada = alvo }
  }

  function voltarAoIndice() {
    const era = selecionada
    selecionada = null
    requestAnimationFrame(() => indice?.querySelector<HTMLElement>(`[data-questao="${era}"]`)?.scrollIntoView?.({ block: 'center' }))
  }

  function refazerRevisar() {
    situacao = 'revisar'
    const primeira = escopoOrdenado.find((q) => paraRevisar(q.id))
    if (primeira) selecionada = primeira.id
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
    const k = e.key.toLowerCase()
    if (achada && e.key in MARCA_TECLA) {
      e.preventDefault()
      aoMarcar(achada.questao.id, MARCA_TECLA[e.key])
    } else if (achada && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      const alvo = ordemVisivel[ordemVisivel.indexOf(achada.questao.id) + (e.key === 'ArrowRight' ? 1 : -1)]
      if (alvo !== undefined) {
        e.preventDefault()
        selecionada = alvo
      }
    } else if (k === 'n') {
      e.preventDefault()
      const prox = achada ? proximaAFazer() : proximaDoEscopo
      if (prox !== undefined && prox !== null) selecionada = prox
      else avisar(situacao === 'revisar' ? 'Nenhuma ✗ ou ? para refazer aqui.' : 'Nada a fazer aqui: todas feitas.')
    } else if (k === 'f') {
      e.preventDefault()
      situacao = situacao === 'naoFeitas' ? 'todas' : 'naoFeitas'
    } else if (k === 'r') {
      e.preventDefault()
      situacao = situacao === 'revisar' ? 'todas' : 'revisar'
    } else if (e.key === 'Escape' && achada) {
      selecionada = null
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
  const SITUACOES: { valor: Situacao; rotulo: string; tecla: string }[] = [
    { valor: 'naoFeitas', rotulo: 'Só não feitas', tecla: 'F' },
    { valor: 'revisar', rotulo: 'Só ✗ e ?', tecla: 'R' },
  ]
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
  <div class="provas" class:com-aberta={!!achada}>
    <div class="barra">
      <div class="grupo" role="group" aria-label="Questões de">
        {#if unidade !== null}
          <button class="opcao" class:ativa={escopo === 'unidade'} aria-pressed={escopo === 'unidade'}
            onclick={() => { if (escopo !== 'unidade') topico = null; escopo = 'unidade'; escopoAutomatico = false }}>{ordinal(unidade)} unidade</button>
        {/if}
        <button class="opcao" class:ativa={escopo === 'todas'} aria-pressed={escopo === 'todas'}
          onclick={() => { if (escopo !== 'todas') topico = null; escopo = 'todas'; escopoAutomatico = false }}>Todas as unidades</button>
        {#if escopo === 'sem' || escopo === 'fora'}
          <span class="opcao ativa extra">
            {escopo === 'sem' ? 'Sem tópico' : 'Fora da ementa'}
            <button class="fechar" aria-label="Voltar para a unidade" onclick={() => { escopo = 'unidade'; escopoAutomatico = false }}>
              <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 3.5 8.5 8.5M8.5 3.5 3.5 8.5" /></svg>
            </button>
          </span>
        {/if}
      </div>
      {#if escopo === 'unidade' || escopo === 'todas'}
        <div class="filtro">
          <Seletor
            rotulo="Tópico"
            variante="compacto"
            valor={topico === null ? '' : String(topico)}
            opcoes={[{ valor: '', rotulo: 'Todos os tópicos' }, ...opcoesTopico]}
            onmudar={(v) => (topico = v ? Number(v) : null)}
          />
          {#if topico !== null}
            <button class="fechar" aria-label="Todos os tópicos" title="Todos os tópicos" onclick={() => (topico = null)}>
              <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 3.5 8.5 8.5M8.5 3.5 3.5 8.5" /></svg>
            </button>
          {/if}
        </div>
      {/if}
      <div class="grupo situacao" role="group" aria-label="Situação">
        {#if desdeAno !== null && (escopo === 'unidade' || escopo === 'todas')}
          <button class="opcao" class:ativa={soRecentes} aria-pressed={soRecentes} title="Só as provas dos dois últimos anos"
            onclick={() => { soRecentes = !soRecentes; recentesAutomatico = false }}>Só {desdeAno}–{String(desdeAno + 1).slice(2)}</button>
        {/if}
        {#each SITUACOES as s (s.valor)}
          <button class="opcao" class:ativa={situacao === s.valor} aria-pressed={situacao === s.valor}
            title={`Tecla ${s.tecla}`} onclick={() => (situacao = situacao === s.valor ? 'todas' : s.valor)}>{s.rotulo}<kbd class="tecla" aria-hidden="true">{s.tecla}</kbd></button>
        {/each}
      </div>
      {#if dados.pendentes_classificacao > 0 || classificando || estadoIA?.estado === 'erro' || aviso}
        <div class="ia" role="status">
          {#if classificando}
            <span class="suave numeros-tab">Classificando com IA · {estadoIA?.classificadas ?? 0}/{estadoIA?.total_questoes ?? dados.pendentes_classificacao}</span>
          {:else if estimativa?.motivo === 'sem_topicos'}
            <span class="suave">Importe o programa da matéria para classificar as questões.</span>
          {:else if dados.pendentes_classificacao > 0}
            <button class="acao-texto numeros-tab" title="Ver as questões sem tópico"
              onclick={() => { escopo = 'sem'; topico = null; escopoAutomatico = false }}>{dados.pendentes_classificacao} {dados.pendentes_classificacao === 1 ? 'questão sem tópico' : 'questões sem tópico'}</button>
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


    <div class="provas-grade">
      <div class="coluna lista-provas" bind:this={indice}>
        {#if visiveis.length === 0}
          <p class="suave">
            {#if contas.total === 0}Nenhuma questão de prova antiga em {rotuloEscopo.toLowerCase()}.
            {:else if situacao === 'naoFeitas'}Todas as questões daqui já foram feitas.
            {:else}Nada para revisar aqui.{/if}
          </p>
        {:else}
          <p class="legenda" aria-hidden="true">
            <span><span class="questao ok">n</span> acertei</span>
            <span><span class="questao err">n</span> errei</span>
            <span><span class="questao dub">n</span> dúvida</span>
            <span><span class="questao resolvida">n</span> resolução sua</span>
          </p>
          <div class="indice-grade">
          {#each porSemestre as g (g.semestre ?? '')}
            <section class="semestre" aria-label={g.semestre ? `Provas de ${g.semestre}` : 'Provas sem semestre'}>
              <h2 class="rotulo">{g.semestre ?? 'Sem semestre'}</h2>
              {#each g.provas as x (x.prova.id)}
                {@const p = x.prova}
                {@const doEsc = new Set(x.escopo.map((q) => q.id))}
                {@const vis = new Set(x.visiveis.map((q) => q.id))}
                {@const feitas = x.escopo.filter((q) => trabalhada(q.id)).length}
                <div class="prova">
                  <span class="codigo" title={`${p.codigo} · ${feitas} de ${x.escopo.length} feitas`}>{codigoQuebravel(semSemestre(p))}</span>
                  <span class="numeros">
                    {#each p.questoes as q (q.id)}
                      {#if vis.has(q.id) || (doEsc.has(q.id) && marcaQ(q.id))}
                        {@const m = marcaQ(q.id)}
                        <button
                          data-questao={q.id}
                          tabindex={(selecionada ?? ordemVisivel[0]) === q.id ? 0 : -1}
                          class:recolhida={!vis.has(q.id)}
                          class="questao {m ?? ''}"
                          class:selecionada={selecionada === q.id}
                          class:resolvida={resolvidas.has(q.id)}
                          title={resolvidas.has(q.id) ? 'resolução gravada' : undefined}
                          aria-label={`${p.codigo} #${q.rotulo}${m ? `, ${NOME_MARCA[m]}` : ''}`}
                          aria-current={selecionada === q.id ? 'true' : undefined}
                          onclick={() => (selecionada = q.id)}
                        >{q.rotulo}</button>
                      {:else}
                        <!-- fora do filtro: aparece apagada, para a prova não parecer cortada -->
                        <span class="questao apagada" aria-hidden="true" title="Fora deste filtro">{q.rotulo}</span>
                      {/if}
                    {/each}
                  </span>
                </div>
              {/each}
            </section>
          {/each}
          </div>
        {/if}
        <p class="rodape-lista">
          {#if contagemFora}<button class="acao-texto" title="Questões cujo assunto não está no programa atual da matéria"
            onclick={() => { escopo = 'fora'; topico = null; escopoAutomatico = false }}>{contagemFora} fora da ementa</button>{/if}
          {#if contagemSem && dados.pendentes_classificacao === 0}<button class="acao-texto"
            onclick={() => { escopo = 'sem'; topico = null; escopoAutomatico = false }}>{contagemSem} sem tópico</button>{/if}
          {#if dados.total_questoes > dados.pendentes_classificacao && !classificando && estimativa?.motivo !== 'sem_topicos'}
            <button class="acao-texto" onclick={() => void pedirReclassificar()}>Reclassificar todas</button>
          {/if}

        </p>
        {#if pedidoReclassificar}
          {@const pr = pedidoReclassificar}
          <p class="alerta" role="alert" bind:this={alertaReclassificar}>
            {#if pr.pode}
              <span>Reclassificar {pr.questoes} questões com IA, ≈ {reais(pr.custo_estimado_brl)}? As que você ajustou à mão ficam como estão.</span>
              <button class="acao-suave" onclick={() => void iniciarClassificacao(true, false)}>Reclassificar</button>
            {:else}
              <span>{MOTIVO[pr.motivo ?? ''] ?? 'Nada para reclassificar.'}</span>
            {/if}
            <button class="acao-texto" onclick={() => (pedidoReclassificar = null)}>Cancelar</button>
          </p>
        {/if}
      </div>

      <div class="coluna menu" bind:this={menu}>
        {#if achada}
          {@const q = achada.questao}
          <button class="acao-texto voltar-grade" onclick={voltarAoIndice}>← Todas as questões</button>
          {#snippet topicosDaQuestao()}
            <div class="topicos-questao" role="region" aria-label="Tópicos da questão">
              {#if !editandoTopicos}
                <p class="resumo-topicos">
                  {#if posicao >= 0}<span class="posicao" title="Posição nesta lista">{posicao + 1} de {ordemVisivel.length}</span>{/if}
                  {#if q.topicos.length}
                    {q.topicos.map((t) => legivel(t.titulo) + (unidade !== null && t.unidade !== unidade ? ` (${t.unidade}ª)` : '')).join(' · ')}
                    {#if q.topicos.every((t) => t.origem === 'agente')}<span class="origem">pela IA</span>{/if}
                  {:else if q.fora_ementa}
                    Fora da ementa
                  {:else}
                    Sem tópico
                  {/if}
                  <button class="acao-texto" onclick={() => (editandoTopicos = true)}>editar</button>
                </p>
              {:else}
                {#if posicao >= 0}<p class="resumo-topicos"><span class="posicao">{posicao + 1} de {ordemVisivel.length}</span></p>{/if}
                <ul class="chips">
                  {#each q.topicos as t (t.id)}
                    <li>
                      {legivel(t.titulo)}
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
                      opcoes={dados!.topicos.filter((t) => !q.topicos.some((x) => x.id === t.id)).map((t) => ({ valor: String(t.id), rotulo: legivel(t.titulo), detalhe: `${t.unidade}ª` }))}
                      onmudar={(v) => void salvarTopicos(q, [...q.topicos.map((t) => t.id), Number(v)], false)}
                    />
                  </div>
                  <button type="button" class="acao-texto" title="Questão de assunto que não está no programa atual"
                    onclick={() => void salvarTopicos(q, [], !q.fora_ementa)}>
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
            onproximaAFazer={() => { const p = proximaAFazer(); if (p !== undefined) selecionada = p }}
            onmarcar={aoMarcar}
            onanterior={ordemVisivel.indexOf(q.id) > 0 ? () => passo(-1) : undefined}
            onproxima={proximaDepoisDeMarcar(q.id) ?? (ordemVisivel.indexOf(q.id) < ordemVisivel.length - 1 ? () => passo(1) : undefined)}
            rotuloProxima={proximaDepoisDeMarcar(q.id) ? 'Próxima a fazer ›' : 'Próxima ›'}
          />
        {:else}
          <!-- o começo: o que este recorte tem e por onde seguir -->
          <section class="inicio" aria-label="Por onde começar">
            <h2>{rotuloEscopo}</h2>
            {#if escopo === 'unidade' && topico === null && provaDaUnidade && !provaJaFoi}
              <p class="quando">{textoTopoProva(provaDaUnidade, new Date())}</p>
            {/if}
            {#if contas.total}
              <p class="contas">
                <span><strong>{contas.total}</strong> {contas.total === 1 ? 'questão' : 'questões'}</span>
                <span title="Marcadas (✓, ✗ ou ?) ou com resolução sua"><strong>{contas.feitas}</strong> {contas.feitas === 1 ? 'feita' : 'feitas'}</span>
                <span><strong>{contas.revisar}</strong> para revisar</span>
              </p>
              {#if escopo === 'fora'}
                <p class="suave">Assuntos que não estão no programa atual: não devem cair na prova.</p>
              {:else if recentes && soRecentes}
                <p class="ritmo"><span class="suave">Só as provas de {recentes.desde}–{String(recentes.ate).slice(2)}{recentesAutomatico ? ', porque a prova está perto' : ''}.</span>
                  <button class="acao-texto" onclick={() => { soRecentes = false; recentesAutomatico = false }}>Ver de todos os anos</button></p>
              {:else if recentes && recentes.total > 0 && recentes.total < contas.total}
                <p class="ritmo"><span class="suave">Provas de {recentes.desde}–{String(recentes.ate).slice(2)}: {recentes.faltam === 0 ? `todas as ${recentes.total} feitas` : `faltam ${recentes.faltam} de ${recentes.total}`}.</span>
                  <button class="acao-texto" onclick={() => (soRecentes = true)}>Só essas</button></p>
              {/if}
              {#if maisCobrados.length}
                <div class="cobrados">
                  <h3 class="rotulo" title="Em quantas das provas antigas o tópico apareceu">Mais cobrados</h3>
                  {#each maisCobrados as t (t.id)}
                    <button class="cobrado" title={t.titulo} onclick={() => (topico = t.id)}>
                      <span class="nome">{t.titulo}</span>
                      <span class="suave numeros-tab">em {t.provas} de {t.de} provas{t.revisar ? ` · ${t.revisar} para revisar` : ''}</span>
                    </button>
                  {/each}
                </div>
              {/if}
              <div class="acoes-inicio">
                {#if proximaDoEscopo !== null && escopo === 'fora'}
                  <button class="acao-texto" onclick={() => (selecionada = proximaDoEscopo)}>Ver mesmo assim</button>
                {:else if proximaDoEscopo !== null}
                  <button class="acao-forte" onclick={() => (selecionada = proximaDoEscopo)}>
                    {situacao === 'revisar' ? 'Refazer a próxima ✗ ou ?' : `${contas.feitas ? 'Continuar' : 'Começar'} pela mais recente`}
                  </button>
                {:else if contas.revisar && situacao !== 'revisar'}
                  <p class="suave">Todas feitas: falta refazer as que você errou ou ficou em dúvida.</p>
                {:else}
                  <p class="pronto">{situacao === 'revisar' ? 'Nenhuma ✗ ou ? aqui.' : 'Todas feitas e revisadas.'}</p>
                  {#if escopo === 'unidade' && soRecentes}<button class="acao-texto" onclick={() => { soRecentes = false; recentesAutomatico = false }}>Ver de todos os anos</button>
                  {:else if escopo === 'unidade'}<button class="acao-texto" onclick={() => (escopo = 'todas')}>Ver as das outras unidades</button>{/if}
                {/if}
                {#if contas.revisar && situacao !== 'revisar'}
                  <button class={proximaDoEscopo === null ? 'acao-forte' : 'acao-texto'} onclick={refazerRevisar}>Refazer as ✗ e ?</button>
                {/if}
              </div>
              <p class="atalhos suave"><kbd>N</kbd> próxima a fazer · <kbd>F</kbd> <kbd>R</kbd> filtros</p>
            {:else if escopo === 'unidade' && dados.pendentes_classificacao > 0}
              <p class="suave">As questões ainda não têm tópico. Classifique com IA para ver as desta unidade, ou veja todas em <button class="acao-texto" onclick={() => (escopo = 'sem')}>sem tópico</button>.</p>
            {:else}
              <p class="suave">Nenhuma questão de prova antiga aqui.</p>
            {/if}
          </section>
        {/if}
      </div>
    </div>
  </div>
{/if}

<style>
  .vazio { display: grid; gap: 0.4rem; justify-items: start; }
  .provas { flex: 1; min-height: 0; display: flex; flex-direction: column; }
  /* filtro de estudo numa linha: unidade/todas · tópico · situação, e a IA à direita */
  .barra { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1.6rem; margin-bottom: 1.1rem; font-size: 0.92rem; }
  .grupo { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 1rem; }
  /* a situação é outra pergunta (quais questões mostrar): um fio a separa do recorte */
  .situacao { padding-left: 1.6rem; border-left: 1px solid var(--fio); }
  /* opções em texto, como as abas: a escolhida em tinta com um traço embaixo (cinza: o laranja já é da aba de cima) */
  .opcao { background: none; border: 0; padding: 0 0 2px; font: inherit; color: var(--suave); cursor: pointer; border-bottom: 1.5px solid transparent; transition: color var(--transicao), border-color var(--transicao); }
  @media (hover: hover) { .opcao:hover { color: var(--texto); } }
  .opcao.ativa { color: var(--texto); border-bottom-color: color-mix(in srgb, var(--texto) 55%, transparent); }
  .extra { display: inline-flex; align-items: center; gap: 0.2rem; cursor: default; }
  .fechar { display: inline-grid; place-items: center; width: 1.2rem; height: 1.2rem; border: 0; border-radius: 999px; background: none; color: var(--suave); cursor: pointer; }
  .fechar:hover { color: var(--texto); background: color-mix(in srgb, var(--texto) 9%, transparent); }
  .fechar svg, .tirar svg { width: 0.7rem; height: 0.7rem; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; }
  .filtro { width: min(17.5rem, 100%); display: flex; align-items: center; gap: 0.3rem; }
  .filtro > :global(.seletor) { flex: 1; min-width: 0; }
  .ia { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem 0.75rem; margin-left: auto; }
  .acao-ia { display: inline-flex; align-items: baseline; gap: 0.6rem; white-space: nowrap; }
  .numeros-tab, .custo { font-variant-numeric: tabular-nums; }
  .custo { font-size: 0.85rem; }
  .erro { color: var(--err); }
  .alerta { display: flex; flex-wrap: wrap; gap: 0.4rem 0.9rem; align-items: center; margin: 0.6rem 0 1rem; font-size: 0.92rem; text-wrap: pretty; }
  .provas-grade { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(17rem, 0.8fr) minmax(0, 1.5fr); gap: 1.75rem; }
  .coluna { min-height: 0; overflow-y: auto; overflow-x: hidden; padding-right: 0.6rem; }
  .menu { border-left: 1px solid var(--fio); padding-left: 2rem; }
  /* um semestre é uma grade: o tipo da prova numa coluna do tamanho do maior código, os números começando juntos */
  /* uma grade só para o índice inteiro: o tipo da prova numa coluna, os números começando juntos em todos os semestres */
  .indice-grade { display: grid; grid-template-columns: 6.5rem minmax(0, 1fr); align-items: first baseline; gap: 0.35rem 0.9rem; }
  .semestre { display: contents; }
  .semestre h2 { grid-column: 1 / -1; margin: 1rem 0 0.1rem; font-weight: 400; }
  .semestre:first-child h2 { margin-top: 0; }
  .prova { display: contents; }
  .codigo { font-family: var(--fonte-titulo); font-size: 1.05rem; max-width: 6.5rem; text-wrap: balance; overflow-wrap: anywhere; }
  .numeros { display: flex; flex-wrap: wrap; gap: 0.3rem 0.85rem; }
  /* número solto, como em GradeQuestoes: a marca pela cor e pelo traço embaixo; a questão aberta em negrito */
  .questao { min-width: 1.4rem; padding: 0 2px; background: none; border: 0; border-bottom: 2px solid transparent; font: inherit; font-size: 1rem; font-variant-numeric: tabular-nums; text-align: center; color: var(--suave); cursor: pointer; transition: color var(--transicao); }
  @media (hover: hover) { button.questao:hover { color: var(--destaque-texto); } }
  .questao.ok { color: var(--ok); border-bottom-color: var(--ok); }
  .questao.err { color: var(--err); border-bottom: 3px double var(--err); }
  .questao.dub { color: var(--dub-texto); border-bottom: 2px dashed var(--dub); }
  .questao.selecionada { font-weight: 600; }
  .questao.selecionada:not(.ok):not(.err):not(.dub) { color: var(--texto); border-bottom-color: var(--destaque); }
  .questao.resolvida:not(.ok):not(.err):not(.dub) { color: var(--texto); border-bottom: 2px dotted var(--suave); }
  .questao.apagada { color: color-mix(in srgb, var(--suave) 40%, transparent); cursor: default; }
  /* do recorte, mas escondida pela situação ("Só não feitas", "Só ✗ e ?"): a marca continua lá, mais fraca */
  .questao.recolhida { opacity: 0.45; }
  .rodape-lista { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.3rem 1.1rem; margin: 1.5rem 0 0; font-size: 0.85rem; }
  /* a legenda das marcas: os próprios números, pequenos, com o que cada traço quer dizer */
  .legenda { display: flex; flex-wrap: wrap; gap: 0.2rem 0.9rem; margin: 0 0 1rem; font-size: 0.78rem; color: var(--suave); }
  .legenda .questao { display: inline-block; min-width: 0; font-size: 0.82rem; cursor: default; margin-right: 0.15rem; }
  .posicao { margin-right: 0.8rem; color: var(--texto); font-variant-numeric: tabular-nums; }
  .rodape-lista:empty { display: none; }
  /* o começo: o recorte em título, três números e a próxima */
  .inicio { display: grid; gap: 0.9rem; justify-items: start; max-width: 32rem; }
  .quando { margin: -0.7rem 0 0; font-size: 0.9rem; color: var(--suave); }
  .pronto { margin: 0; font-family: var(--fonte-titulo); font-size: 1.1rem; }
  .inicio h2 { margin: 0; font-family: var(--fonte-titulo); font-weight: 500; font-size: 1.6rem; line-height: 1.2; text-wrap: balance; }
  .contas { margin: 0; display: flex; flex-wrap: wrap; gap: 0.3rem 1.4rem; color: var(--suave); }
  .contas strong { font-family: var(--fonte-titulo); font-weight: 500; font-size: 1.35rem; color: var(--texto); font-variant-numeric: tabular-nums; margin-right: 0.2rem; }
  .acoes-inicio { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 1.3rem; }
  .acoes-inicio p { margin: 0; }
  .atalhos { margin: 0.2rem 0 0; font-size: 0.82rem; white-space: nowrap; }
  .ritmo { margin: -0.4rem 0 0; font-size: 0.9rem; font-variant-numeric: tabular-nums; }
  /* os tópicos que mais caem: uma linha cada, o nome cortado e os números à direita */
  .cobrados { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0.3rem 0.9rem; width: min(32rem, 100%); font-size: 0.92rem; }
  .cobrados h3 { grid-column: 1 / -1; margin: 0 0 0.1rem; font-weight: 400; }
  .cobrado { grid-column: 1 / -1; display: grid; grid-template-columns: subgrid; align-items: baseline; padding: 0; border: 0; background: none; font: inherit; color: var(--texto); text-align: left; cursor: pointer; }
  @media (max-width: 640px) {
    .cobrados { grid-template-columns: minmax(0, 1fr); }
    .cobrado { grid-template-columns: minmax(0, 1fr); gap: 0; }
  }
  .cobrado .nome { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; text-decoration: underline transparent; text-underline-offset: 3px; transition: text-decoration-color var(--transicao); }
  @media (hover: hover) { .cobrado:hover .nome { text-decoration-color: var(--destaque); } }
  .tecla { margin-left: 0.4rem; font-size: 0.7rem; padding: 0 0.25rem; color: var(--suave); }
  @media (hover: none), (pointer: coarse) { .tecla { display: none; } }

  kbd { font: inherit; font-size: 0.78rem; padding: 0 0.3rem; margin: 0 0.1rem; border-radius: 4px; background: var(--leve); color: var(--texto); }
  /* os tópicos da questão: uma linha de texto sob o título; editar abre os controles no mesmo lugar */
  .topicos-questao { margin: 0.2rem 0 0.2rem; font-size: 0.85rem; color: var(--suave); }
  .resumo-topicos { margin: 0; text-wrap: pretty; }
  .resumo-topicos .origem { margin-left: 0.4rem; font-size: 0.78rem; }
  .resumo-topicos .acao-texto { margin-left: 0.6rem; }
  .chips { list-style: none; margin: 0 0 0.5rem; padding: 0; display: flex; flex-wrap: wrap; gap: 0.35rem 0.5rem; }
  .chips li { display: inline-flex; align-items: center; gap: 0.25rem; padding: 0.15rem 0.35rem 0.15rem 0.7rem; border-radius: 999px; background: var(--leve); color: var(--texto); }
  .chips li.fora { padding-right: 0.7rem; color: var(--suave); }
  .tirar { display: inline-grid; place-items: center; width: 1.3rem; height: 1.3rem; border: 0; border-radius: 999px; background: none; color: var(--suave); cursor: pointer; }
  .tirar:hover { color: var(--texto); background: color-mix(in srgb, var(--texto) 9%, transparent); }
  .acoes-topicos { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem 1.1rem; }
  .adicionar { width: min(16rem, 100%); }
  .voltar-grade { display: none; margin-bottom: 0.8rem; font-size: 0.92rem; }
  @media (max-width: 900px) {
    .provas-grade { grid-template-columns: 1fr; gap: 1.5rem; }
    .coluna { overflow: visible; padding-right: 0; }
    .menu { border-left: 0; padding-left: 0; order: -1; }
    /* no celular o começo vem antes do índice; com uma questão aberta, só ela (o filtro e o índice voltam no ←) */
    .com-aberta .lista-provas, .com-aberta .barra { display: none; }
    .voltar-grade { display: inline-block; }
    .ia { margin-left: 0; }
    .situacao { padding-left: 0; border-left: 0; }
    .atalhos { display: none; }
  }
  @media (hover: none), (pointer: coarse) {
    .questao { padding: 0.25rem 0.3rem; min-width: 1.9rem; }
    .opcao { padding: 0.55rem 0 0.4rem; }
    .voltar-grade { padding: 0.5rem 0; }
  }
  /* no celular cada prova cabe numa linha: código mais estreito, números mais juntos */
  @media (max-width: 640px) {
    .indice-grade { grid-template-columns: 4.2rem minmax(0, 1fr); column-gap: 0.6rem; }
    .codigo { max-width: 4.2rem; font-size: 0.98rem; }
    .numeros { gap: 0.2rem 0.35rem; }
  }
</style>
