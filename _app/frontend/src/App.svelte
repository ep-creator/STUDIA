<script lang="ts">
  import './temas/temas.css'
  import { untrack } from 'svelte'
  import { requisitar } from './api/cliente'
  import type { ResumoMateria } from './api/tipos'
  import Avisos from './componentes/Avisos.svelte'
  import BarraInferior from './componentes/BarraInferior.svelte'
  import BarraLateral from './componentes/BarraLateral.svelte'
  import GavetaIA from './componentes/GavetaIA.svelte'
  import FaixaMotor from './componentes/FaixaMotor.svelte'
  import TelaLogin from './componentes/TelaLogin.svelte'
  import { auth, verificarAuth } from './estado/auth.svelte'
  import { ia } from './estado/ia.svelte'
  import Topo from './componentes/Topo.svelte'
  import Ajuda from './componentes/Ajuda.svelte'
  import BuscaMateria from './componentes/BuscaMateria.svelte'
  import { ajuda, digitando } from './estado/ajuda.svelte'
  import { busca } from './estado/busca.svelte'
  import { avisar, erro } from './estado/avisos.svelte'
  import { aoReconectar } from './estado/conexao.svelte'
  import { alvoDoDesfazer, atalhoDesfazer, desfazer } from './estado/desfazer'
  import { carregarPainel, estadoMateria, painelACarregar } from './estado/materia.svelte'
  import { haAlteracoes, podeSair } from './estado/saida'
  import { acompanharSistema, aplicarTema, contarTecla, tema } from './estado/tema.svelte'
  import Cronograma from './rotas/Cronograma.svelte'
  import Documentos from './rotas/Documentos.svelte'
  import Formulario from './rotas/Formulario.svelte'
  import Historico from './rotas/Historico.svelte'
  import Importacao from './rotas/Importacao.svelte'
  import Listas from './rotas/Listas.svelte'
  import Materias from './rotas/Materias.svelte'
  import Hoje from './rotas/Hoje.svelte'
  import Topicos from './rotas/Topicos.svelte'
  import { analisarRota, montarHash, type Rota, precisaListaDeMaterias } from './rotas/rota'

  let rota = $state<Rota>(analisarRota(location.hash))
  let materias = $state<ResumoMateria[]>([])
  let menuAberto = $state(false)

  aplicarTema()
  void verificarAuth()

  const AREAS_ATALHO: Record<string, 'painel' | 'topicos' | 'listas' | 'documentos'> = { '1': 'painel', '2': 'topicos', '3': 'listas', '4': 'documentos' }

  function teclado(e: KeyboardEvent) {
    // G cinco vezes seguidas (fora de campos de texto) mostra ou esconde os temas secretos
    if (!digitando(e.target) && contarTecla(e)) {
      avisar(tema.desbloqueado ? 'Temas secretos liberados' : 'Temas secretos escondidos')
      return
    }
    if (e.key === 'Escape' && menuAberto) {
      menuAberto = false
      return
    }
    // Ctrl K (ou ⌘K) abre a busca na matéria, em qualquer tela da matéria
    if (rota.tela !== 'materias' && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault()
      busca.aberta = true
      return
    }
    // ? abre a folha de atalhos e ajuda (fora de campos de texto)
    if (e.key === '?' && !digitando(e.target) && !busca.aberta) {
      e.preventDefault()
      ajuda.aberta = !ajuda.aberta
      return
    }
    // Alt 1–4: as quatro áreas; Alt I: a IA da matéria
    if (rota.tela !== 'materias' && e.altKey && !e.ctrlKey && !e.metaKey) {
      const area = AREAS_ATALHO[e.key] ?? AREAS_ATALHO[e.code.replace('Digit', '')]
      if (area) {
        e.preventDefault()
        location.hash = montarHash({ tela: 'materia', uid: rota.uid, unidade: estadoMateria.unidade, area })
        return
      }
      if (e.code === 'KeyI') {
        e.preventDefault()
        ia.aberta = !ia.aberta
        return
      }
    }
    if (rota.tela !== 'materias' && atalhoDesfazer(e)) {
      e.preventDefault()
      void desfazer()
    }
  }
  $effect(() => acompanharSistema())

  // Mudar de tela com texto não salvo pergunta antes; se o usuário ficar, o endereço volta ao anterior
  let hashAtual = location.hash
  $effect(() => {
    const atualizar = () => {
      if (location.hash !== hashAtual && !podeSair()) {
        history.replaceState(null, '', hashAtual || '#/')
        return
      }
      hashAtual = location.hash
      rota = analisarRota(location.hash)
    }
    const antesDeFechar = (e: BeforeUnloadEvent) => { if (haAlteracoes()) e.preventDefault() }
    window.addEventListener('hashchange', atualizar)
    window.addEventListener('beforeunload', antesDeFechar)
    return () => {
      window.removeEventListener('hashchange', atualizar)
      window.removeEventListener('beforeunload', antesDeFechar)
    }
  })

  // Motor voltou depois de cair: recarrega o que pode ter falhado enquanto estava fora
  $effect(() => aoReconectar(() => {
    void carregarMaterias()
    if (rota.tela !== 'materias') void carregarPainel(rota.uid, rota.tela === 'materia' ? rota.unidade : null)
  }))

  async function carregarMaterias() {
    try {
      materias = await requisitar<ResumoMateria[]>('GET', '/api/materias')
    } catch (e) {
      erro(e)
    }
  }

  // Lista de matérias: na tela inicial e para o seletor da barra lateral; relida quando a matéria aberta não está nela
  // (a recém-criada), uma vez por matéria. Só a rota dispara: a lista é lida sem rastrear, senão cada leitura (que troca
  // o array) dispararia outra, sem fim.
  let listaPedidaPara: string | null = null
  $effect(() => {
    if (!auth.acesso_liberado) return
    if (!precisaListaDeMaterias(rota, untrack(() => materias), listaPedidaPara)) return
    if (rota.tela !== 'materias') listaPedidaPara = rota.uid
    void carregarMaterias()
  })

  // Painel da matéria/unidade da rota (só recarrega quando muda a matéria ou a unidade pedida).
  $effect(() => {
    if (!auth.acesso_liberado) return
    const alvo = painelACarregar(rota, {
      uid: estadoMateria.uid, unidade: estadoMateria.unidade, unidades: estadoMateria.painel?.unidades.map((u) => u.numero) ?? null,
    })
    if (alvo) void carregarPainel(alvo.uid, alvo.unidade)
  })

  $effect(() => {
    void rota
    menuAberto = false
  })

  const painel = $derived(rota.tela !== 'materias' && estadoMateria.uid === rota.uid ? estadoMateria.painel : null)

  // o botão Desfazer diz o que vai desfazer (lido ao passar o mouse ou focar: muda a cada ação)
  let tituloDesfazer = $state('Desfazer a última ação (Ctrl+Z)')
  async function nomearDesfazer() {
    try {
      const alvo = await alvoDoDesfazer()
      tituloDesfazer = alvo ? `Desfazer: ${alvo.descricao} (Ctrl+Z)` : 'Nada para desfazer'
    } catch { /* fica o título genérico */ }
  }

  // título da aba diz onde se está (leitor de tela e histórico do navegador)
  const NOME_TELA: Record<string, string> = {
    painel: 'Hoje', topicos: 'Tópicos', listas: 'Praticar', cronograma: 'Plano', documentos: 'Biblioteca', formulario: 'Folha de fórmulas',
    importar: 'Adicionar material', historico: 'Histórico',
  }
  $effect(() => {
    if (rota.tela === 'materias') document.title = 'STUDIA'
    else {
      const tela = NOME_TELA[rota.tela === 'materia' ? rota.area : rota.tela]
      document.title = painel ? `${tela} · ${painel.materia.nome} — STUDIA` : 'STUDIA'
    }
  })
