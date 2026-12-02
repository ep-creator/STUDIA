<script lang="ts">
  import { untrack } from 'svelte'
  import type { Painel } from '../api/tipos'
  import DetalheQuestao from '../componentes/DetalheQuestao.svelte'
  import EstadoVazio from '../componentes/EstadoVazio.svelte'
  import FaixaSessao from '../componentes/FaixaSessao.svelte'
  import GradeQuestoes from '../componentes/GradeQuestoes.svelte'
  import ProvasAntigas from '../componentes/ProvasAntigas.svelte'
  import { avisar } from '../estado/avisos.svelte'
  import { marcaDe, marcar, SIMBOLO, type Marca } from '../estado/marcacoes.svelte'
  import { consumirQuestao, pedido } from '../estado/pedido.svelte'
  import { citaSecao, focoDaSessao, isoDe } from '../apresentacao'
  import { digitando } from '../estado/ajuda.svelte'
  import { montarHash } from './rota'

  let { painel, questao = null, sessao = null, aba = null }: {
    painel: Painel; questao?: number | null; sessao?: number | null; aba?: 'listas' | 'provas' | null
  } = $props()

  // Hoje (ou a busca) pode ter pedido uma questão específica; se for de outra unidade, ela chega quando o painel dela
  // carregar, então o pedido só é consumido quando a questão aparece aqui
  let selecionada = $state<number | null>(null)
  $effect(() => {
    const pedida = pedido.questao
    if (pedida !== null && painel.listas.some((l) => l.questoes.some((q) => q.id === pedida))) selecionada = consumirQuestao()
  })
  // a questão do endereço (#/…/listas/<id>): voltar, recarregar e favoritos reabrem a mesma
  $effect(() => {
    if (questao !== null) selecionada = questao
  })
  let menu = $state<HTMLElement>()

  // outra questão aberta: o menu volta ao topo dela
  $effect(() => {
    void selecionada
    menu?.scrollTo?.({ top: 0 })
  })

  const uid = $derived(painel.materia.uid)
  const achada = $derived.by(() => {
    for (const l of painel.listas) {
      const q = l.questoes.find((x) => x.id === selecionada)
      if (q) return { lista: l, questao: q }
    }
    return null
  })
  // e a questão aberta vai para o endereço (sem empilhar no histórico a cada seta), só quando já está nesta unidade
  $effect(() => {
    if (!achada || painel.unidade === null) return
    const alvo = montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'listas', questao: achada.questao.id, sessao: daSessao ? sessao : null })
    if (location.hash !== alvo) history.replaceState(history.state, '', alvo)
  })

  // questões resolvidas por você: trabalhadas para a grade, para N e para o motor (a mesma regra em tudo); a resolução
  // escrita pela IA fica à mão para ler, mas ler não é praticar
  const resolvidas = $derived(new Set(painel.documentos
    .filter((d) => d.tipo === 'resolucao' && d.questao_id !== null && d.origem !== 'agente').map((d) => d.questao_id as number)))
  const trabalhada = (id: number) => !!painel.marcacoes[String(id)] || resolvidas.has(id)

  // a sessão do plano que trouxe até aqui (#/…/listas/<id>?sessao=<id>): as questões dela ficam numa faixa
  const daSessao = $derived(sessao === null ? null : painel.sessoes.find((s) => s.id === sessao) ?? null)
  const porId = $derived(new Map(painel.listas.flatMap((l) => l.questoes.map((q) => [q.id, { l, q }] as const))))
  const questoesSessao = $derived((daSessao?.questao_ids ?? []).filter((id) => porId.has(id)).map((id) => {
    const { l, q } = porId.get(id)!
    return { id, rotulo: q.rotulo, lista_codigo: l.codigo, estado: painel.marcacoes[String(id)] ?? null, trabalhada: trabalhada(id) }
  }))
  const idsSessao = $derived(questoesSessao.map((q) => q.id))
  const proximaSessao = $derived.by(() => {
    if (!daSessao) return null
    const depois = painel.sessoes.filter((s) => s.id !== daSessao.id && s.data && (!daSessao.data || s.data > daSessao.data))
      .sort((a, b) => (a.data ?? '').localeCompare(b.data ?? ''))[0]
    return depois ? { codigo: depois.codigo, data: depois.data, titulo: focoDaSessao(depois.foco_md).titulo } : null
  })
  // Entrar numa sessão (ou trocar de sessão) com uma questão de fora aberta: abre a primeira ainda por fazer dela.
  // Só na entrada: depois, clicar numa questão de fora (com a unidade inteira à vista) é escolha de quem estuda.
  let sessaoAberta: number | null = null
  $effect(() => {
    const s = sessao, ids = idsSessao
    if (s === null) { sessaoAberta = null; return }
    if (s === sessaoAberta || !ids.length) return
    sessaoAberta = s
    const atual = untrack(() => selecionada)
    if (atual === null || !ids.includes(atual)) selecionada = untrack(() => ids.find((id) => !trabalhada(id))) ?? ids[0]
  })

  // na sessão, a faixa já mostra as questões dela: a grade da unidade some e a questão ganha a tela; "sair da sessão"
  // (na faixa) volta à grade com a questão aberta
  const soQuestao = $derived(!!daSessao && idsSessao.length > 0)
  // sem questão aberta e sem sessão: a sessão de hoje ou a próxima com questões por fazer
  const sugerida = $derived(sessao !== null ? null : painel.sessoes
    .filter((s) => s.data && s.data >= isoDe(new Date()) && s.questao_ids.some((id) => porId.has(id) && !trabalhada(id)))
    .sort((a, b) => (a.data ?? '').localeCompare(b.data ?? ''))[0] ?? null)

  $effect(() => {
    if (aba === 'provas' || sessao !== null || questao !== null || painel.unidade === null) return
    const s = sugerida
    if (!s || s.data !== isoDe(new Date()) || untrack(() => selecionada) !== null) return
    // troca o endereço sem empilhar no histórico (voltar não cai de novo na grade vazia) e avisa o roteador
    history.replaceState(history.state, '', montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'listas', sessao: s.id }))
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  })

  // a ordem: dentro da sessão, anterior e próxima andam pelas questões dela; fora, pela grade
  const ordemGrade = $derived(painel.listas.flatMap((l) => l.questoes.map((q) => q.id)))
  const ordem = $derived(selecionada !== null && idsSessao.includes(selecionada) ? idsSessao : ordemGrade)
  const proximaNaoTrabalhada = (lista: number[]) => {
    const i = lista.indexOf(selecionada ?? -1)
    return [...lista.slice(i + 1), ...lista.slice(0, i + 1)].find((id) => id !== selecionada && !trabalhada(id))
  }
  // a última da sessão não é beco: se ainda falta alguma, a "próxima" volta para ela
  const ultimaDaSessao = $derived(selecionada !== null && idsSessao.length > 0 && idsSessao.at(-1) === selecionada)
  const faltaNaSessao = $derived(ultimaDaSessao ? proximaNaoTrabalhada(idsSessao) : undefined)
  const passo = (delta: number) => {
    const i = ordem.indexOf(selecionada ?? -1)
    const alvo = ordem[i + delta]
    if (alvo !== undefined) selecionada = alvo
  }
  // fórmulas da seção da lista aberta: pela seção ou pelo código "(15.4)" no título (a mesma regra do motor)
  // o resumo da seção da lista aberta (o primeiro, se houver mais de um): vai numa aba da questão
  const resumoDa = (secaoId: number | undefined) =>
    secaoId === undefined ? null : painel.documentos.find((d) => d.tipo === 'resumo' && d.secao_id === secaoId) ?? null
  const formulasDa = (codigo: string | undefined, secaoId: number | undefined) =>
    codigo === undefined ? [] : painel.formulas.filter((f) => f.secao_id === secaoId || citaSecao(f.titulo, codigo))

  // Teclas na tela toda (fora da grade, que tem as suas, e fora de campos de texto): 1/2/3/0 marcam a questão aberta;
  // ← → andam para a anterior e a próxima (as do cabeçalho da questão); N vai para a próxima ainda não feita
  const MARCA_TECLA: Record<string, Marca> = { '1': 'ok', '2': 'err', '3': 'dub', '0': null }
  function teclaPraticar(e: KeyboardEvent) {
    if (aba === 'provas') return
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || digitando(e.target)) return
    if (document.querySelector('[role="dialog"]')) return   // busca, ajuda ou IA abertas: as teclas são delas
    if (achada && e.key in MARCA_TECLA) {
      e.preventDefault()
      aoMarcar(achada.questao.id, MARCA_TECLA[e.key])
    } else if (achada && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      // na última da sessão, → faz o mesmo que o "Voltar às que faltam ›" do cabeçalho
      const alvo = e.key === 'ArrowRight' && ultimaDaSessao ? faltaNaSessao : ordem[ordem.indexOf(achada.questao.id) + (e.key === 'ArrowRight' ? 1 : -1)]
      if (alvo !== undefined) {
        e.preventDefault()
        selecionada = alvo
      }
    } else if (e.key.toLowerCase() === 'n') {
      // primeiro o que falta da sessão; feita a sessão, a próxima da grade
      const seguinte = proximaNaoTrabalhada(idsSessao) ?? proximaNaoTrabalhada(ordemGrade)
      if (seguinte !== undefined) {
        e.preventDefault()
        selecionada = seguinte
      }
    }
  }

  function aoMarcar(questaoId: number, marca: Marca) {
    const anterior = marcaDe(questaoId)
    const alvo = painel.listas.flatMap((l) => l.questoes.map((q) => ({ l, q }))).find((x) => x.q.id === questaoId)
    void marcar(questaoId, marca)
    if (alvo) {
      const texto = marca ? `marcada ${SIMBOLO[marca]}` : 'sem marcação'
      avisar(`Questão ${alvo.l.codigo} #${alvo.q.rotulo} ${texto}`, { rotulo: 'Desfazer', executar: () => void marcar(questaoId, anterior) })
    }
  }
