<script lang="ts">
  import { requisitar } from '../api/cliente'
  import type { MateriaApagada, MateriaCriada, ResumoMateria } from '../api/tipos'
  import { dataCurta, dataPorExtenso, isoDe, nomeUnidade, provaPerto, proximaProvaGeral, saudacao, textoContagem } from '../apresentacao'
  import Abertura, { deveAbrir } from '../componentes/Abertura.svelte'
  import CartaoMateria from '../componentes/CartaoMateria.svelte'
  import ConfigurarConta from '../componentes/ConfigurarConta.svelte'
  import EstadoVazio from '../componentes/EstadoVazio.svelte'
  import MenuMais from '../componentes/MenuMais.svelte'
  import Marca from '../componentes/Marca.svelte'
  import SeletorTema from '../componentes/SeletorTema.svelte'
  import { auth, sair } from '../estado/auth.svelte'
  import { avisar, erro } from '../estado/avisos.svelte'
  import { esquecerMateria } from '../estado/materia.svelte'
  import { instalarApp, pwa } from '../estado/pwa.svelte'
  import { montarHash } from './rota'

  let { materias, onmudou = () => {} }: { materias: ResumoMateria[]; onmudou?: () => void } = $props()

  const agora = new Date()
  let abrindo = $state(deveAbrir())
  let marca = $state<HTMLElement>()
  let criando = $state(false)
  let nome = $state('')

  const proxima = $derived(proximaProvaGeral(materias, agora))
  // o que estudar hoje, entre as matérias: as sessões de hoje; sem nenhuma hoje, a próxima de todas
  const hojeIso = $derived(isoDe(agora))
  const comSessao = $derived(materias.filter((m) => m.sessao?.data).sort((a, b) => a.sessao!.data!.localeCompare(b.sessao!.data!)))
  const deHoje = $derived(comSessao.filter((m) => m.sessao!.data === hojeIso))
  const estudar = $derived(deHoje.length ? deHoje : comSessao.slice(0, 1))
  const hrefHoje = (m: ResumoMateria) => montarHash({ tela: 'materia', uid: m.uid, unidade: m.sessao!.unidade, area: 'painel' })
  const quando = $derived.by(() => {
    const t = textoContagem(proxima?.proxima_prova ?? null, agora)
    return t === 'hoje' || t === 'amanhã' ? t : `em ${t}`
  })

  // Apagar não destrói nada: a pasta vai para _lixeira/, de onde dá para recuperar movendo de volta
  async function apagar(m: ResumoMateria) {
    if (!confirm(`Apagar "${m.nome}"? A pasta vai para _lixeira, na pasta do projeto; dá para recuperar movendo de volta.`)) return
    try {
      const r = await requisitar<MateriaApagada>('DELETE', `/api/materias/${encodeURIComponent(m.uid)}`)
      esquecerMateria(m.uid)
      avisar(`${m.nome} foi para ${r.movida_para}`)
      onmudou()
    } catch (e) {
      erro(e)
    }
  }

  async function criar(evento: SubmitEvent) {
    evento.preventDefault()
    try {
      const nova = await requisitar<MateriaCriada>('POST', '/api/materias', { nome: nome.trim() })
      location.hash = montarHash({ tela: 'importar', uid: nova.uid })
    } catch (e) {
      erro(e)
    }
  }
</script>

