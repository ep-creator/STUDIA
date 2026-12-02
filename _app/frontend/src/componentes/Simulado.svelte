<script lang="ts">
  // Simulado: uma prova antiga (ou questões de várias, montadas por tópico) feita como a de verdade. Uma questão por vez, o relógio correndo e nenhuma marca à
  // vista; no fim, a correção (o aluno confere a própria resolução e marca ✓ ✗ ?), o tempo e o que refazer.
  // As marcas só vão para a matéria quando a correção é salva.
  import { API_BASE } from '../api/cliente'
  import { codigoQuebravel } from '../apresentacao'
  import { digitando } from '../estado/ajuda.svelte'
  import { marcar, SIMBOLO, type Marca } from '../estado/marcacoes.svelte'

  export type ItemSimulado = { id: number; rotulo: string; codigo: string }

  let { uid, titulo, itens, onsair, onabrir }: {
    uid: string
    titulo: string               // "EE3 26.1" ou "Montado · 8 questões"
    itens: ItemSimulado[]
    onsair: () => void
    onabrir: (questaoId: number) => void   // da correção: abrir a questão no Praticar, com a ajuda da IA
  } = $props()

  type Fase = 'fazendo' | 'corrigindo' | 'feito'
  let fase = $state<Fase>('fazendo')
  let atual = $state(0)
  let inicio = Date.now()
  let agora = $state(Date.now())
  let fim = $state<number | null>(null)
  let marcas = $state<Record<number, Marca>>({})

  $effect(() => {
    if (fase !== 'fazendo') return
    const relogio = setInterval(() => (agora = Date.now()), 1000)
    return () => clearInterval(relogio)
  })

  const questoes = $derived(itens)
  // de uma prova só: os números dela; montado de várias: 1..N, e a origem aparece acima da questão
  const misturado = $derived(new Set(itens.map((x) => x.codigo)).size > 1)
  const nome = (x: ItemSimulado, i: number) => (misturado ? String(i + 1) : x.rotulo)
  const q = $derived(questoes[atual])
  const decorrido = $derived(Math.floor(((fim ?? agora) - inicio) / 1000))
  const tempo = (s: number) => {
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), seg = s % 60
    return h ? `${h}h${String(m).padStart(2, '0')}` : `${m}:${String(seg).padStart(2, '0')}`
  }
  const recorte = (id: number) => `${API_BASE}/api/materias/${encodeURIComponent(uid)}/questoes/${id}/recorte`

  function terminar() {
    fim = Date.now()
    fase = 'corrigindo'
    atual = 0
  }

  const corrigidas = $derived(questoes.filter((x) => marcas[x.id] !== undefined && marcas[x.id] !== null).length)

  async function salvar() {
    await Promise.all(questoes.filter((x) => marcas[x.id]).map((x) => marcar(x.id, marcas[x.id])))
    fase = 'feito'
  }

  const resumo = $derived({
    ok: questoes.filter((x) => marcas[x.id] === 'ok').length,
    err: questoes.filter((x) => marcas[x.id] === 'err').length,
    dub: questoes.filter((x) => marcas[x.id] === 'dub').length,
  })
  const refazer = $derived(questoes.filter((x) => marcas[x.id] === 'err' || marcas[x.id] === 'dub'))

  function tecla(e: KeyboardEvent) {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || digitando(e.target)) return
    if (fase === 'feito') return
    if (e.key === 'ArrowRight' && atual < questoes.length - 1) { e.preventDefault(); atual++ }
    else if (e.key === 'ArrowLeft' && atual > 0) { e.preventDefault(); atual-- }
    else if (fase === 'corrigindo' && ['1', '2', '3', '0'].includes(e.key)) {
      e.preventDefault()
      marcas[q.id] = ({ '1': 'ok', '2': 'err', '3': 'dub', '0': null } as Record<string, Marca>)[e.key]
      if (e.key !== '0' && atual < questoes.length - 1) atual++
    }
  }
</script>

<svelte:window onkeydown={tecla} />

