<script lang="ts">
  // A questão aberta em Praticar: o enunciado primeiro, depois a marcação e o passo para a próxima; embaixo, uma só
  // área de ajuda em abas (IA, resposta do livro, resolução, fórmulas). O enunciado do livro aparece como a própria
  // página do PDF: o texto extraído de um livro de cálculo sai quebrado (∭ vira "xxx", √ vira "s", colunas se misturam)
  // e não dá para confiar nele. A resolução continua escondida até a aba ser aberta.
  import type { Snippet } from 'svelte'
  import { API_BASE, requisitar, urlArquivo } from '../api/cliente'
  import { caminhoDaFonte } from '../estado/fontes'
  import { codigoQuebravel, semTituloRepetido } from '../apresentacao'
  import type { Documento, DocumentoComCorpo, ExercicioLivro, Formula, SecaoVinculada } from '../api/tipos'
  import { erro } from '../estado/avisos.svelte'
  import { SIMBOLO, type Marca } from '../estado/marcacoes.svelte'
  import { renderizarFormula } from '../markdown'
  import PainelIA from './PainelIA.svelte'
  import Markdown from './Markdown.svelte'

  type ListaDetalhe = { codigo: string; titulo: string; fonte_id: number | null }
  type QuestaoDetalhe = { id: number; rotulo: string; enunciado_md?: string; pagina_pdf?: number | null; linha?: number }

  let { uid, lista, questao, marca, secao, resolucao = null, resumo = null, hrefResumo = '', formulas = [], ehProva = false, abaixoDoTitulo, onproximaAFazer, onmarcar, onproxima, onanterior, rotuloProxima = 'Próxima ›' }: {
    uid: string
    lista: ListaDetalhe
    questao: QuestaoDetalhe
    marca: Marca
    secao: SecaoVinculada | null
    resolucao?: Documento | null
    resumo?: Documento | null   // o resumo da seção da lista: abre numa aba, para consultar sem sair da questão
    hrefResumo?: string         // o mesmo resumo na Biblioteca (para ler inteiro, com a largura toda)
    formulas?: Formula[]
    ehProva?: boolean
    abaixoDoTitulo?: Snippet   // metadados da questão logo sob o título (os tópicos da prova antiga)
    onmarcar: (questaoId: number, marca: Marca) => void
    onproxima?: () => void
    onanterior?: () => void
    onproximaAFazer?: () => void   // tecla N (prova antiga): também funciona com a questão ampliada
    rotuloProxima?: string   // no fim da sessão: "Voltar às que faltam ›"
  } = $props()

  const NOMES: Record<string, string> = { ok: 'Acertei', err: 'Errei', dub: 'Dúvida' }
  type Aba = 'ajuda' | 'resposta' | 'resolucao' | 'resumo' | 'formulas'
  let aba = $state<Aba>('ajuda')

  // trocar de questão volta para a ajuda e esconde de novo a resolução
  let corpo = $state<string | null>(null)
  $effect(() => {
    void questao.id
    aba = 'ajuda'
    corpo = null
  })

  // Lista "14.1" questão "22" é o exercício 22 da seção 14.1 do livro: o índice tem o enunciado original e a resposta
  let doLivro = $state<ExercicioLivro | null>(null)
  let procurandoLivro = $state(false)   // enquanto procura, uma linha já ocupa o lugar (a tela não pula)
  $effect(() => {
    const q = questao, s = secao, codigo = lista.codigo
    doLivro = null
    procurandoLivro = false
    if (!s || s.codigo !== codigo || !/^\d+$/.test(q.rotulo)) return
    procurandoLivro = true
    requisitar<ExercicioLivro>('GET', `/api/materias/${uid}/secoes/${s.secao_id}/exercicios/${q.rotulo}`)
      .then((e) => { if (questao.id === q.id) doLivro = e }, () => {}) // 404: não está no índice
      .finally(() => { if (questao.id === q.id) procurandoLivro = false })
  })

  // o texto do resumo: lido ao abrir a aba e guardado enquanto o resumo for o mesmo (questões da mesma seção)
  let corpoResumo = $state<string | null>(null)
  $effect(() => {
    void resumo?.id
    corpoResumo = null
  })

  async function abrir(nova: Aba) {
    aba = nova
    if (nova === 'resumo' && resumo && corpoResumo === null) {
      try {
        corpoResumo = (await requisitar<DocumentoComCorpo>('GET', `/api/materias/${uid}/documentos/${resumo.id}`)).corpo
      } catch (e) {
        aba = 'ajuda'
        erro(e)
      }
      return
    }
    if (nova !== 'resolucao' || corpo !== null || !resolucao) return
    try {
      corpo = (await requisitar<DocumentoComCorpo>('GET', `/api/materias/${uid}/documentos/${resolucao.id}`)).corpo
    } catch (e) {
      aba = 'ajuda'
      erro(e)
    }
  }

  // "[Sessão S4] Calcule…": o prefixo veio do material da turma e só atrapalha a leitura
  const enunciado = $derived((questao.enunciado_md ?? '').replace(/^\s*(?:\*\*|__)?\[[^\]]*Sessão[^\]]*\](?:\*\*|__)?\s*/, ''))
  const paginaLivro = $derived(doLivro?.exercicio.pagina && secao ? doLivro.exercicio.pagina : null)
  const paginaResposta = $derived(doLivro?.resposta?.pagina ?? null)
  // O exercício recortado da página (o motor acha o rótulo "13." e corta até o seguinte): é o enunciado de verdade, sem
  // procurar numa página cheia. Sem recorte (rótulo não achado com segurança), a página inteira no lugar.
  let semRecorte = $state(false)
  let semRecorteResposta = $state(false)
  $effect(() => {
    void questao.id
    semRecorte = false
    semRecorteResposta = false
  })
  // Questão de lista da turma (não é exercício do livro): o enunciado é o recorte do PDF da lista. O texto guardado é um
  // resumo digitado (às vezes sem os dados da questão); ele fica no lugar só enquanto não há recorte.
  const daLista = $derived(lista.fonte_id !== null && !(secao && secao.codigo === lista.codigo && /^\d+$/.test(questao.rotulo)))
  let recorteLista = $state<'tentando' | 'ok' | 'falhou'>('tentando')
  let pdfDaLista = $state<string | null>(null)
  $effect(() => {
    void questao.id
    recorteLista = 'tentando'
  })
  $effect(() => {
    const fonteId = lista.fonte_id
    pdfDaLista = null
    if (fonteId === null) return
    void caminhoDaFonte(uid, fonteId).then((c) => { if (lista.fonte_id === fonteId) pdfDaLista = c })
  })

  const recorte = (parte: 'exercicio' | 'resposta') =>
    `${API_BASE}/api/materias/${encodeURIComponent(uid)}/secoes/${secao!.secao_id}/exercicios/${questao.rotulo}/recorte${parte === 'resposta' ? '?parte=resposta' : ''}`
  // A imagem vem em 3× para ficar nítida. Na tela, em 2× o tamanho do papel (o texto corrido fica perto do da página);
  // um exercício de uma linha só (uma integral com os limites miúdos) vai a 2,5×, para os limites darem para ler.
  // prova: tocar no recorte abre a questão grande, por cima da página (no celular a folha inteira fica pequena)
  let ampliada = $state(false)
  let dobrada = $state(false)   // na ampliação: toque alterna entre caber na tela e o dobro
  let caixaAmpliada = $state<HTMLElement>()
  let botaoAmpliar = $state<HTMLElement>()
  function fecharAmpliada() {
    ampliada = false
    botaoAmpliar?.focus()   // o foco volta para a questão, não para o começo da página
  }
  const TECLA_MARCA: Record<string, Marca> = { '1': 'ok', '2': 'err', '3': 'dub', '0': null }
  $effect(() => { void questao.id; dobrada = false })
  $effect(() => { if (ampliada) caixaAmpliada?.focus() })

  const noTamanho = (e: Event) => {
    const img = e.currentTarget as HTMLImageElement
    const fator = img.naturalHeight / 1.5 < 56 ? 1.2 : 1.5
    img.style.width = `${Math.round(img.naturalWidth / fator)}px`
  }

  // só a página, na largura da coluna: sem a barra e a coluna de miniaturas do leitor de PDF do navegador
  const pdf = (pagina: number) => `${urlArquivo(uid, secao!.caminho, pagina)}&toolbar=0&navpanes=0&view=FitH`
  const paginaImagem = (pagina: number, fonteId = secao!.fonte_id) => `${API_BASE}/api/materias/${encodeURIComponent(uid)}/fontes/${fonteId}/pagina/${pagina}`
  const ehMovel = typeof navigator !== 'undefined' && (/Android|iPhone|iPad|iPod/i.test(navigator.userAgent)
    || (typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches && window.innerWidth <= 1024))

  const abas = $derived.by(() => {
    const lista: [Aba, string][] = [['ajuda', 'Ajuda da IA']]
    if (doLivro?.resposta) lista.push(['resposta', 'Resposta do livro'])
    if (resolucao) lista.push(['resolucao', resolucao.origem === 'agente' ? 'Resolução da IA' : 'Sua resolução'])
    if (resumo) lista.push(['resumo', 'Resumo'])
    if (formulas.length) lista.push(['formulas', `Fórmulas (${formulas.length})`])
    return lista
  })
