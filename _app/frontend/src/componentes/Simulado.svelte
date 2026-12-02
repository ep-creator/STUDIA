<script lang="ts">
  // Simulado: uma prova antiga (ou questões de várias, montadas por tópico) feita como a de verdade. Uma questão por
  // vez, o relógio correndo e nenhuma marca à vista; no fim, a correção (o aluno confere — com a própria resolução,
  // quando há — e marca ✓ ✗ ?), a nota estimada pelos pontos de cada questão e o que refazer, por tópico.
  // O andamento fica na sessão do navegador: recarregar a página ou voltar não perde o simulado.
  import { API_BASE, requisitar } from '../api/cliente'
  import type { Documento, DocumentoComCorpo, SimuladoSaida } from '../api/tipos'
  import { codigoQuebravel } from '../apresentacao'
  import { digitando } from '../estado/ajuda.svelte'
  import { erro } from '../estado/avisos.svelte'
  import { marcaDe, marcar, SIMBOLO, type Marca } from '../estado/marcacoes.svelte'
  import Markdown from './Markdown.svelte'

  export type ItemSimulado = {
    id: number; rotulo: string; codigo: string; pontos?: number | null; topico?: string | null
    fonte_id?: number | null; pagina?: number | null   // para ver a página inteira quando o recorte sai cortado
  }

  let { uid, titulo, itens, chave, notaAnterior = null, resolucaoDe = () => null, onsair, onabrir, onregistrado }: {
    uid: string
    titulo: string               // "EE3 26.1" ou "Montado · 8 questões"
    itens: ItemSimulado[]
    chave: string                // onde o andamento fica guardado na sessão
    notaAnterior?: number | null // a nota do último simulado desta mesma prova, para comparar
    resolucaoDe?: (questaoId: number) => Documento | null
    onsair: () => void
    onabrir: (questaoId: number) => void   // do resultado: abrir a questão no Praticar (o resultado continua guardado)
    onregistrado?: (s: SimuladoSaida) => void
  } = $props()

  type Fase = 'fazendo' | 'corrigindo' | 'feito'
  type Andamento = { fase: Fase; atual: number; inicio: number; fim: number | null; marcas: Record<number, Marca>; vistas?: number[]; trocadas?: number }
  const guardado = (() => {
    try { return JSON.parse(sessionStorage.getItem(chave) ?? 'null') as Andamento | null } catch { return null }
  })()

  let fase = $state<Fase>(guardado?.fase ?? 'fazendo')
  let atual = $state(guardado?.atual ?? 0)
  let inicio = guardado?.inicio ?? Date.now()
  let agora = $state(Date.now())
  let fim = $state<number | null>(guardado?.fim ?? null)
  let marcas = $state<Record<number, Marca>>(guardado?.marcas ?? {})
  let confirmandoSaida = $state(false)
  let confirmandoFim = $state(false)
  let salvando = $state(false)
  let ampliada = $state(false)
  let vistas = $state<number[]>(guardado?.vistas ?? [0])
  let trocadas = $state(guardado?.trocadas ?? 0)   // marcas que o Praticar já tinha e a correção trocou
  $effect(() => { if (!vistas.includes(atual)) vistas = [...vistas, atual] })
  $effect(() => { void atual; ampliada = false })

  $effect(() => {
    const andamento: Andamento = { fase, atual, inicio, fim, marcas: $state.snapshot(marcas), vistas: $state.snapshot(vistas), trocadas }
    try { sessionStorage.setItem(chave, JSON.stringify(andamento)) } catch { /* sem armazenamento: só não sobrevive a recarregar */ }
  })
  $effect(() => {
    if (fase !== 'fazendo') return
    const relogio = setInterval(() => (agora = Date.now()), 1000)
    return () => clearInterval(relogio)
  })

  const questoes = $derived(itens)
  const q = $derived(questoes[Math.min(atual, questoes.length - 1)])
  // de uma prova só: os números dela; montado de várias: 1..N, e a origem aparece acima da questão
  const misturado = $derived(new Set(itens.map((x) => x.codigo)).size > 1)
  const nome = (x: ItemSimulado, i: number) => (misturado ? String(i + 1) : x.rotulo)
  const decorrido = $derived(Math.floor(((fim ?? agora) - inicio) / 1000))
  const tempo = (s: number) => {
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), seg = s % 60
    return h ? `${h}h${String(m).padStart(2, '0')}` : `${m}:${String(seg).padStart(2, '0')}`
  }
  const pagina = (x: ItemSimulado) => (x.fonte_id ? `${API_BASE}/api/materias/${encodeURIComponent(uid)}/fontes/${x.fonte_id}/pagina/${x.pagina ?? 1}` : null)
  const recorte = (id: number) => `${API_BASE}/api/materias/${encodeURIComponent(uid)}/questoes/${id}/recorte`

  const naoVistas = $derived(questoes.length - new Set(vistas).size)
  function pedirFim() {
    if (naoVistas > 0) confirmandoFim = true
    else terminar()
  }
  function terminar() {
    confirmandoFim = false
    fim = Date.now()
    fase = 'corrigindo'
    atual = 0
  }

  // sair: sem pedir confirmação só se não há nada a perder (menos de um minuto e nenhuma correção)
  function pedirSaida(peloTeclado = false) {
    if (fase === 'feito' || (!peloTeclado && decorrido < 60 && !Object.values(marcas).some(Boolean))) sair()
    else confirmandoSaida = true
  }
  function sair() {
    try { sessionStorage.removeItem(chave) } catch { /* nada guardado */ }
    onsair()
  }

  const corrigidas = $derived(questoes.filter((x) => marcas[x.id]).length)
  const contagem = $derived({
    ok: questoes.filter((x) => marcas[x.id] === 'ok').length,
    err: questoes.filter((x) => marcas[x.id] === 'err').length,
    dub: questoes.filter((x) => marcas[x.id] === 'dub').length,
  })
  // nota estimada: ✓ vale a questão inteira, ? metade, ✗ nada; com os pontos de cada questão quando todas têm
  const nota = $derived.by(() => {
    const comPontos = questoes.every((x) => x.pontos)
    const peso = (x: ItemSimulado) => (comPontos ? x.pontos! : 1)
    const total = questoes.reduce((s, x) => s + peso(x), 0)
    if (!total) return null
    const ganho = questoes.reduce((s, x) => s + peso(x) * (marcas[x.id] === 'ok' ? 1 : marcas[x.id] === 'dub' ? 0.5 : 0), 0)
    return Math.round((100 * ganho) / total) / 10
  })
  const refazerPorTopico = $derived.by(() => {
    const g = new Map<string, ItemSimulado[]>()
    for (const x of questoes) {
      if (marcas[x.id] === 'ok') continue
      const t = x.topico ?? 'Sem tópico'
      g.set(t, [...(g.get(t) ?? []), x])
    }
    return [...g.entries()]
  })

  async function salvar() {
    salvando = true
    try {
      trocadas = questoes.filter((x) => marcas[x.id] && marcaDe(x.id) && marcaDe(x.id) !== marcas[x.id]).length
      await Promise.all(questoes.filter((x) => marcas[x.id]).map((x) => marcar(x.id, marcas[x.id])))
      const registrado = await requisitar<SimuladoSaida>('POST', `/api/materias/${encodeURIComponent(uid)}/provas/simulados`, {
        titulo, duracao_s: decorrido, questao_ids: questoes.map((x) => x.id),
        acertos: contagem.ok, erros: contagem.err, duvidas: contagem.dub, nota,
      })
      fase = 'feito'
      onregistrado?.(registrado)
    } catch (e) {
      erro(e)
    } finally {
      salvando = false
    }
  }

  // a resolução gravada da questão, para conferir na correção
  let verResolucao = $state(false)
  let corpoResolucao = $state<string | null>(null)
  $effect(() => { void q?.id; verResolucao = false; corpoResolucao = null })
  async function abrirResolucao(doc: Documento) {
    verResolucao = !verResolucao
    if (!verResolucao || corpoResolucao !== null) return
    try {
      corpoResolucao = (await requisitar<DocumentoComCorpo>('GET', `/api/materias/${encodeURIComponent(uid)}/documentos/${doc.id}`)).corpo
    } catch (e) {
      erro(e)
    }
  }

  function tecla(e: KeyboardEvent) {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || digitando(e.target)) return
    if (e.key === 'Escape') {
      e.preventDefault()
      if (ampliada) ampliada = false
      else if (confirmandoSaida || confirmandoFim) { confirmandoSaida = false; confirmandoFim = false }
      else pedirSaida(true)
      return
    }
    if (fase !== 'feito' && e.key.toLowerCase() === 'z') { e.preventDefault(); ampliada = !ampliada; return }
    if (fase === 'feito') return
    if (e.key === 'ArrowRight' && atual < questoes.length - 1) { e.preventDefault(); atual++ }
    else if (e.key === 'ArrowLeft' && atual > 0) { e.preventDefault(); atual-- }
    else if (fase === 'corrigindo' && ['1', '2', '3', '0'].includes(e.key)) {
      e.preventDefault()
      marcas[q.id] = ({ '1': 'ok', '2': 'err', '3': 'dub', '0': null } as Record<string, Marca>)[e.key]
      if (e.key !== '0' && atual < questoes.length - 1) atual++
    }
  }
  const virgula = (n: number) => String(n).replace('.', ',')