<section class="simulado" aria-label={`Simulado ${titulo}`}>
  <header class="cabeca">
    <div class="titulo">
      <span class="rotulo">Simulado</span>
      <h2>{codigoQuebravel(titulo)}</h2>
    </div>
    <span class="relogio numeros-tab" class:parado={fase !== 'fazendo'} aria-label={`Tempo: ${tempo(decorrido)}`} role="timer">{tempo(decorrido)}</span>
    {#if fase === 'fazendo'}
      <button class="acao-forte" onclick={terminar}>Terminar e corrigir</button>
    {/if}
    <button class="acao-texto" onclick={onsair}>{fase === 'feito' ? 'Voltar às provas' : 'Sair sem salvar'}</button>
  </header>

  {#if fase !== 'feito'}
    <nav class="passos" aria-label="Questões do simulado">
      {#each questoes as x, i (x.id)}
        {@const m = fase === 'corrigindo' ? marcas[x.id] : null}
        <button class="passo {m ?? ''}" class:atual={i === atual} aria-current={i === atual ? 'step' : undefined}
          aria-label={`Questão ${nome(x, i)}${m ? `, ${SIMBOLO[m]}` : ''}`} onclick={() => (atual = i)}>{nome(x, i)}</button>
      {/each}
      <span class="suave dica">{fase === 'fazendo' ? 'Resolva no papel; ← → andam' : 'Confira e marque: 1 ✓ · 2 ✗ · 3 ?'}</span>
    </nav>

    {#key q.id}
      {#if misturado}<p class="origem suave">{q.codigo} · questão {q.rotulo}</p>{/if}
      <figure class="folha">
        <img src={recorte(q.id)} alt={`Questão ${q.rotulo} da ${q.codigo}`} />
      </figure>
    {/key}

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
        <button class="acao-forte" disabled={corrigidas === 0} onclick={() => void salvar()}>Salvar correção ({corrigidas}/{questoes.length})</button>
      {/if}
    </footer>
  {:else}
    <div class="resultado">
      <p class="placar">
        <span class="n ok">{resumo.ok}</span> ✓
        <span class="n err">{resumo.err}</span> ✗
        <span class="n dub">{resumo.dub}</span> ?
        <span class="suave">em {tempo(decorrido)}</span>
      </p>
      {#if refazer.length}
        <h3 class="rotulo">Para refazer</h3>
        <ul class="refazer">
          {#each refazer as x (x.id)}
            <li><button class="acao-texto" onclick={() => onabrir(x.id)}>{x.codigo} #{x.rotulo} {SIMBOLO[marcas[x.id] ?? 'err']}</button></li>
          {/each}
        </ul>
        <p class="suave">Abra cada uma para ver a ajuda da IA e gravar a resolução.</p>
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
  .passos { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.3rem 0.9rem; }
  .passo { min-width: 1.6rem; padding: 0 2px; border: 0; border-bottom: 2px solid transparent; background: none; font: inherit; color: var(--suave); cursor: pointer; font-variant-numeric: tabular-nums; }
  .passo.atual { color: var(--texto); font-weight: 600; border-bottom-color: var(--destaque); }
  .passo.ok { color: var(--ok); border-bottom-color: var(--ok); }
  .passo.err { color: var(--err); border-bottom: 3px double var(--err); }
  .passo.dub { color: var(--dub-texto); border-bottom: 2px dashed var(--dub); }
  .dica { margin-left: auto; font-size: 0.85rem; }
  .origem { margin: 0 0 -0.6rem; font-size: 0.9rem; }
  .folha { margin: 0; padding: 1rem 1.2rem; border-radius: var(--raio); background: #f7f1e6; }
  .folha img { display: block; width: 100%; height: auto; mix-blend-mode: multiply; }
  .pe { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.6rem 1.2rem; }
  .marcar { display: inline-flex; gap: 1.2rem; }
  .marca { border: 0; border-bottom: 1.5px solid transparent; background: none; font: inherit; color: var(--suave); cursor: pointer; padding: 0.2rem 0; }
  .marca.ok.marcada { color: var(--ok); border-bottom-color: var(--ok); font-weight: 500; }
  .marca.err.marcada { color: var(--err); border-bottom-color: var(--err); font-weight: 500; }
  .marca.dub.marcada { color: var(--dub-texto); border-bottom-color: var(--dub); font-weight: 500; }
  .resultado { display: grid; gap: 0.8rem; justify-items: start; }
  .placar { margin: 0; display: flex; align-items: baseline; gap: 0.4rem 0.6rem; font-size: 1.05rem; }
  .placar .n { font-family: var(--fonte-titulo); font-size: 1.8rem; margin-left: 0.6rem; }
  .placar .n:first-child { margin-left: 0; }
  .n.ok { color: var(--ok); } .n.err { color: var(--err); } .n.dub { color: var(--dub-texto); }
  .refazer { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.3rem 1.2rem; }
  .resultado h3 { margin: 0.4rem 0 0; font-weight: 400; }
</style>