</script>

<svelte:window onkeydown={teclaPraticar} />

<div class="topo-praticar">
  <h1 class="titulo-tela">Praticar {#if painel.unidade !== null}<span class="suave">· {painel.unidade}ª unidade</span>{/if}</h1>
  <nav class="subnav" aria-label="Modo de prática">
    <a class:ativa={aba !== 'provas'} href={montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'listas' })}>Listas</a>
    <a class:ativa={aba === 'provas'} href={montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'listas', aba: 'provas' })}>Provas antigas</a>
  </nav>
</div>

{#if aba === 'provas'}
  <ProvasAntigas {painel} {questao} />
{:else if painel.listas.length === 0}
  <EstadoVazio texto="Nenhuma lista nesta unidade ainda." acao={{ rotulo: 'Importar listas', href: montarHash({ tela: 'importar', uid }) }} />
{:else}
  {#if sugerida && !daSessao}
    <p class="sugerida">
      <a class="acao-texto" href={montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'listas', sessao: sugerida.id })}>
        Seguir a sessão {sugerida.codigo} · {focoDaSessao(sugerida.foco_md).titulo} →
      </a>
    </p>
  {/if}
  {#if daSessao && questoesSessao.length}
    <FaixaSessao codigo={daSessao.codigo} titulo={focoDaSessao(daSessao.foco_md).titulo} questoes={questoesSessao} {selecionada}
      proxima={proximaSessao}
      hrefSair={montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'listas', questao: selecionada })}
      hrefHoje={montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'painel' })}
      onabrir={(id) => (selecionada = id)} />
  {/if}
  <div class="listas" class:so-questao={soQuestao} class:com-aberta={!soQuestao && !!achada}>
    {#if !soQuestao}
      <div class="coluna questoes">
        <GradeQuestoes listas={painel.listas} marcacoes={painel.marcacoes} {selecionada} {resolvidas} onmarcar={aoMarcar} onselecionar={(id) => (selecionada = id)} />
      </div>
    {/if}
    <div class="coluna menu" bind:this={menu}>
    {#if achada}
      {#if !soQuestao}
        <button class="acao-texto voltar-grade" onclick={() => (selecionada = null)}>← Todas as questões</button>
      {/if}
      <DetalheQuestao
        {uid}
        lista={achada.lista}
        questao={achada.questao}
        marca={marcaDe(achada.questao.id)}
        secao={painel.vinculos.listas[String(achada.lista.id)]?.secao ?? null}
        resolucao={painel.documentos.find((d) => d.tipo === 'resolucao' && d.questao_id === achada.questao.id) ?? null}
        resumo={resumoDa(painel.vinculos.listas[String(achada.lista.id)]?.secao?.secao_id)}
        hrefResumo={montarHash({ tela: 'materia', uid, unidade: painel.unidade, area: 'documentos',
          documento: resumoDa(painel.vinculos.listas[String(achada.lista.id)]?.secao?.secao_id)?.id ?? null })}
        formulas={formulasDa(painel.vinculos.listas[String(achada.lista.id)]?.secao?.codigo, painel.vinculos.listas[String(achada.lista.id)]?.secao?.secao_id)}
        onmarcar={aoMarcar}
        onanterior={ordem.indexOf(achada.questao.id) > 0 ? () => passo(-1) : undefined}
        onproxima={ultimaDaSessao
          ? (faltaNaSessao !== undefined ? () => (selecionada = faltaNaSessao ?? null) : undefined)
          : ordem.indexOf(achada.questao.id) < ordem.length - 1 ? () => passo(1) : undefined}
        rotuloProxima={ultimaDaSessao ? 'Voltar às que faltam ›' : 'Próxima ›'}
      />
    {:else}
      <p class="dica">Escolha uma questão.</p>
    {/if}
    </div>
  </div>
{/if}

<style>
  /* As questões e o menu rolam cada um no seu espaço (a página fica parada), como em Documentos */
  /* a questão aberta é o lugar de trabalho: ganha a maior parte da largura */
  .listas { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(17rem, 0.8fr) minmax(0, 1.5fr); gap: 1.75rem; }
  .coluna { min-height: 0; overflow-y: auto; overflow-x: hidden; padding-right: 0.6rem; }
  /* a questão aberta fica separada da lista por um fio, sem cartão */
  .menu { border-left: 1px solid var(--fio); padding-left: 2rem; }
  /* na sessão, sem a grade: a questão sozinha, numa coluna de leitura */
  .so-questao { grid-template-columns: minmax(0, 54rem); }
  .so-questao .menu { border-left: 0; padding-left: 0; }
  .titulo-tela { font-size: 2.2rem; margin: 0; }
  .titulo-tela span { font-family: var(--fonte-texto); font-size: 1rem; }
  .topo-praticar { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0.5rem 1.5rem; margin-bottom: 0.7rem; }
  .subnav { display: flex; gap: 1.2rem; font-size: 0.95rem; }
  .subnav a { text-decoration: none; color: var(--suave); border-bottom: 1.5px solid transparent; padding-bottom: 2px; }
  .subnav a:hover { color: var(--texto); }
  .subnav a.ativa { color: var(--texto); border-bottom-color: var(--destaque); }
  .sugerida { margin: -0.2rem 0 0.8rem; font-size: 0.95rem; }
  .dica { margin: 0 0 0.3rem; font-family: var(--fonte-titulo); font-size: 1.3rem; }
  .voltar-grade { display: none; margin-bottom: 0.8rem; font-size: 0.92rem; }
  @media (max-width: 900px) {
    .listas { grid-template-columns: 1fr; gap: 1rem; }
    .coluna { overflow: visible; padding-right: 0; }
    .menu { border-left: 0; padding-left: 0; }
    .listas.com-aberta .questoes { display: none; }
    .voltar-grade { display: inline-block; }
  }
  @media (max-width: 640px) {
    .titulo-tela { font-size: 1.75rem; }
  }
  @media print { .listas { display: block; } .coluna { overflow: visible; } .menu { display: none; } }
</style>
