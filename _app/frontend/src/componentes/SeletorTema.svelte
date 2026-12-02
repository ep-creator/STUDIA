<script lang="ts">
  import { escolherModo, escolherSecreto, tema, TEMAS_SECRETOS, type Modo, type Secreto } from '../estado/tema.svelte'

  // 'rodape': no pé da barra lateral. 'topo': no canto da tela inicial.
  let { posicao = 'rodape' }: { posicao?: 'rodape' | 'topo' } = $props()

  const MODOS: { valor: Modo; rotulo: string }[] = [
    { valor: 'claro', rotulo: 'Claro' }, { valor: 'escuro', rotulo: 'Escuro' }, { valor: 'sistema', rotulo: 'Sistema' },
  ]

  // A bolinha mostra o degradê original, igual em qualquer tema
  const AMOSTRA: Record<Secreto, string> = {
    indigo: 'linear-gradient(160deg, #23284e, #403c6e 35%, #826897 60%, #dca29e 82%, #f4c99e)',
    harbor: 'linear-gradient(160deg, #0f1a30, #253952 35%, #61687b 60%, #b18886 82%, #d9ab9e)',
    'low-tide': 'linear-gradient(160deg, #c9d5c7, #87b1ad 30%, #3d767d 58%, #173d4a 82%, #091a24)',
    plum: 'linear-gradient(160deg, #290e15, #8f302a 30%, #bc866c 52%, #8cbbc3 76%, #d9d3dd)',
    shrine: 'linear-gradient(160deg, #10121e, #2d1827 30%, #7c2d32 58%, #c57b72 82%, #e2d3ce)',
  }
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
          style:background={AMOSTRA[t.valor]}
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
  .secretos { display: flex; gap: 0.5rem; padding: 0 0.5rem; }
  .topo .secretos { justify-content: flex-end; }
  .bolinha {
    width: 1.15rem; height: 1.15rem; padding: 0; border-radius: 50%; cursor: pointer;
    border: 1px solid color-mix(in srgb, var(--texto) 25%, transparent);
  }
  .bolinha:hover { transform: scale(1.12); }
  /* a escolhida ganha um anel na cor do texto, afastado da bolinha */
  .bolinha.ativa { box-shadow: 0 0 0 2px var(--lateral), 0 0 0 3.5px var(--texto); }
  @media (hover: none), (pointer: coarse) {
    .secretos { gap: 0.75rem; }
    .bolinha { width: 1.6rem; height: 1.6rem; }
  }
</style>
