<script lang="ts">
  import { ia } from '../estado/ia.svelte'
  import { montarHash, type Area, type Rota } from '../rotas/rota'

  let { rota, unidade }: { rota: Exclude<Rota, { tela: 'materias' }>; unidade: number | null } = $props()

  const AREAS: [Area, string][] = [
    ['painel', 'Hoje'],
    ['topicos', 'Tópicos'],
    ['listas', 'Praticar'],
    ['documentos', 'Biblioteca'],
  ]
  const ativa = $derived(rota.tela === 'materia' ? rota.area : null)
  const hrefArea = (area: Area) =>
    montarHash({ tela: 'materia', uid: rota.uid, unidade: area === 'painel' && unidade === null ? null : unidade, area })
</script>

<nav class="inferior nao-imprimir" aria-label="Atalhos principais">
  {#each AREAS as [area, nome] (area)}
    {#if unidade === null && area !== 'painel'}
      <span class="item vazia" aria-disabled="true">{nome}</span>
    {:else}
      <a class="item" class:ativa={ativa === area} aria-current={ativa === area ? 'page' : undefined} href={hrefArea(area)}>
        {nome}
      </a>
    {/if}
  {/each}
  <button class="item" class:ativa={ia.aberta} aria-expanded={ia.aberta} onclick={() => (ia.aberta = !ia.aberta)}>
    IA
  </button>
</nav>

<style>
  .inferior { display: none; }

  @media (max-width: 640px) {
    .inferior {
      position: fixed; left: 0; right: 0; bottom: 0; z-index: 35;
      display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
      background: var(--lateral); border-top: 1px solid var(--fio);
      padding: 0 0.25rem env(safe-area-inset-bottom);
    }
    .item {
      display: flex; align-items: center; justify-content: center; min-height: 3.1rem;
      border: 0; border-top: 2px solid transparent; background: none; padding: 0.25rem 0.2rem;
      font: inherit; font-size: 0.85rem; color: var(--suave); text-decoration: none; cursor: pointer;
    }
    .item.ativa { color: var(--texto); font-weight: 600; border-top-color: var(--destaque); }
    .item.vazia { opacity: 0.45; cursor: default; }
  }

  @media print {
    .inferior { display: none !important; }
  }
</style>