{#if abrindo}<Abertura alvo={() => marca?.querySelector('.marca')} onfim={() => (abrindo = false)} />{/if}

<div class="materias" class:revelado={!abrindo}>
  <nav class="barra">
    <span class="logo" class:escondido={abrindo} bind:this={marca}><Marca tamanho="grande" /></span>
    <div class="barra-dir">
      <SeletorTema posicao="topo" />
      {#if pwa.disponivel}
        <button class="acao-texto" onclick={() => void instalarApp()}>Instalar app</button>
      {/if}
      {#if auth.autenticado}
        <button class="acao-texto" onclick={() => void sair()}>Sair</button>
      {/if}
    </div>
  </nav>

  {#if auth.remoto && auth.local && !auth.conta_configurada}
    <ConfigurarConta />
  {/if}

  <section class="boas-vindas">
    <h1 class="aparece" style="--i: 0">{saudacao(agora)}.</h1>
    <p class="data aparece suave" style="--i: 1">{dataPorExtenso(agora)}</p>
    {#each estudar as m (m.uid)}
      {@const s = m.sessao!}
      <p class="estudar aparece" style="--i: 2">
        <span class="suave">{s.data === hojeIso ? 'Hoje' : `Próxima sessão · ${dataCurta(s.data!)}`}:</span>
        <a href={hrefHoje(m)}><b>{m.nome}</b> · {s.codigo} {s.titulo}</a>
        {#if s.total}<span class="suave">· {s.trabalhadas ? `${s.trabalhadas} de ${s.total} questões` : s.total === 1 ? '1 questão' : `${s.total} questões`}</span>{/if}
      </p>
    {/each}
    <p class="resumo aparece" style="--i: 2">
      {#if proxima?.proxima_prova}
        Próxima prova: <b>{proxima.nome}</b>{proxima.proxima_prova.unidade ? `, ${nomeUnidade(proxima.proxima_prova.unidade)}` : ''}
        — <span class="contagem" class:perto={provaPerto(proxima.proxima_prova, agora)}>{quando}</span>.
      {:else if materias.length > 0}
        Nenhuma prova marcada por enquanto.
      {:else}
        Comece criando a primeira matéria.
      {/if}
      {#each materias.filter((m) => m.importacoes_pendentes > 0) as m (m.uid)}
        <a class="pendentes" href={montarHash({ tela: 'importar', uid: m.uid })}>{m.nome}: {m.importacoes_pendentes} {m.importacoes_pendentes === 1 ? 'arquivo' : 'arquivos'} para conferir →</a>
      {/each}
    </p>
  </section>

  <header class="aparece" style="--i: 3">
    <h2>Suas matérias <span class="contador">{materias.length}</span></h2>
    <button class="acao-suave" onclick={() => (criando = true)}>＋ Nova matéria</button>
  </header>

  {#if criando}
    <form class="nova" onsubmit={criar}>
      <label>Nome <input bind:value={nome} required placeholder="Ex.: Cálculo 2" /></label>
      <button class="acao-forte" type="submit" disabled={!nome.trim()}>Criar</button>
      <button class="acao-texto" type="button" onclick={() => (criando = false)}>Cancelar</button>
      <p class="suave">Depois de criar, é só soltar os PDFs (programa, calendário, livros, listas) na importação.</p>
    </form>
  {/if}

  {#if materias.length === 0 && !criando}
    <EstadoVazio texto="Nenhuma matéria ainda. Crie a primeira: dê um nome e solte os PDFs." />
  {/if}
  <div class="grade">
    {#each materias as m, i (m.uid)}
      <div class="aparece linha-acoes cartao-com-menu" style="--i: {4 + i}">
        <CartaoMateria materia={m} />
        <span class="acoes-linha menu-materia"><MenuMais rotulo={`Mais ações de ${m.nome}`} itens={[{ rotulo: 'Apagar matéria', acao: () => void apagar(m), perigo: true }]} /></span>
      </div>
    {/each}
  </div>
</div>

<style>
  .materias { max-width: 62rem; margin: 0 auto; padding: 1.75rem 1.5rem 4rem; }
  .barra { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; margin-bottom: 4.5rem; }
  .barra-dir { display: flex; align-items: center; gap: 1rem; }
  .logo.escondido { visibility: hidden; }

  .boas-vindas { margin-bottom: 3.5rem; }
  .data { margin: 0 0 0.9rem; font-size: 1rem; }
  h1 { font-size: clamp(2.4rem, 5vw, 3.6rem); line-height: 1.05; margin: 0 0 0.4rem; letter-spacing: -0.01em; }
  .resumo { margin: 0; font-size: 1.1rem; color: var(--suave); max-width: 40rem; }
  .resumo b { color: var(--texto); font-weight: 600; }
  .contagem { font-weight: 600; }
  .contagem.perto { color: var(--destaque-texto); }
  /* a primeira resposta da tela: o que estudar hoje (ou a próxima sessão), um clique até a sessão */
  .estudar { margin: 0 0 0.35rem; font-size: 1.15rem; display: flex; flex-wrap: wrap; gap: 0.2rem 0.5rem; align-items: baseline; }
  .estudar a { color: var(--texto); text-decoration: none; border-bottom: 1px solid var(--fio); }
  .estudar a:hover { border-bottom-color: var(--destaque); }
  a.pendentes { text-decoration: none; width: fit-content; }
  a.pendentes:hover { text-decoration: underline; }
  .pendentes { display: block; margin-top: 0.3rem; color: var(--destaque-texto); font-size: 0.95rem; }

  header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.25rem; }
  h2 { font-size: 1.35rem; margin: 0; display: flex; align-items: center; gap: 0.6rem; }
  .contador { font-family: var(--fonte-texto); font-size: 0.9rem; font-weight: 400; color: var(--suave); font-variant-numeric: tabular-nums; }
  .nova { display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; margin-bottom: 1.5rem; }
  .nova input { margin-left: 0.5rem; padding: 0.35rem 0.7rem; border: 0; border-radius: 8px; background: var(--leve); color: var(--texto); }
  .nova p { flex-basis: 100%; margin: 0; }
  .grade { display: grid; grid-template-columns: repeat(auto-fill, minmax(18rem, 1fr)); gap: 1.6rem 3rem; }
  .grade > div { display: grid; }
  .cartao-com-menu { position: relative; }
  .menu-materia { position: absolute; top: 0.2rem; right: 0; z-index: 3; }

  /* Entrada: cada bloco sobe um pouco e aparece, um depois do outro (depois da abertura, quando houver) */
  .materias:not(.revelado) .aparece { opacity: 0; }
  .revelado .aparece { animation: subir 560ms cubic-bezier(0.2, 0.7, 0.2, 1) both; animation-delay: calc(var(--i) * 70ms); }
  @keyframes subir { from { opacity: 0; transform: translateY(10px); } }
  @media (prefers-reduced-motion: reduce) { .revelado .aparece { animation: none; } }
  @media (max-width: 640px) {
    .materias { padding: 1.25rem 1rem 3rem; }
    .barra { margin-bottom: 2.5rem; }
    .boas-vindas { margin-bottom: 2.2rem; }
  }
</style>
