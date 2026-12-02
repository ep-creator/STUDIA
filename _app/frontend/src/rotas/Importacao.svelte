<script lang="ts">
  import { requisitar } from '../api/cliente'
  import { type PropostaCalendario, type PropostaLista, type PropostaLivro, type PropostaOutro,
    type PropostaPrograma, type PropostaProva, type PropostaTurma, NOME_TIPO, propostaVazia } from '../api/proposta'
  import type { ImportacaoSaida, Painel, ResumoImportacao } from '../api/tipos'
  import FilaImportacao from '../componentes/FilaImportacao.svelte'
  import PropostaCalendarioView from '../componentes/PropostaCalendario.svelte'
  import PropostaListaView from '../componentes/PropostaLista.svelte'
  import PropostaLivroView from '../componentes/PropostaLivro.svelte'
  import PropostaProgramaView from '../componentes/PropostaPrograma.svelte'
  import PropostaProvaView from '../componentes/PropostaProva.svelte'
  import PropostaTurmaView from '../componentes/PropostaTurma.svelte'
  import CabecalhoProposta from '../componentes/CabecalhoProposta.svelte'
  import LerComIA from '../componentes/LerComIA.svelte'
  import { avisar, erro } from '../estado/avisos.svelte'
  import { desfazer } from '../estado/desfazer'
  import { recarregar } from '../estado/materia.svelte'
  import { EdicaoProposta } from '../estado/revisao'

  let { painel }: { painel: Painel } = $props()

  const uid = $derived(painel.materia.uid)
  const base = $derived(`/api/materias/${uid}/importacoes`)
  let selecionada = $state<number | null>(null)
  let imp = $state<ImportacaoSaida | null>(null)
  let versao = $state(0)
  let indexando = $state(false)

  // Opções de unidade para as listas: as que existem e mais uma (a lista pode abrir uma unidade nova)
  const unidades = $derived.by(() => {
    const ns = painel.unidades.map((u) => u.numero)
    const maior = Math.max(0, ...ns)
    return [...new Set([...ns, maior + 1])].sort((a, b) => a - b)
  })

  let edicao: EdicaoProposta<Record<string, unknown>> | null = null

  function abrir(r: ImportacaoSaida) {
    imp = r
    const id = r.id
    // Edições em fila: a tela muda na hora e cada PUT leva todas as mudanças feitas até ali
    edicao = new EdicaoProposta(r.proposta, async (proposta) => {
      const salvo = await requisitar<ImportacaoSaida>('PUT', `${base}/${id}`, proposta)
      if (imp?.id === id) imp = { ...salvo, proposta: edicao!.proposta }   // mantém o que já foi editado depois
      versao++
      return salvo
    }, (e) => {
      erro(e)
      requisitar<ImportacaoSaida>('GET', `${base}/${id}`).then((atual) => { if (selecionada === id) abrir(atual) }, erro)
    }, (salvo) => {
      // fila vazia: a proposta do motor já vem recalculada (ex.: seções de um tópico renomeado)
      if (imp?.id === id) abrir(salvo as ImportacaoSaida)
    })
  }

  $effect(() => {
    const id = selecionada
    imp = null
    edicao = null
    if (id === null) return
    requisitar<ImportacaoSaida>('GET', `${base}/${id}`).then((r) => { if (selecionada === id) abrir(r) }, erro)
  })

  /** Edita a proposta (o motor guarda as decisões da revisão). */
  function alterar<T>(mudar: (p: T) => void) {
    if (!imp || !edicao) return
    void edicao.alterar(mudar as unknown as (p: Record<string, unknown>) => void)
    imp = { ...imp, proposta: edicao.proposta }
  }

  async function trocarTipo(tipo: string) {
    if (!imp) return
    try {
      abrir(await requisitar<ImportacaoSaida>('POST', `${base}/${imp.id}/tipo`, { tipo }))
      versao++
    } catch (e) {
      erro(e)
    }
  }

  function resumir(r: ResumoImportacao): string {
    const partes = [
      [r.unidades, 'unidades'], [r.topicos, 'tópicos'], [r.eventos, 'eventos'], [r.secoes, 'seções'], [r.listas, 'listas'],
      [r.questoes, 'questões'], [r.vinculos, 'vínculos'], [r.criterios, 'critérios'],
    ].filter(([n]) => (n as number) > 0).map(([n, nome]) => `${n} ${nome}`)
    return partes.length ? `Importado: ${partes.join(', ')}` : 'Importado (nada novo)'
  }

  async function confirmar() {
    if (!imp) return
    const atual = imp
    try {
      await edicao?.esperar()   // a última edição da revisão precisa chegar ao motor antes de confirmar
      const r = await requisitar<ResumoImportacao>('POST', `${base}/${atual.id}/confirmar`)
      avisar(resumir(r), { rotulo: 'Desfazer', executar: () => void desfazer().then(() => versao++) })
      selecionada = null
      versao++
      await recarregar()
      if (atual.tipo === 'livro') {
        indexando = true
        await requisitar('POST', `/api/materias/${uid}/busca/sincronizar`).then(() => avisar('Livro pronto para a busca'), erro)
        indexando = false
      }
    } catch (e) {
      erro(e)
    }
  }

  // A leitura não achou nada: em vez de "Confirmar", guardar o PDF como referência (vai para a Biblioteca)
  const vazia = $derived(imp ? propostaVazia(imp.tipo, imp.proposta) : null)
  async function guardarComoReferencia() {
    if (!imp) return
    try {
      abrir(await requisitar<ImportacaoSaida>('POST', `${base}/${imp.id}/tipo`, { tipo: 'outro' }))
      await confirmar()
    } catch (e) {
      erro(e)
    }
  }

  async function descartar() {
    if (!imp) return
    try {
      await requisitar('POST', `${base}/${imp.id}/descartar`)
      selecionada = null
      versao++
      void recarregar()
    } catch (e) {
      erro(e)
    }
  }