</script>

<aside class="detalhe" aria-label="Questão selecionada">
  <header class="cabeca">
    <h2>{codigoQuebravel(lista.codigo)} #{questao.rotulo}</h2>
    <span class="suave">{lista.titulo !== lista.codigo ? lista.titulo : ''}{questao.linha === 2 ? `${lista.titulo !== lista.codigo ? ' · ' : ''}reforço` : ''}</span>
    {#if onanterior || onproxima}
      <span class="passos">
        {#if onanterior}<button class="acao-texto" onclick={onanterior}>‹ Anterior</button>{/if}
        {#if onproxima}<button class="acao-texto" onclick={onproxima}>{rotuloProxima}</button>{/if}
      </span>
    {/if}
  </header>
  {#if abaixoDoTitulo}{@render abaixoDoTitulo()}{/if}

  <div class="enunciado">
    {#if daLista && recorteLista !== 'falhou'}
      <figure class="recorte" class:carregando={recorteLista === 'tentando'} class:prova={ehProva}>
        {#key questao.id}
          {#if ehProva}
            <button type="button" class="papel ampliavel" title="Ampliar" bind:this={botaoAmpliar} onclick={() => (ampliada = true)}><img src={`${API_BASE}/api/materias/${encodeURIComponent(uid)}/questoes/${questao.id}/recorte`}
              alt={`Questão ${questao.rotulo} da ${lista.titulo}, recortada do PDF da prova${enunciado ? `: ${enunciado}` : ''}`}
              onload={(e) => { noTamanho(e); recorteLista = 'ok' }} onerror={() => (recorteLista = 'falhou')} /></button>
          {:else}
          <span class="papel"><img src={`${API_BASE}/api/materias/${encodeURIComponent(uid)}/questoes/${questao.id}/recorte`}
            alt={`Questão ${questao.rotulo} da ${lista.titulo}, recortada do PDF da lista${enunciado ? `: ${enunciado}` : ''}`}
            onload={(e) => { noTamanho(e); recorteLista = 'ok' }} onerror={() => (recorteLista = 'falhou')} /></span>
          {/if}
        {/key}
        {#if pdfDaLista}
          <figcaption class="suave">{ehProva ? 'Prova' : 'Lista'} ·
            {#if ehProva}<button type="button" class="acao-texto" onclick={() => (ampliada = true)}>ampliar</button> ·{/if}
            <a class="acao-texto" href={urlArquivo(uid, pdfDaLista)} target="_blank" rel="noopener">{ehProva ? 'prova inteira ↗' : 'lista inteira ↗'}</a></figcaption>
        {/if}
      </figure>
      {#if ampliada}
        <div class="ampliada" role="dialog" aria-modal="true" aria-label={`Questão ${lista.codigo} #${questao.rotulo} ampliada`} tabindex="-1"
          bind:this={caixaAmpliada} onkeydown={(e) => {
            if (e.key === 'Escape') { e.stopPropagation(); fecharAmpliada() }
            else if (e.key in TECLA_MARCA && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); e.stopPropagation(); onmarcar(questao.id, TECLA_MARCA[e.key]) }
            else if (e.key.toLowerCase() === 'n' && onproximaAFazer) { e.preventDefault(); e.stopPropagation(); onproximaAFazer() }
            else if (e.key === 'ArrowRight' && onproxima) { e.preventDefault(); e.stopPropagation(); onproxima() }
            else if (e.key === 'ArrowLeft' && onanterior) { e.preventDefault(); e.stopPropagation(); onanterior() }
          }}>
          <div class="barra-ampliada">
            <span class="suave codigo-ampliada"><span class="so-largo">{lista.codigo} </span>#{questao.rotulo}</span>
            <span class="marcas-ampliada" role="group" aria-label="Marcar">
              {#each ['ok', 'err', 'dub'] as const as m (m)}
                <button type="button" class="marca-ampliada {m}" class:marcada={marca === m} aria-pressed={marca === m}
                  title={NOMES[m]} onclick={() => onmarcar(questao.id, marca === m ? null : m)}>{SIMBOLO[m]}</button>
              {/each}
            </span>
            {#if onanterior}<button type="button" class="acao-texto" aria-label="Anterior" onclick={onanterior}>‹</button>{/if}
            {#if onproxima}<button type="button" class="acao-texto" aria-label="Próxima" onclick={onproxima}>›</button>{/if}
            <button type="button" class="acao-texto fechar-ampliada" onclick={fecharAmpliada}>Fechar<kbd class="tecla-esc">Esc</kbd></button>
          </div>
          <button type="button" class="folha-ampliada" class:dobrada title={dobrada ? 'Caber na tela' : 'Ampliar mais'} onclick={() => (dobrada = !dobrada)}>
            {#key questao.id}<img src={`${API_BASE}/api/materias/${encodeURIComponent(uid)}/questoes/${questao.id}/recorte`}
              alt={`Questão ${questao.rotulo} da ${lista.titulo}, ampliada`} />{/key}
          </button>
        </div>
      {/if}
    {:else if ehProva && daLista && lista.fonte_id !== null}
      {#if enunciado}<Markdown texto={enunciado} />{/if}
      <div class="folha-pagina"><img src={paginaImagem(questao.pagina_pdf ?? 1, lista.fonte_id)} alt={`Página ${questao.pagina_pdf ?? 1} da prova ${lista.codigo}`} /></div>
      {#if pdfDaLista}
        <p class="suave origem"><a class="acao-texto" href={urlArquivo(uid, pdfDaLista, questao.pagina_pdf ?? undefined)} target="_blank" rel="noopener">Abrir prova (PDF) ↗</a></p>
      {/if}
    {:else if enunciado}
      <Markdown texto={enunciado} />
      {#if daLista && pdfDaLista}
        <p class="suave origem"><a class="acao-texto" href={urlArquivo(uid, pdfDaLista)} target="_blank" rel="noopener">Ver na lista (PDF) ↗</a></p>
      {/if}
    {:else if !doLivro && !procurandoLivro}
      <p class="suave">Exercício do livro{secao ? `: seção ${secao.codigo}` : ''}.</p>
    {/if}
    {#if paginaLivro && !semRecorte}
      <figure class="recorte">
        {#key questao.id}
          <span class="papel"><img src={recorte('exercicio')} alt={`Exercício ${questao.rotulo} do livro, recortado da página ${paginaLivro}`}
            onload={noTamanho} onerror={() => (semRecorte = true)} /></span>
        {/key}
        <figcaption class="suave">
          Livro · p. {paginaLivro} · <a class="acao-texto" href={urlArquivo(uid, secao!.caminho, paginaLivro)} target="_blank" rel="noopener">página inteira ↗</a>
        </figcaption>
      </figure>
    {:else if paginaLivro}
      <div class="do-livro">
        <span class="rotulo">Exercício {questao.rotulo} no livro · p. {paginaLivro}</span>
        <a class="acao-texto" href={urlArquivo(uid, secao!.caminho, paginaLivro)} target="_blank" rel="noopener">Abrir em outra aba ↗</a>
        {#if ehMovel}
          <div class="folha-pagina"><img src={paginaImagem(paginaLivro)} alt={`Página ${paginaLivro} do livro, com o exercício ${questao.rotulo}`} /></div>
        {:else}
          {#key paginaLivro}
            <iframe class="pagina" title={`Página ${paginaLivro} do livro, com o exercício ${questao.rotulo}`} src={pdf(paginaLivro)}></iframe>
          {/key}
        {/if}
      </div>
    {:else if procurandoLivro}
      <p class="suave procurando">Procurando o exercício no livro…</p>
    {/if}
  </div>

  <div class="marcas" role="group" aria-label="Marcar questão">
    {#each ['ok', 'err', 'dub'] as m (m)}
      <button class="marca {m}" aria-pressed={marca === m} onclick={() => onmarcar(questao.id, marca === m ? null : (m as Marca))}>
        {SIMBOLO[m]} {NOMES[m]}
      </button>
    {/each}
    <span class="teclas suave" aria-hidden="true"><kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> marcam · <kbd>0</kbd> limpa · <kbd>N</kbd> próxima a fazer</span>
  </div>

  <div class="abas" role="tablist" aria-label="Ajuda para a questão">
    {#each abas as [a, nome] (a)}
      <button role="tab" id={`aba-${a}`} aria-selected={aba === a} aria-controls={`painel-${a}`} class:ativa={aba === a}
        onclick={() => void abrir(a)}>{nome}</button>
    {/each}
  </div>

  <!-- a IA fica montada (escondida) para uma resposta em andamento não ser cortada ao trocar de aba -->
  <div role="tabpanel" id="painel-ajuda" aria-labelledby="aba-ajuda" hidden={aba !== 'ajuda'}>
    <PainelIA {uid} alvo={`questao:${questao.id}`} papel="tutor" atalhos={resolucao ? ['N1', 'N2', 'N3'] : ['N1', 'N2', 'N3', 'N4']} />
  </div>
  {#if aba === 'resposta' && doLivro?.resposta}
    <div role="tabpanel" id="painel-resposta" aria-labelledby="aba-resposta" class="texto livro">
      {#if paginaResposta && secao && !semRecorteResposta}
        <figure class="recorte">
          <span class="papel"><img src={recorte('resposta')} alt={`Resposta do exercício ${questao.rotulo}, recortada da página ${paginaResposta} do livro`}
            onload={noTamanho} onerror={() => (semRecorteResposta = true)} /></span>
          <figcaption class="suave">Respostas do livro · p. {paginaResposta} · <a class="acao-texto" href={urlArquivo(uid, secao.caminho, paginaResposta)} target="_blank" rel="noopener">página inteira ↗</a></figcaption>
        </figure>
      {:else if paginaResposta && secao}
        <span class="suave">Respostas do livro · p. {paginaResposta} (procure o {questao.rotulo})</span>
        {#if ehMovel}
          <div class="folha-pagina"><img src={paginaImagem(paginaResposta)} alt={`Página ${paginaResposta} das respostas do livro`} /></div>
        {:else}
          <iframe class="pagina" title={`Página ${paginaResposta} das respostas do livro`} src={pdf(paginaResposta)}></iframe>
        {/if}
      {:else}
        <p>{doLivro.resposta.trecho}</p>
      {/if}
    </div>
  {:else if aba === 'resolucao' && resolucao}
    <div role="tabpanel" id="painel-resolucao" aria-labelledby="aba-resolucao" class="texto">
      {#if corpo === null}<p class="suave">Carregando…</p>{:else}<Markdown texto={corpo} contas />{/if}
    </div>
  {:else if aba === 'resumo' && resumo}
    <div role="tabpanel" id="painel-resumo" aria-labelledby="aba-resumo" class="texto resumo">
      {#if corpoResumo === null}<p class="suave">Carregando…</p>{:else}
        <p class="suave origem">{resumo.titulo} · <a class="acao-texto" href={hrefResumo}>abrir na Biblioteca</a></p>
        <Markdown texto={semTituloRepetido(corpoResumo, resumo.titulo)} rebaixar={2} />
      {/if}
    </div>
  {:else if aba === 'formulas'}
    <div role="tabpanel" id="painel-formulas" aria-labelledby="aba-formulas" class="texto formulas">
      {#each formulas as f (f.id)}
        <div class="formula">
          <h3>{f.titulo}</h3>
          <div class="tex">{@html renderizarFormula(f.corpo_tex)}</div>
          {#if f.notas_md}<div class="suave"><Markdown texto={f.notas_md} /></div>{/if}
        </div>
      {/each}
    </div>
  {/if}
</aside>

<style>
  .detalhe { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1rem; align-content: start; min-width: 0; }
  .cabeca { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 1rem; }
  h2 { font-size: 1.6rem; margin: 0; font-variant-numeric: tabular-nums; min-width: 0; overflow-wrap: anywhere; }
  .passos { margin-left: auto; display: flex; gap: 1.2rem; font-size: 0.92rem; }
  /* o enunciado é o que se lê primeiro: um passo acima do texto da página */
  .enunciado { font-size: 1.12rem; line-height: 1.6; max-width: 46rem; }
  .enunciado :global(p:last-child) { margin-bottom: 0; }

  /* Marcação em texto: a marcada fica na cor da marca e sublinhada; clicar de novo desmarca */
  .marcas { display: flex; flex-wrap: wrap; gap: 1.4rem; }
  .marca { background: none; border: 0; padding: 0 0 2px; font: inherit; color: var(--suave); cursor: pointer; border-bottom: 1.5px solid transparent; }
  .marca:hover { color: var(--texto); }
  .teclas { margin-left: auto; font-size: 0.85rem; align-self: center; }
  .teclas kbd { font-family: var(--fonte-texto); font-size: 0.8rem; padding: 0 0.3rem; border-radius: 4px; background: var(--leve); }
  .marca[aria-pressed='true'] { font-weight: 500; }
  .marca[aria-pressed='true'].ok { color: var(--ok); border-bottom-color: var(--ok); }
  .marca[aria-pressed='true'].err { color: var(--err); border-bottom-color: var(--err); }
  .marca[aria-pressed='true'].dub { color: var(--dub-texto); border-bottom-color: var(--dub); }

  .abas { display: flex; flex-wrap: wrap; gap: 0.4rem 1.4rem; padding-top: 0.9rem; border-top: 1px solid var(--fio); }
  .abas button { background: none; border: 0; padding: 0 0 2px; font: inherit; font-size: 0.95rem; color: var(--suave); border-bottom: 1.5px solid transparent; cursor: pointer; }
  .abas button:hover:not(:disabled) { color: var(--texto); }
  .abas button.ativa { color: var(--texto); border-bottom-color: var(--destaque); }

  .texto { line-height: 1.6; min-width: 0; overflow-wrap: anywhere; }
  /* títulos das resoluções antigas vêm grandes (# …): aqui ficam no tamanho do texto */
  .texto :global(h1) { font-size: 1.15rem; margin: 0 0 0.5rem; }
  .texto :global(h2), .texto :global(h3) { font-size: 1rem; margin: 0.9rem 0 0.35rem; }
  .livro { display: grid; gap: 0.6rem; white-space: pre-line; }
  /* o enunciado original do livro, logo abaixo do resumo da questão */
  /* o recorte é um pedaço de papel do livro sobre a mesa: fundo de papel nos dois temas (no escuro, um pouco
     mais apagado), a tinta do livro por cima (multiply some com o branco da imagem) */
  .recorte { margin: 0.8rem 0 0; display: grid; gap: 0.35rem; justify-items: start; }
  .papel { display: block; max-width: 100%; padding: 0.7rem 0.9rem; border-radius: var(--raio); background: #f7f1e6; isolation: isolate; box-sizing: border-box; }
  .papel img { display: block; max-width: 100%; height: auto; mix-blend-mode: multiply; }
  :global([data-tema='editorial-escuro']) .papel { filter: brightness(0.94); }
  .recorte.carregando { min-height: 3rem; }
  .ampliavel { border: 0; font: inherit; cursor: zoom-in; text-align: left; }
  /* prova no celular: na largura da tela (o tamanho natural passaria de 1000px); para ler, toca e amplia */
  @media (max-width: 640px) {
    .recorte.prova { justify-items: stretch; }
    .recorte.prova .papel img { width: 100% !important; max-width: 100%; }
  }
  /* a questão grande: cabe na largura da tela (sem rolar de lado); um toque dobra, para os detalhes */
  .ampliada { position: fixed; inset: 0; z-index: 60; overflow: auto; padding: 0.8rem; background: color-mix(in srgb, var(--fundo) 94%, black);
    display: grid; align-content: start; justify-items: center; gap: 0.6rem; outline: none; }
  /* a barra fica presa à tela (não à folha): no dobro, "Fechar" continua à vista */
  .barra-ampliada { position: sticky; top: -0.8rem; left: 0; z-index: 1; width: min(62rem, calc(100vw - 1.6rem)); display: flex; align-items: center; gap: 0.9rem;
    padding: 0.5rem 0; background: color-mix(in srgb, var(--fundo) 94%, black); }
  .barra-ampliada .acao-texto { font-size: 1.05rem; min-width: 2rem; min-height: 2.6rem; }
  .codigo-ampliada { white-space: nowrap; }
  .marcas-ampliada { display: inline-flex; gap: 0.2rem; }
  .marca-ampliada { min-width: 2rem; padding: 0.15rem 0.4rem; border: 0; border-bottom: 1.5px solid transparent; background: none; font: inherit; color: var(--suave); cursor: pointer; }
  .marca-ampliada.ok.marcada { color: var(--ok); border-bottom-color: var(--ok); }
  .marca-ampliada.err.marcada { color: var(--err); border-bottom-color: var(--err); }
  .marca-ampliada.dub.marcada { color: var(--dub-texto); border-bottom-color: var(--dub); }
  .fechar-ampliada { margin-left: auto; }
  .tecla-esc { margin-left: 0.4rem; font: inherit; font-size: 0.72rem; padding: 0 0.3rem; border-radius: 4px; background: var(--leve); }
  @media (hover: none), (pointer: coarse) { .tecla-esc { display: none; } }
  .folha-ampliada { width: min(62rem, 100%); padding: 0.8rem 1rem; border: 0; border-radius: var(--raio); background: #f7f1e6; cursor: zoom-in; }
  .folha-ampliada img { display: block; width: 100%; height: auto; mix-blend-mode: multiply; }
  .folha-ampliada.dobrada { width: auto; justify-self: start; cursor: zoom-out; }
  .folha-ampliada.dobrada img { width: 200vw; max-width: 124rem; }
  /* no celular "caber na tela" não amplia nada: abre em ~1,8× (rola de lado) e o toque vai a ~3× */
  @media (max-width: 640px) {
    .ampliada { justify-items: start; }
    .folha-ampliada { width: auto; justify-self: start; }
    .folha-ampliada img { width: 180vw; }
    .folha-ampliada.dobrada img { width: 300vw; }
    .barra-ampliada { position: fixed; top: 0; left: 0; width: 100vw; padding: 0.5rem 0.8rem; box-sizing: border-box; gap: 0.6rem; }
    .so-largo { display: none; }
    .ampliada { padding-top: 3.2rem; }
  }
  .origem { margin: 0.4rem 0 0; font-size: 0.85rem; }
  .recorte figcaption { font-size: 0.85rem; }
  .do-livro { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0.4rem 1rem; align-items: baseline; margin-top: 0.8rem; font-size: 1rem; }
  .do-livro .acao-texto { font-size: 0.88rem; }
  /* a página do livro, no lugar do texto extraído: é onde o exercício está escrito direito */
  .pagina { grid-column: 1 / -1; width: 100%; height: min(34rem, 47vh); border: 1px solid var(--fio); border-radius: var(--raio); background: #fff; }
  .folha-pagina { grid-column: 1 / -1; background: #f7f1e6; border-radius: var(--raio); padding: 0.4rem; }
  .folha-pagina img { display: block; max-width: 100%; height: auto; mix-blend-mode: multiply; }
  :global([data-tema='editorial-escuro']) .folha-pagina { filter: brightness(0.94); }
  .procurando { margin: 0.8rem 0 0; font-size: 0.9rem; }
  .livro p { margin: 0; }
  .formula { padding: 0.5rem 0; border-top: 1px solid var(--fio); }
  .formula:first-child { border-top: 0; padding-top: 0; }
  .formula h3 { margin: 0 0 0.3rem; font-family: var(--fonte-texto); font-weight: 500; font-size: 0.95rem; }
  .tex { overflow-x: auto; }
  a.acao-texto { justify-self: start; }

  @media (hover: none), (pointer: coarse) {
    .teclas { display: none; }
    .marca { padding: 0.35rem 0.25rem; }
  }
  @media (max-width: 720px) {
    .teclas { display: none; }
    .abas { flex-wrap: nowrap; overflow-x: auto; padding-bottom: 0.2rem; }
    .abas button { white-space: nowrap; }
  }
</style>
