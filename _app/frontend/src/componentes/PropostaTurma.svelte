<script lang="ts">
  import type { PropostaTurma } from '../api/proposta'
  import SeloConfianca from './SeloConfianca.svelte'

  let { proposta, alterar }: { proposta: PropostaTurma; alterar: (mudar: (p: PropostaTurma) => void) => void } = $props()

  const DIAS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo']
  const horario = ([d, i, f]: [number, string, string]) => `${DIAS[d]} ${i}–${f}`
</script>

<dl>
  <dt><label for="turma-professor">Professor</label></dt>
  <dd><input id="turma-professor" value={proposta.professor ?? ''} placeholder="não encontrado"
    onchange={(e) => alterar((p) => { p.professor = e.currentTarget.value.trim() || null })} /></dd>
  <dt><label for="turma-email">E-mail</label></dt>
  <dd><input id="turma-email" type="email" value={proposta.email ?? ''} placeholder="não encontrado"
    onchange={(e) => alterar((p) => { p.email = e.currentTarget.value.trim() || null })} /></dd>
  <dt>Horários</dt>
  <dd>
    {#if proposta.horarios.length}
      {#each proposta.horarios as h, k (k)}
        <span class="horario">{horario(h)}
          <button class="acao-texto" aria-label={`Remover ${horario(h)}`} onclick={() => alterar((p) => { p.horarios.splice(k, 1) })}>×</button></span>
      {/each}
    {:else}não encontrados{/if}
  </dd>
</dl>
{#if proposta.criterios.length}
  <h3>Critérios de correção</h3>
  <ol>
    {#each proposta.criterios as c, k (k)}
      <li>
        <div class="linha-criterio">
          <textarea class="criterio" rows="2" value={c} aria-label={`Critério ${k + 1}`}
            onchange={(e) => { const v = e.currentTarget.value.trim(); if (v) alterar((p) => { p.criterios[k] = v }) }}></textarea>
          <button class="acao-texto" aria-label={`Remover critério ${k + 1}`} onclick={() => alterar((p) => { p.criterios.splice(k, 1) })}>remover</button>
        </div>
      </li>
    {/each}
  </ol>
{/if}
{#if proposta.referencias.length}
  <h3>Bibliografia</h3>
  <ul>
    {#each proposta.referencias as r, k (k)}
      <li>{r.texto} <span class="suave">({r.papel})</span> <SeloConfianca item={r} />
        <button class="acao-texto" aria-label={`Remover ${r.texto}`} onclick={() => alterar((p) => { p.referencias.splice(k, 1) })}>remover</button></li>
    {/each}
  </ul>
{/if}

<style>
  dl { display: grid; grid-template-columns: 7rem 1fr; gap: 0.25rem 0.75rem; align-items: center; }
  dt { color: var(--suave); }
  dd { margin: 0; }
  dd input, .criterio { border: 0; border-bottom: 1px solid transparent; background: transparent; font: inherit; color: inherit; }
  dd input { width: 100%; box-sizing: border-box; }
  ol { padding-left: 1.4rem; }
  ol li { margin-bottom: 0.35rem; }
  .linha-criterio { display: flex; align-items: flex-start; gap: 0.6rem; }
  .criterio { flex: 1; min-width: 0; width: 100%; field-sizing: content; resize: vertical; line-height: 1.4; padding: 0; }
  dd input:hover, dd input:focus, .criterio:hover, .criterio:focus { border-bottom-color: var(--borda); }
  .horario { margin-right: 0.8rem; white-space: nowrap; }
  h3 { margin: 1rem 0 0.3rem; font-family: var(--fonte-titulo); font-weight: 500; }
</style>
