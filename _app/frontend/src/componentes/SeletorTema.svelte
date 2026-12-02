<script lang="ts">
  import { escolherModo, escolherSecreto, tema, TEMAS_SECRETOS, type Modo } from '../estado/tema.svelte'

  // 'rodape': no pé da barra lateral. 'topo': no canto da tela inicial.
  let { posicao = 'rodape' }: { posicao?: 'rodape' | 'topo' } = $props()

  const MODOS: { valor: Modo; rotulo: string }[] = [
    { valor: 'claro', rotulo: 'Claro' }, { valor: 'escuro', rotulo: 'Escuro' }, { valor: 'sistema', rotulo: 'Sistema' },
  ]
</script>

<div class="seletor {posicao}">
  <div class="tema" role="group" aria-label="Tema">
    {#each MODOS as m (m.valor)}
      {@const ativa = !tema.secreto && tema.modo === m.valor}
      <button class="acao-texto" class:ativa aria-pressed={ativa} onclick={() => escolherModo(m.valor)}>
        {m.rotulo}
      </button>
    {/each}
  </div>
  {#if tema.desbloqueado}
    <div class="secretos" role="group" aria-label="Temas secretos">
      {#each TEMAS_SECRETOS as t (t.valor)}
        <button
          class="bolinha"
          class:ativa={tema.secreto === t.valor}
          style:background={t.amostra}
          aria-label={t.nome}
          title={t.nome}
          aria-pressed={tema.secreto === t.valor}
          onclick={() => escolherSecreto(t.valor)}
        ></button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .seletor { display: grid; gap: 0.55rem; }
  .tema { display: flex; gap: 0.9rem; font-size: 0.85rem; padding: 0 0.5rem; }
  .tema .ativa { color: var(--texto); border-bottom: 1.5px solid var(--destaque); }
  /* vinte bolinhas em grade: 5 por linha na barra lateral, 10 no canto da tela inicial */
  .secretos { display: grid; grid-template-columns: repeat(5, max-content); gap: 0.45rem; padding: 0 0.5rem; }
  .topo .secretos { grid-template-columns: repeat(10, max-content); justify-content: end; }
  .bolinha {
    width: 1.05rem; height: 1.05rem; padding: 0; border-radius: 50%; cursor: pointer;
    border: 1px solid color-mix(in srgb, var(--texto) 25%, transparent);
  }
  .bolinha:hover { transform: scale(1.12); }
  /* a escolhida ganha um anel na cor do texto, afastado da bolinha */
  .bolinha.ativa { box-shadow: 0 0 0 2px var(--lateral), 0 0 0 3.5px var(--texto); }
  @media (hover: none), (pointer: coarse) {
    .secretos { gap: 0.6rem; }
    .topo .secretos { grid-template-columns: repeat(5, max-content); }
    .bolinha { width: 1.5rem; height: 1.5rem; }
  }
</style>
