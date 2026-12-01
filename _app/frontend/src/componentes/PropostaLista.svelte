<script lang="ts">
  import type { PropostaLista } from '../api/proposta'
  import { explicarUnidadeLista } from '../confianca'
  import SeloConfianca from './SeloConfianca.svelte'
  import Seletor from './Seletor.svelte'

  let { proposta, unidades, alterar }: {
    proposta: PropostaLista
    unidades: number[]
    alterar: (mudar: (p: PropostaLista) => void) => void
  } = $props()

  const temExistente = $derived(proposta.listas.some((l) => l.existente))
</script>

{#if proposta.avisos.length}
  <ul class="avisos">{#each proposta.avisos as a (a)}<li>⚠ {a}</li>{/each}</ul>
{/if}
{#if proposta.conteudos.length}
  <p class="suave">Conteúdos: {proposta.conteudos.join(' · ')}</p>
{/if}
{#if temExistente}
  <div class="modo">
    Listas que já existem:
    <Seletor rotulo="Listas que já existem" valor={proposta.modo} onmudar={(v) => alterar((p) => (p.modo = v as PropostaLista['modo']))}
      opcoes={[{ valor: 'mesclar', rotulo: 'mesclar (mantém marcações e questões que já existem)' }, { valor: 'substituir', rotulo: 'substituir pelas questões deste arquivo' }]} />
  </div>
{/if}

{#each proposta.listas as item, i (i)}
  <section class="item">
    <!-- código e título vêm do arquivo e podem sair errados (nome do arquivo, primeira linha): corrigem aqui -->
    <h3>
      <input class="titulo" value={item.titulo} aria-label={`Título da lista ${i + 1}`}
        onchange={(e) => { const v = e.currentTarget.value.trim(); if (v) alterar((p) => { p.listas[i].titulo = v }); else e.currentTarget.value = item.titulo }} />
      <span class="suave detalhe">
        <input class="codigo" value={item.codigo} aria-label={`Código da lista ${i + 1}`} size={Math.max(3, Math.min(item.codigo.length, 12))}
          onchange={(e) => { const v = e.currentTarget.value.trim(); if (v) alterar((p) => { p.listas[i].codigo = v }); else e.currentTarget.value = item.codigo }} />
        · {item.questoes.length} questões
      </span>
    </h3>
    {#if item.existente}
      <p class="suave">Já existe: {item.existente.novas.length} novas, {item.existente.mantidas.length} mantidas, {item.existente.ausentes.length} ausentes neste arquivo.</p>
    {/if}
    <div class="linha">
      <div class="campo-unidade">
        <span>Unidade</span>
        <Seletor
          rotulo={`Unidade da lista ${item.codigo}`}
          variante="compacto"
          opcoes={unidades.map((n) => ({ valor: String(n), rotulo: `${n}ª unidade` }))}
          valor={item.unidade.numero === null ? null : String(item.unidade.numero)}
          onmudar={(v) => alterar((p) => { p.listas[i].unidade.numero = Number(v); p.listas[i].unidade.revisar = false })}
        />
      </div>
      <SeloConfianca item={item.unidade} porque={explicarUnidadeLista(item)} />
    </div>
    {#if item.topicos.length}
      <div class="topicos">
        <span class="rotulo">Tópicos ligados</span>
        {#each item.topicos as t, j (t.topico_id)}
          <label class="vinculo">
            <input type="checkbox" checked={t.aceito} onchange={(e) => alterar((p) => Object.assign(p.listas[i].topicos[j], { aceito: e.currentTarget.checked, revisar: false }))} />
            {t.titulo} <SeloConfianca item={t} />
          </label>
        {/each}
      </div>
    {/if}
  </section>
{/each}

<style>
  .avisos { margin: 0 0 0.75rem; padding-left: 1rem; color: var(--suave); }
  .modo { display: grid; gap: 0.25rem; max-width: 30rem; margin-bottom: 0.75rem; }
  .campo-unidade { display: flex; align-items: center; gap: 0.5rem; min-width: 12rem; }
  .item { border-top: 1px solid color-mix(in srgb, var(--borda) 30%, transparent); padding: 0.75rem 0; }
  h3 { margin: 0 0 0.4rem; font-family: var(--fonte-titulo); font-weight: 500; display: flex; align-items: baseline; gap: 0.2rem 0.6rem; flex-wrap: wrap; }
  /* campos que parecem texto: o fio só aparece no hover e no foco, como nos tópicos do programa */
  input { min-width: 0; border: 0; border-bottom: 1px solid transparent; background: transparent; font: inherit; color: inherit; padding: 0; }
  input:hover, input:focus { border-bottom-color: var(--borda); }
  /* do tamanho do texto, para o código ficar ao lado dele (sem field-sizing, ocupa a linha) */
  .titulo { flex: 1 1 16rem; }
  @supports (field-sizing: content) {
    .titulo, .codigo { field-sizing: content; flex: 0 1 auto; min-width: 3ch; max-width: 100%; }
  }
  .detalhe { font-family: var(--fonte-texto); font-size: 0.85rem; font-weight: 400; white-space: nowrap; }
  .codigo { font-variant-numeric: tabular-nums; max-width: 12rem; }
  .linha { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
  .topicos { display: grid; gap: 0.2rem; margin-top: 0.5rem; }
  .vinculo { display: flex; gap: 0.4rem; align-items: center; }
</style>
