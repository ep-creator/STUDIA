<script lang="ts">
  import type { PropostaPrograma, TopicoProposto } from '../api/proposta'
  import SeloConfianca from './SeloConfianca.svelte'

  let { proposta, alterar }: { proposta: PropostaPrograma; alterar: (mudar: (p: PropostaPrograma) => void) => void } = $props()

  // Caminho do tópico dentro da proposta: [unidade, tópico, filho, filho…]
  function noTopico(p: PropostaPrograma, caminho: number[]): TopicoProposto {
    let t = p.unidades[caminho[0]].topicos[caminho[1]]
    for (const k of caminho.slice(2)) t = t.filhos[k]
    return t
  }

  // Lista que contém o tópico do caminho (para remover): a da unidade ou a dos filhos do pai
  function irmaos(p: PropostaPrograma, caminho: number[]): TopicoProposto[] {
    return caminho.length === 2 ? p.unidades[caminho[0]].topicos : noTopico(p, caminho.slice(0, -1)).filhos
  }
</script>

{#snippet arvore(topicos: TopicoProposto[], caminho: number[])}
  <ul>
    {#each topicos as t, k (k)}
      <li class:duvida={t.revisar}>
        <div class="linha-topico">
          <!-- renomear recalcula no motor as seções ligadas ao tópico -->
          <input class="titulo" value={t.titulo} aria-label="Título do tópico"
            onchange={(e) => { const v = e.currentTarget.value.trim(); if (v) alterar((p) => Object.assign(noTopico(p, [...caminho, k]), { titulo: v, revisar: false })) }} />
          {#if t.existente_id}<span class="suave">(já existe)</span>{/if}
          {#if t.revisar}<span class="conferir">conferir</span>{/if}
          <button class="acao-texto" aria-label={`Remover ${t.titulo}`} onclick={() => alterar((p) => { irmaos(p, [...caminho, k]).splice(k, 1) })}>remover</button>
          {#each t.secoes as s, j (s.secao_id)}
            <label class="secao">
              <input
                type="checkbox"
                checked={s.aceito}
                aria-label={`Ligar ${t.titulo} à seção ${s.codigo}`}
                onchange={(e) => alterar((p) => Object.assign(noTopico(p, [...caminho, k]).secoes[j], { aceito: e.currentTarget.checked, revisar: false }))}
              />
              {s.codigo} <SeloConfianca item={s} />
            </label>
          {/each}
        </div>
        {#if t.filhos.length}{@render arvore(t.filhos, [...caminho, k])}{/if}
      </li>
    {/each}
  </ul>
{/snippet}

{#each proposta.unidades as u, i (u.numero)}
  <section>
    <h3>
      <input class="unidade" value={u.titulo} placeholder={`${u.numero}ª unidade`} aria-label={`Título da ${u.numero}ª unidade`}
        onchange={(e) => alterar((p) => { p.unidades[i].titulo = e.currentTarget.value.trim() })} />
      {#if u.existente_id}<span class="suave">· já existe, os tópicos novos entram nela</span>{/if}
    </h3>
    {@render arvore(u.topicos, [i])}
  </section>
{/each}
{#if proposta.unidades.length === 0}
  <p class="suave">Não encontrei unidades neste arquivo. Ele é mesmo o programa? Use "Tipo errado?" acima.</p>
{/if}

<style>
  section { border-top: 1px solid color-mix(in srgb, var(--borda) 30%, transparent); padding: 0.6rem 0; }
  h3 { margin: 0 0 0.3rem; font-family: var(--fonte-titulo); font-weight: 500; display: flex; align-items: baseline; gap: 0.4rem; flex-wrap: wrap; }
  ul { list-style: none; margin: 0; padding-left: 1rem; }
  li { padding: 0.15rem 0; }
  .linha-topico { display: flex; align-items: baseline; gap: 0.4rem; flex-wrap: wrap; }
  li.duvida > .linha-topico .titulo { background: color-mix(in srgb, var(--dub) 30%, transparent); }
  .titulo { flex: 1 1 16rem; width: 100%; min-width: 0; border: 0; border-bottom: 1px solid transparent; background: transparent; font: inherit; color: inherit; }
  .titulo:hover, .titulo:focus { border-bottom-color: var(--borda); }
  .unidade { flex: 1 1 16rem; max-width: 32rem; min-width: 0; border: 0; background: transparent; font: inherit; color: inherit; }
  .conferir { color: var(--dub-texto); font-size: 0.85rem; }
  .secao { display: inline-flex; gap: 0.25rem; align-items: center; font-size: 0.85rem; }
</style>