</script>

<svelte:window onkeydown={tecla} />

<section class="simulado" aria-label={`Simulado ${titulo}`}>
  <header class="cabeca">
    <div class="titulo">
      <span class="rotulo">Simulado</span>
      <h2>{codigoQuebravel(titulo)}</h2>
    </div>
    {#if fase !== 'feito'}
      <span class="relogio numeros-tab" class:parado={fase !== 'fazendo'} aria-label={`Tempo: ${tempo(decorrido)}`} role="timer">{tempo(decorrido)}</span>
    {/if}
    {#if fase === 'fazendo'}
      <button class="acao-forte" onclick={pedirFim}>Terminar e corrigir</button>
    {/if}
    <button class="acao-texto" onclick={() => pedirSaida()}>{fase === 'feito' ? 'Voltar às provas' : 'Sair'}</button>
  </header>

  {#if confirmandoSaida}
    <p class="alerta" role="alert">
      <span>Sair e perder este simulado{fase === 'corrigindo' ? ' e a correção' : ''}?</span>
      <button class="acao-texto perigo" onclick={sair}>Sair sem salvar</button>
      <button class="acao-suave" onclick={() => (confirmandoSaida = false)}>{fase === 'corrigindo' ? 'Continuar a correção' : 'Continuar o simulado'}</button>
    </p>
  {/if}
  {#if confirmandoFim}
    <p class="alerta" role="alert">
      <span>{naoVistas === 1 ? 'Falta 1 questão que você não viu' : `Faltam ${naoVistas} questões que você não viu`}. Terminar mesmo assim?</span>
      <button class="acao-texto" onclick={terminar}>Terminar</button>
      <button class="acao-suave" onclick={() => (confirmandoFim = false)}>Continuar o simulado</button>
    </p>
  {/if}

  {#if fase !== 'feito'}
    <nav class="passos" aria-label="Questões do simulado">
      {#each questoes as x, i (x.id)}
        {@const m = fase === 'corrigindo' ? marcas[x.id] : null}
        <button class="passo {m ?? ''}" class:atual={i === atual} aria-current={i === atual ? 'step' : undefined}
          aria-label={`Questão ${nome(x, i)}${m ? `, ${SIMBOLO[m]}` : ''}`} onclick={() => (atual = i)}>{nome(x, i)}</button>
      {/each}
      <span class="suave dica">{fase === 'fazendo' ? 'Resolva no papel; ← → andam · Z amplia' : 'Confira e marque: 1 ✓ · 2 ✗ · 3 ? (vale metade)'}</span>
    </nav>

    {#key q.id}
      {#if misturado}<p class="origem suave">{q.codigo} · questão {q.rotulo}</p>{/if}
      <figure class="folha" class:ampliada>
        <img src={recorte(q.id)} alt={`Questão ${q.rotulo} da ${q.codigo}`} />
      </figure>
      <p class="ver-mais suave">
        <button class="acao-texto" aria-pressed={ampliada} onclick={() => (ampliada = !ampliada)}>{ampliada ? 'tamanho normal' : 'ampliar'}</button>
        {#if pagina(q)}· <a class="acao-texto" href={pagina(q)} target="_blank" rel="noopener" title="Se o recorte saiu cortado, a página inteira da prova">página inteira ↗</a>{/if}
      </p>
    {/key}

    {#if fase === 'corrigindo'}
      {@const doc = resolucaoDe(q.id)}
      {#if doc}
        <div class="resolucao">
          <button class="acao-texto" aria-expanded={verResolucao} onclick={() => void abrirResolucao(doc)}>
            {verResolucao ? 'Esconder' : 'Ver'} {doc.origem === 'agente' ? 'a resolução da IA' : 'sua resolução'}
          </button>
          {#if verResolucao && corpoResolucao !== null}<div class="texto-resolucao"><Markdown texto={corpoResolucao} /></div>{/if}
        </div>
      {/if}
    {/if}

    <footer class="pe">
      <button class="acao-texto" disabled={atual === 0} onclick={() => atual--}>‹ Anterior</button>
      {#if fase === 'corrigindo'}
        <span class="marcar" role="group" aria-label={`Correção da questão ${nome(q, atual)}`}>
          {#each ['ok', 'err', 'dub'] as const as m (m)}
            <button class="marca {m}" class:marcada={marcas[q.id] === m} aria-pressed={marcas[q.id] === m}
              onclick={() => (marcas[q.id] = marcas[q.id] === m ? null : m)}>{SIMBOLO[m]} {m === 'ok' ? 'Acertei' : m === 'err' ? 'Errei' : 'Dúvida'}</button>
          {/each}
        </span>
      {/if}
      {#if atual < questoes.length - 1}
        <button class="acao-texto" onclick={() => atual++}>Próxima ›</button>
      {:else if fase === 'fazendo'}
        <button class="acao-texto" onclick={terminar}>Terminar ›</button>
      {:else}
        <span class="salvar">
          {#if corrigidas < questoes.length}
            <span class="suave">{questoes.length - corrigidas} sem correção {questoes.length - corrigidas === 1 ? 'conta' : 'contam'} como errada{questoes.length - corrigidas === 1 ? '' : 's'}</span>
          {/if}
          <button class="acao-forte" disabled={corrigidas === 0 || salvando} onclick={() => void salvar()}>Salvar correção ({corrigidas}/{questoes.length})</button>
        </span>
      {/if}
    </footer>
  {:else}
    <div class="resultado">
      <p class="nota">
        {#if nota !== null}<span class="valor numeros-tab">{virgula(nota)}</span><span class="suave">nota estimada · {tempo(decorrido)}{notaAnterior !== null ? ` · antes ${virgula(notaAnterior)}` : ''}</span>{/if}
      </p>
      <p class="placar numeros-tab">
        <span class="ok">{contagem.ok} ✓</span><span class="err">{contagem.err} ✗</span><span class="dub">{contagem.dub} ?</span>
        {#if questoes.length - corrigidas}<span class="suave">{questoes.length - corrigidas} sem correção (contam como erradas)</span>{/if}
      </p>
      {#if trocadas}<p class="suave aviso">{trocadas === 1 ? '1 marca que você tinha no Praticar foi trocada' : `${trocadas} marcas que você tinha no Praticar foram trocadas`} pela correção.</p>{/if}
      {#if refazerPorTopico.length}
        <h3 class="rotulo">Para refazer, por tópico</h3>
        <div class="refazer">
          {#each refazerPorTopico as [topico, lista] (topico)}
            <span class="topico" title={topico}>{topico}</span>
            <span class="questoes">
              {#each lista as x (x.id)}
                <button class="acao-texto" onclick={() => onabrir(x.id)}>{x.codigo} #{x.rotulo} {marcas[x.id] ? SIMBOLO[marcas[x.id]!] : '— sem correção'}</button>
              {/each}
            </span>
          {/each}
        </div>
      {:else}
        <p>Nenhuma para refazer.</p>
      {/if}
    </div>
  {/if}
</section>

<style>
  .simulado { display: grid; gap: 1rem; max-width: 62rem; }
  .cabeca { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.6rem 1.4rem; }
  .titulo { display: grid; gap: 0.1rem; margin-right: auto; }
  .titulo h2 { margin: 0; font-family: var(--fonte-titulo); font-weight: 500; font-size: 1.6rem; }
  .relogio { font-family: var(--fonte-titulo); font-size: 1.6rem; }
  .relogio.parado { color: var(--suave); }
  .alerta { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem 1rem; margin: 0; }
  .perigo:hover { color: var(--err); }
  .passos { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.3rem 0.9rem; }
  .passo { min-width: 1.6rem; padding: 0 2px; border: 0; border-bottom: 2px solid transparent; background: none; font: inherit; color: var(--suave); cursor: pointer; font-variant-numeric: tabular-nums; }
  .passo.atual { color: var(--texto); font-weight: 600; border-bottom-color: var(--destaque); }
  .passo.ok { color: var(--ok); border-bottom-color: var(--ok); }
  .passo.err { color: var(--err); border-bottom: 3px double var(--err); }
  .passo.dub { color: var(--dub-texto); border-bottom: 2px dashed var(--dub); }
  .dica { margin-left: auto; font-size: 0.85rem; }
  .origem { margin: 0 0 -0.6rem; font-size: 0.9rem; }
  .folha { margin: 0; min-height: 10rem; padding: 1rem 1.2rem; border-radius: var(--raio); background: #f7f1e6; }
  .folha img { display: block; width: 100%; height: auto; mix-blend-mode: multiply; }
  /* ampliada: o dobro da largura, rolando dentro da folha */
  .folha.ampliada { overflow-x: auto; }
  .folha.ampliada img { width: 200%; max-width: none; }
  .ver-mais { margin: -0.6rem 0 0; font-size: 0.85rem; display: flex; gap: 0.4rem; align-items: baseline; }
  .aviso { margin: 0; font-size: 0.9rem; }
  .resolucao { display: grid; gap: 0.5rem; }
  .texto-resolucao { max-width: 46rem; padding-left: 1rem; border-left: 1px solid var(--fio); }
  .pe { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.6rem 1.2rem; }
  .marcar { display: inline-flex; gap: 1.2rem; }
  .marca { border: 0; border-bottom: 1.5px solid transparent; background: none; font: inherit; color: var(--suave); cursor: pointer; padding: 0.2rem 0; }
  .marca.ok.marcada { color: var(--ok); border-bottom-color: var(--ok); font-weight: 500; }
  .marca.err.marcada { color: var(--err); border-bottom-color: var(--err); font-weight: 500; }
  .marca.dub.marcada { color: var(--dub-texto); border-bottom-color: var(--dub); font-weight: 500; }
  .salvar { display: inline-flex; align-items: center; gap: 0.9rem; font-size: 0.9rem; }
  .resultado { display: grid; gap: 0.8rem; justify-items: start; }
  .nota { margin: 0; display: flex; align-items: baseline; gap: 0.8rem; }
  .nota .valor { font-family: var(--fonte-titulo); font-size: 3rem; line-height: 1; }
  .placar { margin: 0; display: flex; gap: 1.2rem; font-size: 1.05rem; }
  .placar .ok { color: var(--ok); } .placar .err { color: var(--err); } .placar .dub { color: var(--dub-texto); }
  .resultado h3 { margin: 0.6rem 0 0; font-weight: 400; }
  .refazer { display: grid; grid-template-columns: minmax(0, 16rem) minmax(0, 1fr); gap: 0.4rem 1.2rem; align-items: baseline; }
  .refazer .topico { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .refazer .questoes { display: flex; flex-wrap: wrap; gap: 0.2rem 1.1rem; }
</style>
