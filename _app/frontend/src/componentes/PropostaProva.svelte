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

  // Prévia de uma linha: as setas de vetor (u⃗) e outros acentos de símbolo saem do PDF como caracteres que a fonte
  // não desenha (viram caixinhas); sem eles, o começo do enunciado continua reconhecível
  const previa = (texto: string) => texto.replace(/[\u20d0-\u20ff\ufffd\ue000-\uf8ff]/g, '').replace(/\s+/g, ' ').trim()
</script>

{#if proposta.avisos.length}
  <ul class="avisos">{#each proposta.avisos as a (a)}<li>⚠ {a}</li>{/each}</ul>
{/if}

<!-- como nas listas: o código em título (corrige no próprio texto) e, ao lado, o semestre e quantas questões -->
<h3>
  <input
    class="codigo"
    aria-label="Código da prova"
    value={proposta.codigo}
    onchange={(e) => { const v = e.currentTarget.value.trim(); if (v) editarCodigo(v); else e.currentTarget.value = proposta.codigo }}
  />
  <span class="detalhe">
    <input
      class="semestre"
      aria-label="Semestre da prova"
      placeholder="semestre"
      size="7"
      value={proposta.semestre ?? ''}
      onchange={(e) => editarSemestre(e.currentTarget.value)}
    />
    {#if !proposta.semestre}<span class="conferir">conferir</span>{/if}
    · {proposta.questoes.length} {proposta.questoes.length === 1 ? 'questão' : 'questões'}
  </span>
</h3>

<ol class="questoes">
  {#each proposta.questoes as q, i (q.rotulo + '-' + i)}
    <li>
      <span class="rotulo">{q.rotulo}</span>
      <span class="enunciado">{previa(q.enunciado_md) || 'sem texto'}</span>
      {#if q.pagina_pdf}<span class="pag">p. {q.pagina_pdf}</span>{/if}
      <button type="button" class="acao-texto remover" aria-label={`Remover questão ${q.rotulo}`} onclick={() => removerQuestao(i)}>remover</button>
    </li>
  {/each}
</ol>

<style>
  .avisos { margin: 0 0 0.75rem; padding-left: 1rem; color: var(--suave); }
  h3 { margin: 0 0 0.6rem; font-family: var(--fonte-titulo); font-weight: 500; display: flex; align-items: baseline; gap: 0.2rem 0.6rem; flex-wrap: wrap; }
  /* campos que parecem texto: o fio só aparece no hover e no foco, como em PropostaLista */
  input { min-width: 0; border: 0; border-bottom: 1px solid transparent; background: transparent; font: inherit; color: inherit; padding: 0; }
  input:hover, input:focus { border-bottom-color: var(--borda); }
  input::placeholder { color: var(--suave); }
  .codigo { flex: 1 1 10rem; }
  @supports (field-sizing: content) {
    .codigo, .semestre { field-sizing: content; flex: 0 1 auto; min-width: 3ch; max-width: 100%; }
  }
  .detalhe { font-family: var(--fonte-texto); font-size: 0.85rem; font-weight: 400; color: var(--suave); white-space: nowrap; }
  .semestre { font-variant-numeric: tabular-nums; color: var(--texto); }
  .conferir { color: var(--dub-texto); }
  .questoes { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.3rem; font-size: 0.92rem; }
  .questoes li { display: grid; grid-template-columns: 1.4rem minmax(0, 1fr) auto auto; gap: 0.75rem; align-items: baseline; }
  .rotulo { font-variant-numeric: tabular-nums; color: var(--suave); text-align: right; }
  .enunciado { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pag { font-size: 0.82rem; color: var(--suave); font-variant-numeric: tabular-nums; }
  /* raro: some em repouso e aparece no hover ou no foco da linha */
  .remover { font-size: 0.85rem; opacity: 0; transition: opacity var(--transicao); }
  li:hover .remover, li:focus-within .remover { opacity: 1; }
  @media (hover: none), (pointer: coarse) { .remover { opacity: 1; } }
</style>