</script>

<h1>Adicionar material</h1>
{#if indexando}<p class="suave" role="status">Indexando o livro para a busca…</p>{/if}

<div class="importacao">
  <FilaImportacao {uid} {selecionada} onselecionar={(id) => (selecionada = id)} {versao} onmudou={() => void recarregar()} />

  <section class="proposta">
    {#if imp}
      {@const p = imp.proposta as { classificacao: { tipo: string; confianca: number; revisar: boolean } }}
      <div class="cabeca"><CabecalhoProposta tipo={imp.tipo} classificacao={p.classificacao} ontrocar={trocarTipo} /></div>
      <LerComIA {base} {imp} onlida={(r) => { if (r.importacao) abrir(r.importacao); versao++; void recarregar() }} onabrir={(id) => (selecionada = id)} />

      <!-- só o corpo rola: o cabeçalho (com o seletor de tipo) e o rodapé (Confirmar) ficam sempre à vista -->
      <div class="corpo">
      {#if vazia}
        <!-- leitura vazia: as linhas "não encontrado" não ajudam; o rodapé diz o que faltou e o que fazer -->
      {:else if imp.tipo === 'lista'}
        <PropostaListaView proposta={imp.proposta as PropostaLista} {unidades} alterar={alterar<PropostaLista>} />
      {:else if imp.tipo === 'programa'}
        <PropostaProgramaView proposta={imp.proposta as PropostaPrograma} alterar={alterar<PropostaPrograma>} />
      {:else if imp.tipo === 'livro'}
        <PropostaLivroView proposta={imp.proposta as PropostaLivro} alterar={alterar<PropostaLivro>} />
      {:else if imp.tipo === 'calendario'}
        <PropostaCalendarioView proposta={imp.proposta as PropostaCalendario} alterar={alterar<PropostaCalendario>} {unidades} />
      {:else if imp.tipo === 'turma'}
        <PropostaTurmaView proposta={imp.proposta as PropostaTurma} alterar={alterar<PropostaTurma>} />
      {:else if imp.tipo === 'prova'}
        <PropostaProvaView proposta={imp.proposta as PropostaProva} alterar={alterar<PropostaProva>} />
      {:else}
        <p class="suave">{(imp.proposta as PropostaOutro).observacao}</p>
      {/if}
      </div>

      {#if vazia}
        <footer class="vazia" role="status">
          <p class="motivo">{vazia}</p>
          <p class="suave">Se o tipo estiver errado ({NOME_TIPO[imp.tipo] ?? imp.tipo}), troque acima. Ou guarde o PDF só como referência, na Biblioteca.</p>
          <div class="botoes">
            <button class="acao-suave" onclick={() => void guardarComoReferencia()}>Guardar como referência</button>
            <button class="acao-texto" onclick={descartar}>descartar</button>
          </div>
        </footer>
      {:else}
        <footer>
          <button class="acao-forte" onclick={confirmar}>Confirmar</button>
          <button class="acao-texto" onclick={descartar}>descartar</button>
          {#if imp.pendencias > 0}<span class="pendencias">{imp.pendencias} {imp.pendencias === 1 ? 'item para conferir (marcado com “conferir”)' : 'itens para conferir (marcados com “conferir”)'}</span>{/if}
        </footer>
      {/if}
    {:else if painel.importacoes_pendentes > 0}
      <p class="suave">Escolha um arquivo da fila.</p>
    {/if}
  </section>
</div>

<style>
  .importacao { display: grid; grid-template-columns: minmax(20rem, 28rem) minmax(0, 1fr); gap: 2.4rem; align-items: start; }
  .importacao > :global(*) { min-width: 0; }
  .proposta { position: sticky; top: 1rem; max-height: calc(100vh - 2rem); display: flex; flex-direction: column; border-left: 1px solid var(--fio); padding-left: 2rem; }
  .cabeca { position: relative; z-index: 2; }
  .corpo { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; }
  footer { display: flex; gap: 1.1rem; align-items: center; margin-top: 1.25rem; }
  .pendencias { color: var(--dub-texto); font-size: 0.85rem; }
  h1 { font-size: 2.2rem; margin: 0.6rem 0 1.2rem; }
  .vazia { display: grid; gap: 0.4rem; justify-items: start; }
  .vazia p { margin: 0; }
  .motivo { font-family: var(--fonte-titulo); font-size: 1.15rem; }
  .botoes { display: flex; gap: 1.1rem; align-items: center; margin-top: 0.4rem; }
  @media (max-width: 900px) {
    .importacao { grid-template-columns: 1fr; gap: 1.5rem; }
    .proposta { position: static; max-height: none; border-left: 0; padding-left: 0; border-top: 1px solid var(--fio); padding-top: 1.25rem; }
  }
  @media (max-width: 640px) {
    h1 { font-size: 1.75rem; }
  }
</style>
