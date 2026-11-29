<script lang="ts">
  import { tick } from 'svelte'
  import { requisitar } from '../api/cliente'
  import type { Painel, Sessao, SessaoProgresso } from '../api/tipos'
  import { nomeUnidade } from '../apresentacao'
  import EditorSessao from '../componentes/EditorSessao.svelte'
  import LinhaDoTempo from '../componentes/LinhaDoTempo.svelte'
  import { montarLinhaDoTempo } from '../cronograma'
  import { erro } from '../estado/avisos.svelte'
  import { recarregar } from '../estado/materia.svelte'
  import { montarHash } from './rota'

  let { painel }: { painel: Painel } = $props()

  let editando = $state<Partial<Sessao> | null>(null)
  const unidade = $derived(painel.unidades.find((u) => u.numero === painel.unidade)!)
  const base = $derived(`/api/materias/${painel.materia.uid}/sessoes`)
  const itens = $derived(montarLinhaDoTempo(painel.sessoes, painel.eventos))

  // o estado de cada sessão vem derivado do motor (questões marcadas ou resolvidas), igual à tela Hoje
  let progresso = $state<Record<number, SessaoProgresso>>({})
  $effect(() => {
    void painel
    requisitar<SessaoProgresso[]>('GET', `/api/materias/${painel.materia.uid}/sessoes/progresso?unidade=${unidade.numero}`).then(
      (lista) => (progresso = Object.fromEntries(lista.map((s) => [s.id, s]))),
      () => (progresso = {}),
    )
  })

  async function executar(acao: () => Promise<unknown>) {
    try {
      await acao()
      await recarregar()
    } catch (e) {
      erro(e)
    }
  }

  function salvar({ questao_ids, ...dados }: { codigo: string; data: string | null; foco_md: string; questao_ids: number[] }) {
    const atual = editando
    void executar(async () => {
      let id = atual?.id
      if (id) await requisitar('PATCH', `${base}/${id}`, dados)
      else id = (await requisitar<{ id: number }>('POST', base, { unidade_id: unidade.id, ...dados })).id
      const antes = [...(atual?.questao_ids ?? [])].sort((a, b) => a - b).join()
      if ([...questao_ids].sort((a, b) => a - b).join() !== antes) await requisitar('PUT', `${base}/${id}/questoes`, questao_ids)
      fechar()
    })
  }
  // fechar o editor devolve o foco ao "editar" da sessão (ou ao "+ sessão"): o teclado não volta para o começo
  function fechar() {
    const codigo = editando?.codigo
    editando = null
    void tick().then(() => document.querySelector<HTMLElement>(codigo ? `[aria-label="Editar sessão ${codigo}"]` : '.nova-sessao')?.focus())
  }
  const hrefPraticar = (s: Sessao) => montarHash({ tela: 'materia', uid: painel.materia.uid, unidade: unidade.numero, area: 'listas', sessao: s.id })
</script>

<header class="cabecalho">
  <h1>Plano da {nomeUnidade(unidade.numero)}</h1>
  <button class="acao-texto nova-sessao" onclick={() => (editando = {})}>+ sessão</button>
</header>

<!-- sessão nova: o editor no alto; editar uma existente abre o editor na linha dela (ver LinhaDoTempo) -->
{#if editando && !editando.id}
  <EditorSessao sessao={editando} listas={painel.listas} onsalvar={salvar} oncancelar={fechar} />
{/if}

{#if itens.length === 0}
  <p class="suave">Nada no cronograma ainda.</p>
{:else}
  <LinhaDoTempo
    {itens}
    {progresso}
    onfeito={(s) => void executar(() => requisitar('PATCH', `${base}/${s.id}`, { feito: !s.feito }))}
    oneditar={(s) => (editando = editando?.id === s.id ? null : s)}
    {hrefPraticar}
    editando={editando?.id ?? null}
  >
    {#snippet editor(s: Sessao)}
      <EditorSessao sessao={s} listas={painel.listas} onsalvar={salvar} oncancelar={fechar} />
    {/snippet}
  </LinhaDoTempo>
{/if}

<style>
  .cabecalho { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.4rem 1.2rem; }
  h1 { font-size: 2.2rem; margin: 0 0 0.6rem; }
  @media (max-width: 640px) { h1 { font-size: 1.75rem; } }
</style>
