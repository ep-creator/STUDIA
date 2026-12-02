<script lang="ts">
  // Painel do assistente: a conversa do alvo (questão, seção ou geral) com os atalhos por cima. A resposta chega aos
  // pedaços; citações viram links que abrem o PDF na página ou o texto; fotos e prints da resolução vão anexados ao
  // pedido; o que o agente grava aparece com Abrir e Desfazer; o custo fica no rodapé.
  import { untrack } from 'svelte'
  import { requisitar, urlArquivo } from '../api/cliente'
  import { conversar, enviarAnexo, type EventoAgente } from '../api/agente'
  import type { ConversaSaida, EstadoAgente, FonteResumo, GrupoHistorico, PedidoAgente } from '../api/tipos'
  import { prepararImagem } from '../imagem'
  import { avisar, erro } from '../estado/avisos.svelte'
  import { desfazer } from '../estado/desfazer'
  import { ia } from '../estado/ia.svelte'
  import { estadoMateria, recarregar } from '../estado/materia.svelte'
  import { pedido } from '../estado/pedido.svelte'
  import { montarHash } from '../rotas/rota'
  import ConfigurarChave from './ConfigurarChave.svelte'
  import Markdown from './Markdown.svelte'
  import MenuMais from './MenuMais.svelte'

  let { uid, alvo, papel, atalhos }: { uid: string; alvo: string; papel: string; atalhos: string[] } = $props()

  const NOMES: Record<string, string> = {
    N1: 'N1 Dica', N2: 'N2 Caminho', N3: 'N3 Esboço', N4: 'N4 Resolução', resumir: 'Resumir a seção', plano: 'Plano de revisão',
  }
  // no seletor aparece o que cada nível dá; o número (N1…N4) fica no nome acessível, na dica e na bolha do pedido
  const CURTOS: Record<string, string> = { N1: 'Dica', N2: 'Caminho', N3: 'Esboço', N4: 'Resolução' }
  type Gravado = { tipo: string; id: number; titulo: string; grupo_id: number; historico?: boolean }
  type Item = { autor: string; texto: string; anexos?: string[]; gravado?: Gravado }
  type AnexoPendente = { caminho: string; previa: string; nome: string }
  type PedidoEnvio = Omit<PedidoAgente, 'anexos'> & { anexos?: string[] }

  let itens = $state<Item[]>([])
  let estado = $state<EstadoAgente | null>(null)
  let respondendo = $state(false)
  let aviso = $state<string | null>(null)       // o que a ferramenta está fazendo
  let ultimoCusto = $state<number | null>(null)
  let confirmar = $state<{ pedido: PedidoEnvio; total: number; teto: number } | null>(null)
  let confirmarResolucao = $state(false)   // N4 entrega a questão pronta: pergunta antes de pedir
  let falha = $state<{ texto: string; pedido: PedidoEnvio; inicio: number; motivo?: string } | null>(null)
  let escrita = $state('')
  let anexosPendentes = $state<AnexoPendente[]>([])
  let enviandoAnexo = $state(false)
  let imagemAmpliada = $state<string | null>(null)
  let entradaArquivo: HTMLInputElement | undefined
  let entradaCamera: HTMLInputElement | undefined
  // na questão, a conversa já gravada começa recolhida: reabrir para tentar de novo não pode mostrar a resposta
  let anteriores = $state(0)
  let verAnteriores = $state(false)
  const recolher = $derived(papel === 'tutor' && anteriores > 0 && !verAnteriores)
  const ultimoPedido = $derived([...itens.slice(0, anteriores)].reverse().find((i) => i.autor === 'voce')?.texto ?? null)
  let fontes: FonteResumo[] | null = null
  let corrente: AbortController | null = null   // a resposta em andamento; trocar de alvo a corta

  const reais = (v: number) => `R$ ${v.toFixed(2).replace('.', ',')}`

  function limparPrevias(lista: AnexoPendente[]) {
    for (const a of lista) if (a.previa.startsWith('blob:')) URL.revokeObjectURL?.(a.previa)
  }

  async function carregar() {
    try {
      const c = await requisitar<ConversaSaida>('GET', `/api/materias/${uid}/agente/conversa?alvo=${encodeURIComponent(alvo)}&papel=${papel}`)
      itens = c.mensagens.map((m) => ({ autor: m.autor, texto: m.texto, anexos: m.anexos }))
      anteriores = itens.length
      verAnteriores = false
      estado = await requisitar<EstadoAgente>('GET', '/api/agente/estado')
    } catch {
      itens = []   // motor desligado ou matéria sem as tabelas ainda: o painel fica vazio, sem quebrar a tela
    }
  }

  // O campo fica preso ao pé da coluna. Só ganha fundo próprio quando há conversa rolando por baixo dele:
  // parado no lugar, deixa ver o fundo da tela (nos temas em degradê, um fundo liso virava um retângulo).
  let campo = $state<HTMLFormElement>()
  let peDoCampo = $state<HTMLDivElement>()
  let preso = $state(false)
  $effect(() => {
    if (!campo || !peDoCampo || typeof IntersectionObserver !== 'function') return
    let rolagem = campo.parentElement
    while (rolagem && !/(auto|scroll)/.test(getComputedStyle(rolagem).overflowY)) rolagem = rolagem.parentElement
    const observador = new IntersectionObserver(([e]) => {
      const pe = e.rootBounds?.bottom ?? innerHeight
      preso = !e.isIntersecting && e.boundingClientRect.top >= pe - 1
    }, { root: rolagem ?? null })
    observador.observe(peDoCampo)
    return () => observador.disconnect()
  })

  $effect(() => {
    void alvo
    void papel
    corrente?.abort()
    corrente = null
    respondendo = false
    aviso = null
    confirmar = null
    confirmarResolucao = false
    falha = null
    limparPrevias(untrack(() => anexosPendentes))
    anexosPendentes = []
    imagemAmpliada = null
    void carregar().then(() => {
      if (ia.pendente && ia.alvo === alvo) {
        const atalho = ia.pendente
        ia.pendente = null
        void enviar({ alvo, papel: papel as PedidoAgente['papel'], atalho: atalho as PedidoAgente['atalho'], confirmado: false })
      }
    })
  })

  function aoEvento(e: EventoAgente) {
    const ultimo = itens.at(-1)
    if (e.tipo === 'texto') {
      if (ultimo?.autor === 'agente' && respondendo) ultimo.texto += e.dados.texto
      else itens.push({ autor: 'agente', texto: e.dados.texto })
      aviso = null
    } else if (e.tipo === 'ferramenta') {
      aviso = e.dados.aviso
    } else if (e.tipo === 'gravado') {
      itens.push({ autor: 'ferramenta', texto: `${e.dados.titulo} salva`, gravado: e.dados })
      itens.push({ autor: 'agente', texto: '' })
      void recarregar()   // a tela fica sabendo do que foi gravado (ex.: o Ver resolução aparece na hora)
    } else if (e.tipo === 'confirmar') {
      confirmar = null
    } else if (e.tipo === 'fim') {
      ultimoCusto = e.dados.custo_brl
      if (estado) estado.total_mes = e.dados.total_mes
    }
  }

  async function anexarArquivos(arquivos: FileList | File[]) {
    const imagens = [...arquivos].filter((f) => !f.type || f.type.startsWith('image/'))
    if (!imagens.length) return
    const vagas = Math.max(0, 4 - anexosPendentes.length)
    if (!vagas) {
      avisar('No máximo 4 imagens por mensagem')
      return
    }
    enviandoAnexo = true
    try {
      for (const bruto of imagens.slice(0, vagas)) {
        const pronto = await prepararImagem(bruto)
        const salvo = await enviarAnexo(uid, pronto)
        const previa = typeof URL.createObjectURL === 'function' ? URL.createObjectURL(pronto) : urlArquivo(uid, salvo.caminho)
        anexosPendentes = [...anexosPendentes, { caminho: salvo.caminho, previa, nome: bruto.name || 'imagem' }]
      }
    } catch (e) {
      erro(e)
    } finally {
      enviandoAnexo = false
    }
  }

  function removerAnexo(caminho: string) {
    const alvoItem = anexosPendentes.find((a) => a.caminho === caminho)
    if (alvoItem?.previa.startsWith('blob:')) URL.revokeObjectURL?.(alvoItem.previa)
    anexosPendentes = anexosPendentes.filter((a) => a.caminho !== caminho)
  }

  function aoColar(e: ClipboardEvent) {
    const itensColados = [...(e.clipboardData?.items ?? [])]
    const arquivos = itensColados.filter((i) => i.type.startsWith('image/')).map((i) => i.getAsFile()).filter((f): f is File => f !== null)
    if (!arquivos.length) return
    e.preventDefault()
    void anexarArquivos(arquivos)
  }

  function aoSoltar(e: DragEvent) {
    const arquivos = [...(e.dataTransfer?.files ?? [])].filter((f) => f.type.startsWith('image/'))
    if (!arquivos.length) return
    e.preventDefault()
    void anexarArquivos(arquivos)
  }

  async function enviar(p: PedidoEnvio) {
    if (respondendo || enviandoAnexo) return
    const anexosPedido = p.anexos ?? (anexosPendentes.length ? anexosPendentes.map((a) => a.caminho) : undefined)
    const corpoPedido: PedidoEnvio = anexosPedido?.length ? { ...p, anexos: anexosPedido } : p
    const controle = new AbortController()
    corrente = controle
    respondendo = true
    // o pedido que falhou não empilha: o próximo (ou o "Tentar de novo") toma o lugar da bolha dele
    if (falha) itens = itens.slice(0, falha.inicio)
    falha = null
    confirmar = null
    confirmarResolucao = false
    if (!p.anexos && anexosPendentes.length) {
      limparPrevias(anexosPendentes)
      anexosPendentes = []
    }
    const inicio = itens.length
    itens.push({
      autor: 'voce',
      texto: corpoPedido.texto ?? NOMES[corpoPedido.atalho ?? ''] ?? 'Analise minha resolução na imagem.',
      anexos: corpoPedido.anexos,
    })
    itens.push({ autor: 'agente', texto: '' })
    try {
      await conversar(uid, corpoPedido as PedidoAgente, (e) => {
        if (controle.signal.aborted) return   // resposta de outra questão: não entra nesta conversa
        if (e.tipo === 'confirmar') confirmar = { pedido: corpoPedido, total: e.dados.total_mes, teto: e.dados.teto }
        else if (e.tipo === 'erro') falha = { texto: textoDoErro(e.dados.motivo, e.dados.detalhe), pedido: corpoPedido, inicio, motivo: e.dados.motivo }
        else aoEvento(e)
      }, controle.signal)
    } catch (e) {
      if (controle.signal.aborted) return
      falha = { texto: e instanceof Error ? e.message : String(e), pedido: corpoPedido, inicio }
    } finally {
      if (corrente === controle) corrente = null
      if (!controle.signal.aborted) {   // cortada: a troca de alvo já zerou o painel
        respondendo = false
        aviso = null
        itens = itens.filter((i) => i.autor !== 'agente' || i.texto)   // tira a bolha vazia de quem não chegou a responder
      }
    }
  }

  function textoDoErro(motivo: string, detalhe: string): string {
    if (motivo === 'sem_chave') {
      if (estado) estado.chave_configurada = false
      return 'Falta configurar a chave do Gemini.'
    }
    if (motivo === 'chave_invalida') return 'O Gemini recusou a chave. Confira a chave configurada.'
    if (motivo === 'ocupado') return detalhe
    if (motivo === 'pedido_invalido') return `O Gemini recusou o pedido: ${detalhe}`
    if (motivo === 'resposta_invalida') return `O Gemini mandou uma resposta que não consegui ler (${detalhe}).`
    if (motivo === 'interno' || motivo === 'alvo') return `Algo deu errado no app: ${detalhe}`
    return `Não consegui falar com o Gemini (${motivo === 'limite_de_uso' ? 'limite de uso' : motivo === 'tempo_esgotado' ? 'demorou demais' : 'fora do ar'}).`
  }

  // N1–N4 formam um seletor só (o último pedido fica em destaque); os outros papéis têm um atalho solto
  const niveis = $derived(atalhos.length > 1 && atalhos.every((a) => /^N\d$/.test(a)))
  let ultimoAtalho = $state<string | null>(null)
  const pedirAtalho = (a: string) => { ultimoAtalho = a; void enviar({ alvo, papel: papel as PedidoAgente['papel'], atalho: a as PedidoAgente['atalho'], confirmado: false }) }
  const atalho = (a: string) => {
    if (a === 'N4') confirmarResolucao = true
    else pedirAtalho(a)
  }

  function mandar(e: SubmitEvent) {
    e.preventDefault()
    const texto = escrita.trim()
    if (!texto && anexosPendentes.length === 0) return
    escrita = ''
    void enviar({
      alvo,
      papel: papel as PedidoAgente['papel'],
      ...(texto ? { texto } : {}),
      confirmado: false,
    })
  }

  async function recomecar() {
    try {
      const c = await requisitar<ConversaSaida>('POST', `/api/materias/${uid}/agente/conversa/recomecar`, { alvo, papel })
      itens = c.mensagens.map((m) => ({ autor: m.autor, texto: m.texto, anexos: m.anexos }))
      anteriores = 0
      ultimoCusto = null
    } catch (e) {
      erro(e)
    }
  }

  // A chave salva no outro painel também vale aqui
  $effect(() => {
    if (!ia.versaoChave) return
    requisitar<EstadoAgente>('GET', '/api/agente/estado').then((e) => (estado = e), () => {})
  })

  // O Histórico só desfaz a última ação: o Desfazer daqui vale enquanto a gravação do agente for a última.
  async function desfazerGravado(g: Gravado) {
    try {
      const [topo] = await requisitar<GrupoHistorico[]>('GET', `/api/materias/${uid}/historico?limite=1`)
      if (topo?.id === g.grupo_id && !topo.desfeito_em) await desfazer()
      else g.historico = true
    } catch (e) {
      erro(e)
    }
  }

  function abrirGravado(g: Gravado) {
    if (g.tipo === 'documento') pedido.documento = g.id
    location.hash = montarHash({ tela: 'materia', uid, unidade: estadoMateria.unidade, area: g.tipo === 'documento' ? 'documentos' : 'formulario' })
  }

  // [Stewart p. 312], [Stewart 14.1 exercício 22 p. 312], [resumo 14.1 Polares], [resolução Resolução L1-3]
  const CITACAO = /\[((?:[^\]\n]+? p\. \d+)|(?:resumo|resolução) [^\]\n]+)\](?!\()/g
  const comLinks = (texto: string) => texto.replace(CITACAO, (_, r: string) => `[${r}](#citar:${encodeURIComponent(r)})`)

  async function abrirCitacao(rotulo: string) {
    const pagina = rotulo.match(/^(.*?)(?: \S+ exercício \d+)? p\. (\d+)$/)
    if (pagina) {
      fontes ??= await requisitar<FonteResumo[]>('GET', `/api/materias/${uid}/fontes`).catch(() => [])
      const nome = pagina[1].trim()
      const f = fontes.find((x) => (x.titulo || x.caminho.split('/').pop()?.replace(/\.pdf$/i, '')) === nome)
      if (!f) return avisar(`Não achei "${nome}" entre os arquivos da matéria`)
      pedido.fonte = { id: f.id, pagina: Number(pagina[2]) }
    } else {
      const titulo = rotulo.replace(/^(resumo|resolução) /, '')
      const d = estadoMateria.painel?.documentos.find((x) => x.titulo === titulo)
      if (!d) return avisar(`Não achei o texto "${titulo}"`)
      pedido.documento = d.id
    }
    location.hash = montarHash({ tela: 'materia', uid, unidade: estadoMateria.unidade, area: 'documentos' })
  }

  function clicar(e: MouseEvent) {
    const link = (e.target as HTMLElement).closest?.('a[href^="#citar:"]')
    if (!link) return
    e.preventDefault()
    void abrirCitacao(decodeURIComponent(link.getAttribute('href')!.slice('#citar:'.length)))
  }
</script>

<!-- o clique só é delegado aos links de citação (que já são <a> com teclado próprio) -->
<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions, a11y_no_noninteractive_element_interactions -->
<section class="painel-ia" aria-label="Assistente" onclick={clicar}>
  <header>
    {#if niveis}
      <div class="niveis" role="group" aria-label="Nível de ajuda">
        {#each atalhos as a (a)}
          <button class:ativo={ultimoAtalho === a} aria-label={NOMES[a] ?? a} title={NOMES[a] ?? a} disabled={respondendo} onclick={() => atalho(a)}>
            {CURTOS[a] ?? a}
          </button>
        {/each}
      </div>
    {:else}
      {#each atalhos as a (a)}
        <button class="acao-suave" disabled={respondendo} onclick={() => atalho(a)}>{NOMES[a] ?? a}</button>
      {/each}
    {/if}
    <span class="mais"><MenuMais rotulo="Mais ações" itens={[{ rotulo: 'Recomeçar', acao: () => void recomecar() }]} /></span>
  </header>

  {#if estado && !estado.chave_configurada}
    <ConfigurarChave onsalvo={() => ia.versaoChave++} />
  {/if}

  {#if confirmarResolucao}
    <div class="alerta" role="alert">
      <p>A resolução completa entrega a questão pronta e fica gravada.</p>
      <button class="acao-suave" onclick={() => pedirAtalho('N4')}>Pedir a resolução</button>
      <button class="acao-texto" onclick={() => (confirmarResolucao = false)}>Cancelar</button>
    </div>
  {/if}

  {#if recolher}
    <p class="anterior suave">
      Conversa anterior{ultimoPedido ? ` · último pedido: ${ultimoPedido}` : ''}
      <button class="acao-texto" aria-expanded="false" onclick={() => (verAnteriores = true)}>ver</button>
    </p>
  {/if}
  <div class="conversa" class:vazia={itens.length <= (recolher ? anteriores : 0) && !aviso && !respondendo && !confirmar && !falha} aria-live="polite">
    {#each itens as item, i (i)}
      {#if recolher && i < anteriores}
        <!-- recolhida -->
      {:else if item.gravado}
        {@const g = item.gravado}
        <div class="gravado" role="status">
          <span>✓ {item.texto}</span>
          <button class="acao-texto" onclick={() => abrirGravado(g)}>Abrir</button>
          {#if g.historico}
            <a class="acao-texto" href={montarHash({ tela: 'historico', uid })}>Abrir o Histórico</a>
          {:else}
            <button class="acao-texto" onclick={() => void desfazerGravado(g)}>Desfazer</button>
          {/if}
        </div>
      {:else if item.autor === 'voce'}
        <div class="voce">
          {#if item.anexos?.length}
            <div class="miniaturas">
              {#each item.anexos as caminho (caminho)}
                <button type="button" class="miniatura" aria-label="Ampliar imagem enviada" onclick={() => (imagemAmpliada = urlArquivo(uid, caminho))}>
                  <img src={urlArquivo(uid, caminho)} alt="Foto ou print enviado" />
                </button>
              {/each}
            </div>
          {/if}
          {#if item.texto}<p>{item.texto}</p>{/if}
        </div>
      {:else if item.autor === 'agente' && item.texto}
        <div class="agente"><Markdown texto={comLinks(item.texto)} /></div>
      {/if}
    {/each}
    {#if aviso}<p class="suave aviso">{aviso}</p>{:else if respondendo}<p class="suave aviso">Pensando…</p>{/if}
    {#if confirmar}
      {@const c = confirmar}
      <div class="alerta" role="alert">
        <p>Esta resposta passaria do teto de {reais(c.teto)} no mês (já foram {reais(c.total)}).</p>
        <button class="acao-suave" onclick={() => void enviar({ ...c.pedido, confirmado: true })}>Continuar</button>
        <button class="acao-texto" onclick={() => (confirmar = null)}>Cancelar</button>
      </div>
    {/if}
    {#if falha}
      {@const f = falha}
      <div class="alerta" role="alert">
        <p>{f.texto}</p>
        <button class="acao-suave" onclick={() => void enviar(f.pedido)}>Tentar de novo</button>
        {#if f.motivo === 'chave_invalida'}<button class="acao-texto" onclick={() => (ia.aberta = true)}>trocar a chave</button>{/if}
      </div>
    {/if}
  </div>

  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <form bind:this={campo} class:preso onsubmit={mandar} ondragover={(e) => e.preventDefault()} ondrop={aoSoltar}>
    <input bind:this={entradaArquivo} class="oculto" type="file" accept="image/*" multiple
      onchange={(e) => { const f = e.currentTarget.files; if (f?.length) void anexarArquivos(f); e.currentTarget.value = '' }} />
    <input bind:this={entradaCamera} class="oculto" type="file" accept="image/*" capture="environment"
      onchange={(e) => { const f = e.currentTarget.files; if (f?.length) void anexarArquivos(f); e.currentTarget.value = '' }} />

    {#if anexosPendentes.length}
      <div class="pendentes">
        {#each anexosPendentes as a (a.caminho)}
          <span class="previa-item">
            <img src={a.previa} alt={a.nome} />
            <button type="button" class="tirar" aria-label={`Remover ${a.nome}`} onclick={() => removerAnexo(a.caminho)}>✕</button>
          </span>
        {/each}
      </div>
    {/if}

    <textarea aria-label="Mensagem para o assistente" placeholder={papel === 'tutor' ? 'Pergunte ou cole/envie foto da resolução…' : papel === 'resumidor' ? 'Pergunte sobre esta seção…' : 'Pergunte sobre a matéria…'} bind:value={escrita} rows="2"
      onpaste={aoColar}
      onkeydown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); (e.currentTarget.form as HTMLFormElement).requestSubmit() } }}></textarea>
    <div class="envio">
      <div class="anexar-acoes">
        <button type="button" class="acao-texto" aria-label="Anexar foto ou print" disabled={respondendo || enviandoAnexo} onclick={() => entradaArquivo?.click()}>
          {enviandoAnexo ? 'Enviando foto…' : '+ foto/print'}
        </button>
        <button type="button" class="acao-texto camera" aria-label="Tirar foto com a câmera" disabled={respondendo || enviandoAnexo} onclick={() => entradaCamera?.click()}>
          câmera
        </button>
      </div>
      <span class="suave custo">
        {#if ultimoCusto !== null}Esta resposta: {reais(ultimoCusto)} · {/if}{#if estado}mês: {reais(estado.total_mes)} de {reais(estado.teto)}{/if}
      </span>
      <button class="acao-texto enviar" type="submit" disabled={respondendo || enviandoAnexo || (!escrita.trim() && anexosPendentes.length === 0)}>Enviar<span aria-hidden="true"> ↵</span></button>
    </div>
  </form>
  <div class="pe-do-campo" aria-hidden="true" bind:this={peDoCampo}></div>
</section>

{#if imagemAmpliada}
  <div class="luz" role="dialog" aria-modal="true" aria-label="Imagem enviada" tabindex="-1"
    onclick={(e) => { if (e.target === e.currentTarget) imagemAmpliada = null }} onkeydown={(e) => { if (e.key === 'Escape') imagemAmpliada = null }}>
    <button type="button" class="acao-suave fechar-luz" onclick={() => (imagemAmpliada = null)}>✕ Fechar</button>
    <img src={imagemAmpliada} alt="Resolução enviada ampliada" />
  </div>
{/if}

<style>
  .painel-ia { display: flex; flex-direction: column; gap: 0.6rem; min-height: 0; }
  .painel-ia > * { min-width: 0; }
  header { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; }
  .niveis { display: inline-flex; background: var(--leve); border-radius: 999px; padding: 2px; }
  .niveis button { background: none; border: 0; border-radius: 999px; padding: 0.15rem 0.8rem; font: inherit; font-size: 0.85rem; color: var(--suave); cursor: pointer; }
  .niveis button:hover:not(:disabled), .niveis button.ativo { color: var(--texto); }
  .niveis button.ativo { background: color-mix(in srgb, var(--texto) 11%, transparent); }
  .niveis button:disabled { opacity: 0.5; cursor: default; }
  .mais { margin-left: auto; }
  .conversa { display: flex; flex-direction: column; gap: 0.6rem; overflow-y: auto; max-height: 60vh; }
  .conversa.vazia { display: none; }
  .voce { margin: 0; align-self: flex-end; max-width: 85%; background: var(--leve); padding: 0.45rem 0.7rem; border-radius: 10px; display: grid; gap: 0.4rem; }
  .voce p { margin: 0; white-space: pre-wrap; }
  .miniaturas { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .miniatura { border: 0; padding: 0; background: none; cursor: zoom-in; border-radius: 6px; overflow: hidden; }
  .miniatura img { display: block; max-width: 9rem; max-height: 7rem; object-fit: cover; border-radius: 6px; }
  .agente { line-height: 1.55; overflow-wrap: anywhere; }
  .gravado { display: flex; flex-wrap: wrap; align-items: center; gap: 0.9rem; font-size: 0.88rem; color: var(--ok); }
  .gravado .acao-texto { color: var(--suave); }
  .gravado span { margin-right: auto; }
  .aviso { margin: 0; font-size: 0.85rem; font-style: italic; }
  .anterior { margin: 0; font-size: 0.88rem; display: flex; gap: 0.8rem; align-items: baseline; }
  .alerta { padding: 0.5rem 0; border-top: 1px solid var(--fio); border-bottom: 1px solid var(--fio); display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; align-items: center; }
  .alerta p { margin: 0; flex-basis: 100%; }
  /* o campo e o gasto do mês ficam presos ao pé da coluna: uma resolução longa não os empurra para fora da vista */
  form { display: grid; gap: 0.35rem; position: sticky; bottom: 0; z-index: 1; background: var(--fundo-solto, var(--fundo)); padding: 0.5rem 0 0.4rem; }
  form.preso { background: var(--fundo-preso, var(--fundo)); backdrop-filter: var(--desfoque-preso, none); }
  :global(.gaveta) form, :global(.gaveta) form.preso { background: var(--lateral); backdrop-filter: none; }
  /* marca onde o campo terminaria sem estar preso: fora da vista, o campo está por cima da conversa */
  .pe-do-campo { height: 1px; margin-top: -1px; }
  .oculto { display: none; }
  .pendentes { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .previa-item { position: relative; display: inline-block; }
  .previa-item img { display: block; width: 3.6rem; height: 3.6rem; object-fit: cover; border-radius: 6px; }
  .tirar {
    position: absolute; top: -0.35rem; right: -0.35rem; width: 1.25rem; height: 1.25rem; border: 0; border-radius: 999px;
    background: var(--texto); color: var(--fundo); font-size: 0.7rem; line-height: 1; cursor: pointer;
  }
  .envio { display: flex; flex-wrap: wrap; align-items: center; gap: 0.35rem 0.65rem; }
  .anexar-acoes { display: flex; gap: 0.7rem; font-size: 0.85rem; }
  .camera { display: none; }
  .custo { font-size: 0.78rem; margin-left: auto; }
  .enviar { color: var(--destaque-texto); font-weight: 500; }
  textarea { width: 100%; box-sizing: border-box; resize: vertical; border: 0; border-radius: 8px; padding: 0.5rem 0.7rem; background: var(--leve); color: var(--texto); font: inherit; }

  .luz {
    position: fixed; inset: 0; z-index: 80; background: rgb(10 9 8 / 82%);
    display: grid; place-items: center; padding: 1.5rem;
  }
  .luz img { max-width: 94vw; max-height: 86dvh; border-radius: 8px; object-fit: contain; }
  .fechar-luz { position: fixed; top: 1rem; right: 1rem; }

  @media (hover: none), (pointer: coarse) {
    .camera { display: inline; }
  }
</style>
