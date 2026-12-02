<script lang="ts">
  // Praticar → Provas antigas. Antes de uma prova a pergunta é "o que eu faço agora?": a tela abre num bloco de
  // começo (quantas questões desta unidade, quantas feitas, quantas para revisar e o botão para a próxima), com o
  // índice das provas ao lado, da mais recente para a mais antiga. O filtro é de estudo (unidade/tópico e situação);
  // "sem tópico" e "fora da ementa" são arrumação e ficam no pé da lista.
  import { untrack } from 'svelte'
  import { requisitar } from '../api/cliente'
  import type {
    ClassificacaoProvasEstado, Documento, EstimativaProvasSaida, Painel, ProvaSaida,
    ProvasSaida, QuestaoProvaSaida, SimuladoSaida,
  } from '../api/tipos'
  import { citaSecao, codigoQuebravel, ordinal } from '../apresentacao'
  import DetalheQuestao from './DetalheQuestao.svelte'
  import Seletor from './Seletor.svelte'
  import Simulado, { type ItemSimulado } from './Simulado.svelte'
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
  // filtro por tipo de prova (EE1, EE2, EE3, 2Ch, Final); o tópico vem dos "mais cobrados"
  let tipo = $state<string | null>(null)
  type SimuladoAberto = { titulo: string; itens: ItemSimulado[]; notaAnterior?: number | null }
  let simulado = $state<SimuladoAberto | null>(null)
  let mostrarSimulado = $state(true)
  let simulados = $state<SimuladoSaida[]>([])
  const chaveItens = () => `studia.simulado.itens.${uid}`
  const chaveAndamento = $derived(`studia.simulado.andamento.${uid}`)

  // pontos da questão no enunciado: "(2,0) Considere…" ou itens "a) (1,0) … b) (1,5)"; se o total vem antes das
  // partes ("(2,5) … (1,0) a) … (1,5) b)"), vale o total
  function pontosDe(texto: string): number | null {
    const v = [...texto.matchAll(/(?:^|\s|[a-z]\)\s*)\((\d{1,2},\d{1,2})\)/g)]
      .map((m) => Number(m[1].replace(',', '.'))).filter((x) => x > 0 && x <= 10)
    if (!v.length) return null
    const resto = v.slice(1).reduce((a, b) => a + b, 0)
    const soma = v.length > 1 && Math.abs(v[0] - resto) < 0.01 ? v[0] : v.reduce((a, b) => a + b, 0)
    return soma <= 10 ? Math.round(soma * 10) / 10 : null
  }
  const topicoDe = (q: QuestaoProvaSaida) => {
    const t = q.topicos.find((x) => x.unidade === unidade) ?? q.topicos[0]
    return t ? curto(legivel(t.titulo)) : q.fora_ementa ? 'Fora da ementa' : 'Sem tópico'
  }
  const itemDe = (p: ProvaSaida, q: QuestaoProvaSaida): ItemSimulado =>
    ({ id: q.id, rotulo: q.rotulo, codigo: p.codigo, pontos: pontosDe(q.enunciado_md ?? ''), topico: topicoDe(q), fonte_id: p.fonte_id, pagina: q.pagina_pdf })
  const daProva = (p: ProvaSaida): SimuladoAberto => ({ titulo: p.codigo, itens: p.questoes.map((q) => itemDe(p, q)) })

  function iniciarSimulado(s: SimuladoAberto) {
    selecionada = null
    s = { ...s, notaAnterior: ultimaNota.get(s.titulo) ?? null }
    try {
      sessionStorage.removeItem(chaveAndamento)   // um simulado novo começa do zero
      sessionStorage.setItem(chaveItens(), JSON.stringify(s))
    } catch { /* sem armazenamento: só não sobrevive a recarregar */ }
    simulado = s
    mostrarSimulado = true
  }
  function fecharSimulado() {
    try { sessionStorage.removeItem(chaveItens()) } catch { /* nada guardado */ }
    simulado = null
    mostrarSimulado = true
  }

  // simulado montado: os tópicos que caem NESTA prova (o programa de cada semestre muda), quantas questões
  let montando = $state(false)
  let painelMontar = $state<HTMLElement>()
  $effect(() => { if (montando) requestAnimationFrame(() => painelMontar?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })) })
  let escolhidos = $state<number[]>([])
  let quantos = $state(8)
  const chaveEscolhidos = () => `studia.simulado.topicos.${uid}.${unidade ?? 0}`
  function abrirMontagem() {
    let lembrados: number[] | null = null
    try { lembrados = JSON.parse(localStorage.getItem(chaveEscolhidos()) ?? 'null') } catch { lembrados = null }
    const existentes = new Set((dados?.topicos ?? []).map((t) => t.id))
    escolhidos = (lembrados ?? topicosDaUnidade.map((t) => t.id)).filter((id) => existentes.has(id))
    montando = true
  }
  function alternarTopico(id: number) {
    escolhidos = escolhidos.includes(id) ? escolhidos.filter((x) => x !== id) : [...escolhidos, id]
    try { localStorage.setItem(chaveEscolhidos(), JSON.stringify(escolhidos)) } catch { /* sem armazenamento: só não lembra */ }
  }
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
    untrack(() => {
      if (simulado) return
      try {
        const guardado = JSON.parse(sessionStorage.getItem(chaveItens()) ?? 'null') as SimuladoAberto | null
        if (guardado?.itens?.length) { simulado = guardado; mostrarSimulado = true }
      } catch { /* nada guardado */ }
    })
    requisitar<SimuladoSaida[]>('GET', `/api/materias/${encodeURIComponent(u)}/provas/simulados`)
      .then((l) => { if (uid === u && Array.isArray(l)) simulados = l }, () => {})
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

  // tipo de cada questão (pelo código da prova): EE1, EE2, EE3, 2Ch, Final
  function tipoDaProva(p: ProvaSaida): string {
    const c = semSemestre(p).toLowerCase()
    const ee = c.match(/^ee(\d)/)
    if (ee) return `EE${ee[1]}`
    if (c.startsWith('2ch')) return '2Ch'
    if (c.startsWith('final')) return 'Final'
    return 'Outras'
  }
  const tipoDe = $derived(new Map((dados?.provas ?? []).flatMap((p) => p.questoes.map((q) => [q.id, tipoDaProva(p)] as const))))
  const TIPOS = ['EE1', 'EE2', 'EE3', '2Ch', 'Final', 'Outras']
  const tiposPresentes = $derived(TIPOS.filter((tp) => (dados?.provas ?? []).some((p) => tipoDaProva(p) === tp)))

  function noEscopo(q: QuestaoProvaSaida): boolean {
    if (tipo !== null && tipoDe.get(q.id) !== tipo) return false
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


  // a prova da unidade já passou? então o título não diz "para a prova"
  const hojeISO = new Date().toLocaleDateString('sv-SE')
  const provaDaUnidade = $derived.by(() => {
    const u = painel.unidades.find((x) => x.numero === unidade)
    if (!u) return null
    const e = painel.eventos.find((ev) => ev.tipo === 'prova' && ev.unidade_id === u.id)
    return e ? { data: e.data, hora_inicio: e.hora_inicio } : u.data_prova ? { data: u.data_prova, hora_inicio: null } : null
  })
  const provaJaFoi = $derived(!!provaDaUnidade && provaDaUnidade.data < hojeISO)

  const contagemFora = $derived((dados?.provas ?? []).reduce((n, p) => n + (tipo !== null && tipoDaProva(p) !== tipo ? 0 : p.questoes.filter((q) => q.fora_ementa).length), 0))
  const contagemSem = $derived((dados?.provas ?? []).reduce((n, p) => n + p.questoes.filter((q) => !q.fora_ementa && q.topicos.length === 0).length, 0))

  const topicosDaUnidade = $derived(painel.topicos)
  // por tópico: quantas questões de prova antiga e quantas marcadas ✗/?
  const porTopico = $derived.by(() => {
    const m = new Map<number, { provas: Set<number>; revisar: number }>()
    for (const p of dados?.provas ?? []) for (const q of p.questoes) for (const t of q.topicos) {
      if (tipo !== null && tipoDaProva(p) !== tipo) continue
      const c = m.get(t.id) ?? { provas: new Set<number>(), revisar: 0 }
      c.provas.add(p.id)
      if (paraRevisar(q.id)) c.revisar++
      m.set(t.id, c)
    }
    return m
  })
  // os que mais caem na unidade: em quantas das provas (do recorte) o tópico apareceu
  const maisCobrados = $derived.by(() => {
    if (escopo !== 'unidade') return []
    const idsUnidade = new Set(topicosDaUnidade.map((t) => t.id))
    const provasCom = new Map<number, Set<number>>()
    const provasDaUnidade = new Set<number>()
    for (const p of dados?.provas ?? []) for (const q of p.questoes) {
      if (tipo !== null && tipoDaProva(p) !== tipo) continue
      for (const t of q.topicos) if (idsUnidade.has(t.id)) {
        provasDaUnidade.add(p.id)
        if (!provasCom.has(t.id)) provasCom.set(t.id, new Set())
        provasCom.get(t.id)!.add(p.id)
      }
    }
    const dominio = new Map<number, { total: number; ok: number; revisar: number }>()
    for (const p of dados?.provas ?? []) for (const q of p.questoes) {
      if (tipo !== null && tipoDaProva(p) !== tipo) continue
      for (const t of q.topicos) if (idsUnidade.has(t.id)) {
        const d = dominio.get(t.id) ?? { total: 0, ok: 0, revisar: 0 }
        d.total++
        if (marcaQ(q.id) === 'ok') d.ok++
        else if (paraRevisar(q.id)) d.revisar++
        dominio.set(t.id, d)
      }
    }
    return topicosDaUnidade
      .map((t) => ({ id: t.id, titulo: legivel(t.titulo), provas: provasCom.get(t.id)?.size ?? 0, de: provasDaUnidade.size,
        ...(dominio.get(t.id) ?? { total: 0, ok: 0, revisar: 0 }) }))
      .filter((t) => t.provas > 0)
      .sort((a, b) => b.provas - a.provas)
  })
  const paraRevisarPorTopico = $derived.by(() => {
    const grupos = new Map<number | null, { titulo: string; questoes: { id: number; rotulo: string; codigo: string; marca: Marca }[] }>()
    for (const q of escopoOrdenado) {
      if (!paraRevisar(q.id)) continue
      const achadaQ = (dados?.provas ?? []).flatMap((p) => p.questoes.map((x) => ({ p, x }))).find((y) => y.x.id === q.id)
      if (!achadaQ) continue
      const t = (topico !== null ? achadaQ.x.topicos.find((tt) => tt.id === topico) : null)
        ?? achadaQ.x.topicos.find((tt) => tt.unidade === unidade) ?? achadaQ.x.topicos[0] ?? null
      const chave = t?.id ?? null
      const g = grupos.get(chave) ?? { titulo: t ? curto(legivel(t.titulo)) : 'Sem tópico', questoes: [] }
      g.questoes.push({ id: q.id, rotulo: achadaQ.x.rotulo, codigo: achadaQ.p.codigo, marca: marcaQ(q.id) })
      grupos.set(chave, g)
    }
    return [...grupos.entries()].map(([id, g]) => ({ id, ...g }))
  })

  // simulado: as provas mais recentes do recorte, começando pela do tipo desta unidade (EE3 na 3ª)
  // a última nota de cada simulado feito (pelo título)
  const ultimaNota = $derived.by(() => {
    const m = new Map<string, number | null>()
    for (const sm of simulados) if (!m.has(sm.titulo)) m.set(sm.titulo, sm.nota)
    return m
  })
  const sugestoesSimulado = $derived.by(() => {
    const preferida = unidade !== null ? `EE${unidade}` : null
    const feitasDe = (p: ProvaSaida) => p.questoes.filter((q) => trabalhada(q.id)).length / Math.max(1, p.questoes.length)
    return [...doEscopo.map((x) => x.prova)]
      .sort((a, b) => Number(ultimaNota.has(a.codigo)) - Number(ultimaNota.has(b.codigo))
        || Number(tipoDaProva(b) === preferida) - Number(tipoDaProva(a) === preferida)
        || feitasDe(a) - feitasDe(b)
        || (b.semestre ?? '').localeCompare(a.semestre ?? ''))
      .slice(0, 3)
  })
  // o histórico desta unidade: simulados com alguma questão dos tópicos dela
  const idsDaUnidade = $derived.by(() => {
    const ids = new Set(topicosDaUnidade.map((t) => t.id))
    return new Set((dados?.provas ?? []).flatMap((p) => p.questoes.filter((q) => q.topicos.some((t) => ids.has(t.id))).map((q) => q.id)))
  })
  const simuladosDaUnidade = $derived(simulados.filter((sm) => sm.questao_ids.some((id) => idsDaUnidade.has(id))))
  const infoQuestao = $derived(new Map((dados?.provas ?? []).flatMap((p) => p.questoes.map((q) => [q.id, { codigo: p.codigo, rotulo: q.rotulo }] as const))))
  let historicoAberto = $state<number | null>(null)
  const duracao = (s: number) => (s < 60 ? `${s} s` : `${Math.round(s / 60)} min`)

  // candidatas do simulado montado: questões na ementa com algum tópico escolhido; primeiro as não feitas e as
  // mais recentes, e uma de cada tópico por vez (para a prova não sair toda de um assunto só)
  const disponiveisPorTopico = $derived.by(() => {
    const m = new Map<number, number>()
    for (const p of dados?.provas ?? []) for (const q of p.questoes) {
      if (q.fora_ementa) continue
      for (const t of q.topicos) m.set(t.id, (m.get(t.id) ?? 0) + 1)
    }
    return m
  })
  const montagem = $derived.by(() => {
    const quer = new Set(escolhidos)
    const cand = (dados?.provas ?? [])
      .flatMap((p) => p.questoes.filter((q) => !q.fora_ementa && q.topicos.some((t) => quer.has(t.id))).map((q) => ({ p, q })))
      .sort((a, b) => Number(trabalhada(a.q.id)) - Number(trabalhada(b.q.id))
        || (b.p.semestre ?? '').localeCompare(a.p.semestre ?? '')
        || ordemTipo(semSemestre(a.p)) - ordemTipo(semSemestre(b.p)))
    const filas = new Map<number, typeof cand>()
    for (const c of cand) {
      const t = c.q.topicos.find((x) => quer.has(x.id))!.id
      if (!filas.has(t)) filas.set(t, [])
      filas.get(t)!.push(c)
    }
    const escolhidas: typeof cand = []
    const usadas = new Set<number>()
    const listas = [...filas.values()]
    while (escolhidas.length < quantos && listas.some((l) => l.length)) {
      for (const l of listas) {
        const c = l.shift()
        if (c && !usadas.has(c.q.id) && escolhidas.length < quantos) { escolhidas.push(c); usadas.add(c.q.id) }
      }
    }
    return { total: cand.length, itens: escolhidas.map(({ p, q }) => itemDe(p, q)) }
  })
  const topicosPorUnidade = $derived.by(() => {
    const g = new Map<number, { id: number; titulo: string; unidade: number }[]>()
    for (const t of dados?.topicos ?? []) {
      if (!g.has(t.unidade)) g.set(t.unidade, [])
      g.get(t.unidade)!.push(t)
    }
    return [...g.entries()].sort((a, b) => a[0] - b[0])
  })

  function revisarQuestao(id: number) {
    situacao = 'revisar'
    selecionada = id
  }

  const semFiltro = $derived(tipo === null && topico === null && situacao === 'todas' && escopo === 'unidade')
  const rotuloEscopo = $derived.by(() => {
    if (escopo === 'sem') return 'Sem tópico'
    if (escopo === 'fora') return 'Fora da ementa'
    const t = topico !== null ? topicosDaUnidade.find((x) => x.id === topico) : null
    const tt = topico !== null ? (dados?.topicos ?? []).find((x) => x.id === topico) : null
    if (t || tt) return curto(legivel((t ?? tt)!.titulo))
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

  // por que uma questão ficou de fora do filtro: o assunto dela (e a unidade, se for outra)
  function porqueFora(q: QuestaoProvaSaida): string {
    if (q.fora_ementa) return 'Fora da ementa'
    if (!q.topicos.length) return 'Sem tópico'
    return q.topicos.map((t) => legivel(t.titulo) + (t.unidade !== unidade ? ` (${t.unidade}ª)` : '')).join(' · ')
  }

  function voltarAoIndice() {
    const era = selecionada
    selecionada = null
    requestAnimationFrame(() => indice?.querySelector<HTMLElement>(`[data-questao="${era}"]`)?.scrollIntoView?.({ block: 'center' }))
  }

  function refazerRevisar() {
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
    if (simulado && mostrarSimulado) return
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
  {#if simulado && mostrarSimulado}
    <Simulado {uid} titulo={simulado.titulo} itens={simulado.itens} chave={chaveAndamento} notaAnterior={simulado.notaAnterior ?? null}
      resolucaoDe={(id) => resolucoesPorQuestao.get(id) ?? null}
      onsair={fecharSimulado}
      onabrir={(id) => { mostrarSimulado = false; situacao = 'revisar'; selecionada = id }}
      onregistrado={(r) => (simulados = [r, ...simulados])} />
  {:else}
  <div class="provas" class:com-aberta={!!achada}>
    <div class="barra">
      <div class="grupo" role="group" aria-label="Provas">
        <button class="opcao" class:ativa={semFiltro} aria-pressed={semFiltro}
          onclick={() => { tipo = null; topico = null; situacao = 'todas'; escopo = 'unidade'; escopoAutomatico = false }}>Todas</button>
        {#each tiposPresentes as tp (tp)}
          <button class="opcao" class:ativa={tipo === tp} aria-pressed={tipo === tp}
            onclick={() => { tipo = tipo === tp ? null : tp; if (escopo !== 'unidade') escopo = 'unidade'; escopoAutomatico = false }}>{tp}</button>
        {/each}
        {#if escopo === 'sem' || escopo === 'fora'}
          <span class="opcao ativa extra">
            {escopo === 'sem' ? 'Sem tópico' : 'Fora da ementa'}
            <button class="fechar" aria-label="Voltar para a unidade" onclick={() => { escopo = 'unidade'; escopoAutomatico = false }}>
              <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 3.5 8.5 8.5M8.5 3.5 3.5 8.5" /></svg>
            </button>
          </span>
        {/if}
        {#if situacao === 'revisar'}
          <span class="opcao ativa extra">
            Revisando ✗ e ?
            <button class="fechar" aria-label="Parar de revisar" onclick={() => (situacao = 'todas')}>
              <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 3.5 8.5 8.5M8.5 3.5 3.5 8.5" /></svg>
            </button>
          </span>
        {/if}
        {#if topico !== null}
          {@const tt = topicosDaUnidade.find((x) => x.id === topico)}
          <span class="opcao ativa extra tópico-ativo" title={tt ? legivel(tt.titulo) : undefined}>
            {tt ? curto(legivel(tt.titulo)) : 'Tópico'}
            <button class="fechar" aria-label="Todos os tópicos" onclick={() => (topico = null)}>
              <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 3.5 8.5 8.5M8.5 3.5 3.5 8.5" /></svg>
            </button>
          </span>
        {/if}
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
              <button class="acao-texto" disabled={estimativa !== null && !estimativa.pode} onclick={() => void iniciarClassificacao(false, false)}>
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
            {:else}Nenhuma questão aqui.{/if}
          </p>
        {:else}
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
                  <button class="codigo" tabindex="-1" title={`${p.codigo} · ${feitas} de ${x.escopo.length} feitas`} aria-label={`Abrir ${p.codigo}`}
                    onclick={() => (selecionada = x.visiveis[0]?.id ?? selecionada)}>{codigoQuebravel(semSemestre(p).replace(/\((\S+)[^)]*\)/, '($1)'))}</button>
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
                        <!-- fora do filtro: apagada, mas abre (e o título diz de que assunto é) -->
                        <button class="questao apagada" data-questao={q.id} tabindex="-1" title={porqueFora(q)}
                          aria-label={`${p.codigo} #${q.rotulo}, fora do filtro: ${porqueFora(q)}`}
                          onclick={() => (selecionada = q.id)}>{q.rotulo}</button>
                      {/if}
                    {/each}
                    <button class="acao-texto fazer-simulado" tabindex="-1" title="Fazer esta prova inteira, com o relógio"
                      aria-label={`Fazer ${p.codigo} como simulado`} onclick={() => iniciarSimulado(daProva(p))}>simulado</button>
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
        {#if simulado && !mostrarSimulado}
          <button class="acao-texto voltar-simulado" onclick={() => { mostrarSimulado = true; selecionada = null }}>← Resultado do simulado {simulado.titulo}</button>
        {/if}
        {#if achada}
          {@const q = achada.questao}
          <button class="acao-texto voltar-grade" onclick={voltarAoIndice}>← Voltar ao início</button>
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
            <h2>{rotuloEscopo}{#if tipo}<span class="suave tipo-titulo"> · {tipo}</span>{/if}</h2>
            {#if contas.total}
              <!-- progresso como no mapa de tópicos: verde o que foi feito, vermelho o que voltou para revisar -->
              <div class="progresso" title={`${contas.feitas} de ${contas.total} questões feitas${contas.revisar ? `, ${contas.revisar} para revisar` : ''}`}>
                <span class="fio-progresso" aria-hidden="true">
                  <span class="feito" style:width={`${(100 * (contas.feitas - contas.revisar)) / contas.total}%`}></span>
                  <span class="erros" style:width={`${(100 * contas.revisar) / contas.total}%`}></span>
                </span>
                <span class="numeros-tab"><strong>{contas.feitas}</strong><span class="suave">/{contas.total}</span></span>
                {#if contas.revisar}<span class="revisar numeros-tab">{contas.revisar} para revisar</span>{/if}
              </div>
              {#if escopo === 'fora'}
                <p class="suave">Assuntos que não estão no programa atual: não devem cair na prova.</p>
              {/if}
              {#if maisCobrados.length}
                <div class="cobrados">
                  <h3 class="rotulo">Mais cobrados</h3>
                  <span class="rotulo cabeca-provas" title={`Em quantas das ${maisCobrados[0].de} provas o tópico caiu`}>provas</span>
                  <span class="rotulo cabeca-voce" title="Suas questões do tópico: verde acertou, vermelho errou ou ficou em dúvida">você</span>
                  {#each maisCobrados as t (t.id)}
                    <button class="cobrado" class:ativo={topico === t.id} aria-pressed={topico === t.id} title={t.titulo}
                      aria-label={`${t.titulo}: em ${t.provas} de ${t.de} provas; você acertou ${t.ok} de ${t.total}`}
                      onclick={() => (topico = topico === t.id ? null : t.id)}>
                      <span class="nome">{t.titulo}</span>
                      <span class="frequencia" aria-hidden="true"><span style:width={`${(100 * t.provas) / t.de}%`}></span></span>
                      <span class="suave numeros-tab">{t.provas}</span>
                      <span class="dominio" title={`${t.ok} certas · ${t.revisar} para revisar · ${t.total - t.ok - t.revisar} a fazer`}>
                        <span class="fio-dominio" aria-hidden="true">
                          <span class="feito" style:width={`${(100 * t.ok) / Math.max(1, t.total)}%`}></span>
                          <span class="erros" style:width={`${(100 * t.revisar) / Math.max(1, t.total)}%`}></span>
                        </span>
                        <span class="suave numeros-tab">{t.ok} ✓</span>
                      </span>
                    </button>
                  {/each}
                </div>
              {/if}
              {#if paraRevisarPorTopico.length}
                <div class="bloco-revisar">
                  <h3 class="rotulo">Para revisar</h3>
                  {#each paraRevisarPorTopico as g (g.id ?? 'sem')}
                    <div class="linha-revisar">
                      <span class="nome-revisar" title={g.titulo}>{g.titulo}</span>
                      <span class="questoes-revisar">
                        {#each g.questoes as x (x.id)}
                          <button class="questao {x.marca ?? ''}" aria-label={`${x.codigo} #${x.rotulo}, ${x.marca === 'err' ? 'erro' : 'dúvida'}`}
                            title={x.codigo} onclick={() => revisarQuestao(x.id)}>{x.codigo.replace(/\s*\(.*?\)/g, '')} #{x.rotulo}</button>
                        {/each}
                      </span>
                    </div>
                  {/each}
                </div>
              {/if}
              {#if sugestoesSimulado.length}
                <div class="bloco-simulado">
                  <h3 class="rotulo" title="Uma prova inteira, uma questão por vez, com o relógio; a correção é no fim">Simulado</h3>
                  <span class="provas-simulado">
                    {#each sugestoesSimulado as pr (pr.id)}
                      <button class="acao-suave" onclick={() => iniciarSimulado(daProva(pr))}>{pr.codigo} <span class="suave">· {pr.questoes.length}{ultimaNota.has(pr.codigo) ? ` · feito, ${String(ultimaNota.get(pr.codigo) ?? '–').replace('.', ',')}` : ''}</span></button>
                    {/each}
                    <button class="acao-texto" aria-expanded={montando} onclick={() => (montando ? (montando = false) : abrirMontagem())}>
                      {montando ? 'fechar' : 'Montar com tópicos…'}
                    </button>
                  </span>
                  {#if simuladosDaUnidade.length}
                    <ul class="feitos" aria-label="Simulados feitos">
                      {#each simuladosDaUnidade.slice(0, 4) as sm (sm.id)}
                        <li>
                          <button class="linha-feito" aria-expanded={historicoAberto === sm.id}
                            onclick={() => (historicoAberto = historicoAberto === sm.id ? null : sm.id)}>
                            <span class="suave numeros-tab">{sm.feito_em.slice(8, 10)}/{sm.feito_em.slice(5, 7)}</span>
                            <span class="nome">{sm.titulo}</span>
                            <span class="numeros-tab">{sm.nota !== null ? String(sm.nota).replace('.', ',') : '–'}</span>
                            <span class="suave numeros-tab">{sm.acertos} ✓ de {sm.questoes} · {duracao(sm.duracao_s)}</span>
                          </button>
                          {#if historicoAberto === sm.id}
                            <span class="questoes-feito">
                              {#each sm.questao_ids as id (id)}
                                {@const info = infoQuestao.get(id)}
                                {@const m = marcaQ(id)}
                                {#if info}
                                  <button class="questao {m ?? ''}" aria-label={`${info.codigo} #${info.rotulo}${m ? `, ${NOME_MARCA[m]}` : ''}`}
                                    onclick={() => { situacao = 'todas'; selecionada = id }}>{info.codigo.replace(/\s*\(.*?\)/g, '')} #{info.rotulo}</button>
                                {/if}
                              {/each}
                            </span>
                          {/if}
                        </li>
                      {/each}
                    </ul>
                  {/if}
                  {#if montando}
                    <div class="montar" role="group" aria-label="Montar simulado com tópicos" bind:this={painelMontar}>
                      <p class="suave">Marque o que cai na sua prova (o programa muda de um semestre para outro). O número é quantas questões há do tópico.</p>
                      {#each topicosPorUnidade as [u, lista] (u)}
                        <fieldset class="unidade-topicos">
                          <legend class="rotulo">{u}ª unidade</legend>
                          {#each lista as tp (tp.id)}
                            <label class="topico-escolha">
                              <input type="checkbox" checked={escolhidos.includes(tp.id)} onchange={() => alternarTopico(tp.id)} />
                              <span class="nome" title={legivel(tp.titulo)}>{legivel(tp.titulo)}</span>
                              <span class="suave numeros-tab">{disponiveisPorTopico.get(tp.id) ?? 0}</span>
                            </label>
                          {/each}
                        </fieldset>
                      {/each}
                      <div class="montar-fim">
                        <span class="grupo" role="group" aria-label="Quantas questões">
                          {#each [5, 8, 10, 15] as n (n)}
                            <button class="opcao" class:ativa={quantos === n} aria-pressed={quantos === n} onclick={() => (quantos = n)}>{n}</button>
                          {/each}
                          <span class="suave">questões</span>
                        </span>
                        <button class="acao-forte" disabled={!montagem.itens.length}
                          onclick={() => { iniciarSimulado({ titulo: `Montado · ${montagem.itens.length} questões`, itens: montagem.itens }); montando = false }}>
                          Começar com {montagem.itens.length}
                        </button>
                        <span class="suave numeros-tab">de {montagem.total} {montagem.total === 1 ? 'disponível' : 'disponíveis'}</span>
                      </div>
                    </div>
                  {/if}
                </div>
              {/if}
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
{/if}

<style>
  .vazio { display: grid; gap: 0.4rem; justify-items: start; }
  .provas { flex: 1; min-height: 0; display: flex; flex-direction: column; }
  /* filtro de estudo numa linha: unidade/todas · tópico · situação, e a IA à direita */
  .barra { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1.6rem; margin-bottom: 1.1rem; font-size: 0.92rem; }
  .grupo { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 1rem; }
  /* opções em texto, como as abas: a escolhida em tinta com um traço embaixo (cinza: o laranja já é da aba de cima) */
  .opcao { background: none; border: 0; padding: 0 0 2px; font: inherit; color: var(--suave); cursor: pointer; border-bottom: 1.5px solid transparent; transition: color var(--transicao), border-color var(--transicao); }
  @media (hover: hover) { .opcao:hover { color: var(--texto); } }
  .opcao.ativa { color: var(--texto); border-bottom-color: color-mix(in srgb, var(--texto) 55%, transparent); }
  .extra { display: inline-flex; align-items: center; gap: 0.2rem; cursor: default; }
  .fechar { display: inline-grid; place-items: center; width: 1.2rem; height: 1.2rem; border: 0; border-radius: 999px; background: none; color: var(--suave); cursor: pointer; }
  .fechar:hover { color: var(--texto); background: color-mix(in srgb, var(--texto) 9%, transparent); }
  .fechar svg, .tirar svg { width: 0.7rem; height: 0.7rem; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; }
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
  .codigo { padding: 0; border: 0; background: none; color: inherit; text-align: left; cursor: pointer; font-family: var(--fonte-titulo); font-size: 1.05rem; max-width: 6.5rem; text-wrap: balance; overflow-wrap: anywhere; }
  .numeros { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.3rem 0.85rem; }
  /* simulado da prova: aparece só ao passar o mouse na linha (ou no foco) */
  .fazer-simulado { font-size: 0.8rem; opacity: 0; transition: opacity var(--transicao); }
  .prova:hover .fazer-simulado, .fazer-simulado:focus-visible { opacity: 1; }
  @media (hover: none), (pointer: coarse) { .fazer-simulado { opacity: 1; } }
  /* número solto, como em GradeQuestoes: a marca pela cor e pelo traço embaixo; a questão aberta em negrito */
  .questao { min-width: 1.4rem; padding: 0 2px; background: none; border: 0; border-bottom: 2px solid transparent; font: inherit; font-size: 1rem; font-variant-numeric: tabular-nums; text-align: center; color: var(--suave); cursor: pointer; transition: color var(--transicao); }
  @media (hover: hover) { button.questao:hover { color: var(--destaque-texto); } }
  .questao.ok { color: var(--ok); border-bottom-color: var(--ok); }
  .questao.err { color: var(--err); border-bottom: 3px double var(--err); }
  .questao.dub { color: var(--dub-texto); border-bottom: 2px dashed var(--dub); }
  .questao.selecionada { font-weight: 600; }
  .questao.selecionada:not(.ok):not(.err):not(.dub) { color: var(--texto); border-bottom-color: var(--destaque); }
  .questao.resolvida:not(.ok):not(.err):not(.dub) { color: var(--texto); border-bottom: 2px dotted var(--suave); }
  .questao.apagada { color: color-mix(in srgb, var(--suave) 40%, transparent); }
  /* do recorte, mas escondida pela situação ("Só não feitas", "Só ✗ e ?"): a marca continua lá, mais fraca */
  .questao.recolhida { opacity: 0.45; }
  .rodape-lista { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.3rem 1.1rem; margin: 1.5rem 0 0; font-size: 0.85rem; }
  .posicao { margin-right: 0.8rem; color: var(--texto); font-variant-numeric: tabular-nums; }
  .rodape-lista:empty { display: none; }
  /* o começo: o recorte em título, três números e a próxima */
  .inicio { display: grid; gap: 0.9rem; justify-items: start; max-width: 46rem; }
  .pronto { margin: 0; font-family: var(--fonte-titulo); font-size: 1.1rem; }
  .tipo-titulo { font-family: var(--fonte-texto); font-size: 1rem; }
  .inicio h2 { margin: 0; font-family: var(--fonte-titulo); font-weight: 500; font-size: 1.6rem; line-height: 1.2; text-wrap: balance; }
  .progresso { display: flex; align-items: center; gap: 0.8rem; margin-top: -0.3rem; }
  .fio-progresso { width: 9rem; height: 3px; display: flex; background: var(--fio); border-radius: 2px; overflow: hidden; }
  .fio-progresso .feito { background: var(--ok); }
  .fio-progresso .erros { background: var(--err); }
  .progresso strong { font-family: var(--fonte-titulo); font-weight: 500; font-size: 1.25rem; }
  .revisar { font-size: 0.9rem; color: var(--err); }
  /* os tópicos que mais caem: uma linha cada, o nome cortado e os números à direita */
  /* tópico · barra de frequência · em quantas provas: uma linha cada, sem frase */
  .cobrados { display: grid; grid-template-columns: minmax(0, 1fr) 4rem 1.6rem 6rem; align-items: center; gap: 0.35rem 0.8rem; width: min(42rem, 100%); font-size: 0.95rem; }
  .cobrados h3 { grid-column: 1 / 2; margin: 0 0 0.1rem; font-weight: 400; }
  .cabeca-provas { grid-column: 2 / 4; }
  .cabeca-voce { grid-column: 4; }
  .dominio { display: flex; align-items: center; gap: 0.5rem; }
  .fio-dominio { flex: 1; height: 3px; display: flex; background: var(--fio); border-radius: 2px; overflow: hidden; }
  .fio-dominio .feito { background: var(--ok); }
  .fio-dominio .erros { background: var(--err); }
  .bloco-revisar { display: grid; gap: 0.35rem; width: min(42rem, 100%); }
  .bloco-revisar h3, .bloco-simulado h3 { margin: 0 0 0.1rem; font-weight: 400; }
  .linha-revisar { display: grid; grid-template-columns: minmax(0, 13rem) minmax(0, 1fr); gap: 0.9rem; align-items: baseline; font-size: 0.92rem; }
  .nome-revisar { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .questoes-revisar { display: flex; flex-wrap: wrap; gap: 0.2rem 0.9rem; }
  .questoes-revisar .questao { min-width: 0; font-size: 0.92rem; }
  .bloco-simulado { display: grid; gap: 0.4rem; }
  .feitos { list-style: none; margin: 0.2rem 0 0; padding: 0; display: grid; gap: 0.25rem; font-size: 0.9rem; width: min(34rem, 100%); }
  .linha-feito { display: grid; grid-template-columns: 2.6rem minmax(0, 1fr) 2rem 8rem; gap: 1rem; align-items: baseline; width: 100%; padding: 0; border: 0; background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; }
  .linha-feito .nome { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  @media (hover: hover) { .linha-feito:hover .nome { text-decoration: underline; text-decoration-color: var(--destaque); text-underline-offset: 3px; } }
  .questoes-feito { display: flex; flex-wrap: wrap; gap: 0.2rem 1rem; margin: 0.1rem 0 0.4rem 3.6rem; }
  .questoes-feito .questao { min-width: 0; font-size: 0.9rem; }
  .provas-simulado { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 0.9rem; }
  .montar { display: grid; gap: 0.7rem; width: min(46rem, 100%); padding-top: 0.4rem; }
  .montar > p { margin: 0; font-size: 0.9rem; }
  .unidade-topicos { margin: 0; padding: 0; border: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); gap: 0.25rem 1.4rem; }
  .unidade-topicos legend { padding: 0; margin-bottom: 0.25rem; }
  .topico-escolha { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 0.5rem; font-size: 0.92rem; cursor: pointer; }
  .topico-escolha input { accent-color: var(--destaque); margin: 0; }
  .topico-escolha .nome { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; }
  .montar-fim { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1.4rem; }
  .cabeca-provas { text-align: right; }
  .frequencia { display: block; height: 3px; border-radius: 2px; background: var(--fio); overflow: hidden; }
  .frequencia span { display: block; height: 100%; background: color-mix(in srgb, var(--texto) 55%, transparent); }
  .cobrado.ativo .frequencia span { background: var(--destaque); }
  .cobrado .numeros-tab { text-align: right; }
  .cobrado { grid-column: 1 / -1; display: grid; grid-template-columns: subgrid; align-items: center; padding: 0; border: 0; background: none; font: inherit; color: var(--texto); text-align: left; cursor: pointer; }
  @media (max-width: 640px) {
    .cobrados { grid-template-columns: minmax(0, 1fr) 3rem 1.4rem 4.5rem; column-gap: 0.6rem; }
  }
  .cobrado.ativo .nome { text-decoration-color: var(--destaque); font-weight: 500; }
  .cobrado .nome { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; text-decoration: underline transparent; text-underline-offset: 3px; transition: text-decoration-color var(--transicao); }
  @media (hover: hover) { .cobrado:hover .nome { text-decoration-color: var(--destaque); } }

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
  .voltar-simulado { display: block; margin-bottom: 0.6rem; font-size: 0.92rem; color: var(--destaque-texto); }
  .voltar-grade { display: inline-block; margin-bottom: 0.8rem; font-size: 0.92rem; }
  @media (max-width: 900px) {
    .provas-grade { grid-template-columns: 1fr; gap: 1.5rem; }
    .coluna { overflow: visible; padding-right: 0; }
    .menu { border-left: 0; padding-left: 0; order: -1; }
    /* no celular o começo vem antes do índice; com uma questão aberta, só ela (o filtro e o índice voltam no ←) */
    .com-aberta .lista-provas, .com-aberta .barra { display: none; }
    .voltar-grade { display: inline-block; }
    .ia { margin-left: 0; }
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
