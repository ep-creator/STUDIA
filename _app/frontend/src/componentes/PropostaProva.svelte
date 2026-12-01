<script lang="ts">
  import type { PropostaProva } from '../api/proposta'

  let { proposta, alterar }: {
    proposta: PropostaProva
    alterar: (mudar: (p: PropostaProva) => void) => void
  } = $props()

  function editarCodigo(valor: string) {
    const v = valor.trim()
    if (!v) return
    alterar((p) => {
      p.codigo = v
      p.titulo = v
      p.revisar = p.questoes.length === 0 || !p.semestre
    })
  }

  function editarSemestre(valor: string) {
    const v = valor.trim()
    alterar((p) => {
      p.semestre = v || null
      p.revisar = p.questoes.length === 0 || !p.semestre || !p.codigo
    })
  }

  function removerQuestao(indice: number) {
    alterar((p) => {
      p.questoes.splice(indice, 1)
      p.revisar = p.questoes.length === 0 || !p.semestre || !p.codigo
    })
  }
</script>

{#if proposta.avisos.length}
  <ul class="avisos">{#each proposta.avisos as a (a)}<li>⚠ {a}</li>{/each}</ul>
{/if}

<div class="cabecalho-prova">
  <label>
    <span>Código</span>
    <input
      aria-label="Código da prova"
      value={proposta.codigo}
      onchange={(e) => editarCodigo(e.currentTarget.value)}
    />
  </label>
  <label>
    <span>Semestre</span>
    <input
      aria-label="Semestre da prova"
      placeholder="2026.1"
      value={proposta.semestre ?? ''}
      onchange={(e) => editarSemestre(e.currentTarget.value)}
    />
    {#if !proposta.semestre}
      <span class="conferir">conferir</span>
    {/if}
  </label>
</div>

<p class="suave">{proposta.questoes.length} questões extraídas</p>

<ul class="questoes">
  {#each proposta.questoes as q, i (q.rotulo + '-' + i)}
    <li>
      <span class="rotulo">{q.rotulo}.</span>
      <span class="enunciado">{q.enunciado_md || '(sem texto)'}</span>
      {#if q.pagina_pdf}<span class="suave pag">p. {q.pagina_pdf}</span>{/if}
      <button type="button" class="acao-texto" aria-label={`Remover questão ${q.rotulo}`} onclick={() => removerQuestao(i)}>remover</button>
    </li>
  {/each}
</ul>

<style>
  .avisos { margin: 0 0 0.75rem; padding-left: 1rem; color: var(--suave); }
  .cabecalho-prova { display: flex; flex-wrap: wrap; gap: 0.8rem 1.5rem; margin-bottom: 0.8rem; }
  label { display: flex; align-items: baseline; gap: 0.45rem; font-size: 0.92rem; }
  label span { color: var(--suave); }
  input { border: 0; border-bottom: 1px solid var(--fio); background: transparent; font: inherit; color: inherit; padding: 0.1rem 0.2rem; min-width: 7rem; }
  input:focus { border-bottom-color: var(--borda); outline: none; }
  .conferir { font-size: 0.78rem; color: var(--dub-texto); }
  .questoes { list-style: none; margin: 0.5rem 0 0; padding: 0; display: grid; gap: 0.35rem; }
  .questoes li { display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto; gap: 0.5rem; align-items: baseline; padding: 0.3rem 0; border-top: 1px solid var(--fio); font-size: 0.92rem; }
  .rotulo { font-weight: 500; font-variant-numeric: tabular-nums; }
  .enunciado { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pag { font-size: 0.82rem; font-variant-numeric: tabular-nums; }
</style>