</script>

<svelte:window onkeydown={teclado} />

<FaixaMotor />

{#if auth.carregado && !auth.acesso_liberado}
  <TelaLogin onentrou={() => { listaPedidaPara = null; void carregarMaterias(); if (rota.tela !== 'materias') void carregarPainel(rota.uid, rota.tela === 'materia' ? rota.unidade : null) }} />
{:else if rota.tela === 'materias'}
  <Materias {materias} onmudou={() => void carregarMaterias()} />
{:else}
  <a class="pular" href="#conteudo" onclick={(e) => { e.preventDefault(); document.getElementById('conteudo')?.focus() }}>Pular para o conteúdo</a>
  <div class="app">
    <BarraLateral {rota} {materias} unidade={painel?.unidade ?? null} pendencias={painel?.importacoes_pendentes ?? 0} aberta={menuAberto} onfechar={() => (menuAberto = false)} />
    <main id="conteudo" tabindex="-1" class:ajustada={rota.tela === 'materia' && (rota.area === 'documentos' || rota.area === 'listas')}>
      {#if painel}
        <BuscaMateria uid={painel.materia.uid} unidade={painel.unidade} {painel} aberta={busca.aberta} onfechar={() => (busca.aberta = false)} />
        <Topo {painel} area={rota.tela === 'materia' ? rota.area : 'painel'} aba={rota.tela === 'materia' ? rota.aba ?? null : null} comUnidades={rota.tela === 'materia'} onmenu={() => (menuAberto = !menuAberto)}>
          {#snippet acoes()}
            <button class="acao-texto" onclick={() => void desfazer()} onmouseenter={nomearDesfazer} onfocus={nomearDesfazer}
              title={tituloDesfazer}>↶ Desfazer</button>
            <button class="acao-texto" onclick={() => (ia.aberta = !ia.aberta)} aria-expanded={ia.aberta} title="IA da matéria (Alt+I)">IA ›</button>
          {/snippet}
        </Topo>
        {#if rota.tela === 'materia'}
          <div class="area" class:ajustada={rota.area === 'documentos' || rota.area === 'listas'}>
            {#if rota.area === 'painel' || !painel.unidade}
              <Hoje {painel} />
            {:else if rota.area === 'listas'}
              <Listas {painel} questao={rota.questao ?? null} sessao={rota.sessao ?? null} aba={rota.aba ?? null} />
            {:else if rota.area === 'topicos'}
              <Topicos {painel} topico={rota.topico ?? null} />
            {:else if rota.area === 'cronograma'}
              <Cronograma {painel} />
            {:else if rota.area === 'documentos'}
              <Documentos {painel} documento={rota.documento ?? null} pdf={rota.pdf ?? null} />
            {:else if rota.area === 'formulario'}
              <Formulario {painel} />
            {:else}
              <p class="suave">Esta área chega nas próximas etapas.</p>
            {/if}
          </div>
        {:else if rota.tela === 'importar'}
          <Importacao {painel} />
        {:else if rota.tela === 'historico'}
          <Historico uid={rota.uid} />
        {:else}
          <p class="suave">Esta área chega nas próximas etapas.</p>
        {/if}
      {:else}
        <p class="suave">Carregando…</p>
      {/if}
    </main>
    {#if ia.aberta}
      <GavetaIA uid={rota.uid} onfechar={() => (ia.aberta = false)} />
    {/if}
    {#if ajuda.aberta}<Ajuda onfechar={() => (ajuda.aberta = false)} />{/if}
    <BarraInferior {rota} unidade={painel?.unidade ?? null} />
  </div>
{/if}

<Avisos />

<style>
  .app { display: flex; min-height: 100vh; }
  main:focus { outline: none; }
  /* aparece só com o foco do teclado, no canto, por cima de tudo */
  .pular { position: absolute; left: 0.75rem; top: -3rem; z-index: 70; padding: 0.4rem 0.9rem; border-radius: 999px; background: var(--texto); color: var(--fundo); text-decoration: none; }
  .pular:focus { top: 0.75rem; }
  main { flex: 1; min-width: 0; padding: 0.5rem 2rem 3rem; }
  /* Documentos e Listas ocupam exatamente a altura da tela: a lista e o texto rolam cada um no seu espaço, a página fica parada */
  main.ajustada { height: 100vh; display: flex; flex-direction: column; padding-bottom: 1.25rem; }
  .area { display: flex; flex-direction: column; gap: 1.2rem; padding-top: 0.6rem; }
  .area.ajustada { flex: 1; min-height: 0; }
  @media (max-width: 900px) {
    main { padding: 0.4rem 1rem 2.5rem; }
    main.ajustada { height: auto; min-height: 100dvh; display: block; padding-bottom: 2.5rem; }
    .area.ajustada { flex: none; }
  }
  @media (max-width: 640px) {
    main, main.ajustada { padding: 0.4rem 0.9rem calc(4.5rem + env(safe-area-inset-bottom)); }
  }
  @media print { main.ajustada, .area.ajustada { height: auto; display: block; } }
</style>
