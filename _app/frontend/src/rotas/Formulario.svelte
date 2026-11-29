<script lang="ts">
  import { requisitar } from '../api/cliente'
  import type { Formula, Painel } from '../api/tipos'
  import { nomeUnidade } from '../apresentacao'
  import CartaoFormula from '../componentes/CartaoFormula.svelte'
  import EditorFormula from '../componentes/EditorFormula.svelte'
  import { agruparFormulas } from '../cronograma'
  import { erro } from '../estado/avisos.svelte'
  import { recarregar } from '../estado/materia.svelte'
  import { pedido } from '../estado/pedido.svelte'
  import { tick } from 'svelte'

  let { painel }: { painel: Painel } = $props()

  let editando = $state<Partial<Formula> | null>(null)
  const unidade = $derived(painel.unidades.find((u) => u.numero === painel.unidade)!)
  const base = $derived(`/api/materias/${painel.materia.uid}/formulas`)
  const grupos = $derived(agruparFormulas(painel.formulas, painel.topicos, painel.vinculos.topicos))

  // vindo de Hoje ("1 fórmula da 15.8"): a folha rola até as fórmulas da sessão e as marca com o traço de destaque
  let destaque = $state<number[]>([])
  $effect(() => {
    const ids = pedido.formulas
    if (!ids) return
    pedido.formulas = null
    destaque = ids
    void tick().then(() => document.getElementById(`formula-${ids[0]}`)?.scrollIntoView?.({ block: 'center' }))
  })

  async function executar(acao: () => Promise<unknown>) {
    try {
      await acao()
      await recarregar()
    } catch (e) {
      erro(e)
    }
  }

  function salvar(dados: { titulo: string; corpo_tex: string; notas_md: string }) {
    const atual = editando
    void executar(async () => {
      if (atual?.id) await requisitar('PATCH', `${base}/${atual.id}`, dados)
      else await requisitar('POST', base, { unidade_id: unidade.id, ...dados })
      editando = null
    })
  }

  function apagar(f: Formula) {
    if (confirm(`Apagar a fórmula "${f.titulo}"? (dá para desfazer)`)) void executar(() => requisitar('DELETE', `${base}/${f.id}`))
  }
</script>

<header class="cabecalho">
  <h1>Folha de fórmulas · {nomeUnidade(unidade.numero)}</h1>
  <div class="nao-imprimir">
    <button class="acao-texto" onclick={() => (editando = {})}>+ fórmula</button>
    <button class="acao-texto" onclick={() => window.print()} disabled={painel.formulas.length === 0}>folha para imprimir</button>
  </div>
</header>

{#if editando}
  {#key editando}
    <EditorFormula formula={editando} onsalvar={salvar} oncancelar={() => (editando = null)} />
  {/key}
{/if}

{#if grupos.length === 0}
  <p class="suave">Nenhuma fórmula ainda.</p>
{/if}
{#each grupos as [topico, formulas] (topico)}
  <section class="grupo">
    {#if grupos.length > 1 || topico !== 'Sem tópico'}<h2>{topico}</h2>{/if}
    {#each formulas as f (f.id)}
      <div id={`formula-${f.id}`} class:destacada={destaque.includes(f.id)}>
        <CartaoFormula formula={f} oneditar={() => (editando = f)} onapagar={() => apagar(f)} />
      </div>
    {/each}
  </section>
{/each}

<style>
  .cabecalho { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.4rem 1.2rem; }
  .cabecalho div { display: flex; flex-wrap: wrap; gap: 1.1rem; }
  h1 { font-size: 2.2rem; margin: 0 0 0.6rem; }
  h2 { font-size: 1.15rem; margin: 1.2rem 0 0.4rem; }
  .grupo { margin-top: 1.25rem; }
  .destacada { border-left: 2px solid var(--destaque); padding-left: 0.8rem; margin-left: -0.9rem; }
  @media (max-width: 640px) { h1 { font-size: 1.75rem; } }
  @media print {
    .grupo { columns: 2; column-gap: 2rem; }
  }
</style>
