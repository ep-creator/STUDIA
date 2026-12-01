<script lang="ts">
  import { API_BASE, requisitar, urlArquivo } from '../api/cliente'
  import type { FonteResumo, SecaoLivro } from '../api/tipos'
  import { erro } from '../estado/avisos.svelte'
  import Seletor from './Seletor.svelte'

  let { uid, fonte, paginaInicial = 1 }: { uid: string; fonte: FonteResumo; paginaInicial?: number } = $props()

  function detectarMovel(): boolean {
    if (typeof navigator === 'undefined') return false
    if (/Android|iPhone|iPad|iPod/i.test(navigator.userAgent)) return true
    return typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches && window.innerWidth <= 1024
  }

  let secoes = $state<SecaoLivro[]>([])
  // svelte-ignore state_referenced_locally
  let pagina = $state(paginaInicial)
  let modoImagem = $state(detectarMovel())

  $effect(() => {
    secoes = []
    if (fonte.tipo !== 'livro') return
    requisitar<SecaoLivro[]>('GET', `/api/materias/${uid}/fontes/${fonte.id}/secoes`).then((s) => (secoes = s), erro)
  })

  // Fotos e textos entram pela importação com IA: não são PDF, então nada de páginas nem visor de PDF
  const extensao = $derived((fonte.caminho.match(/\.[^./]+$/)?.[0] ?? '').toLowerCase())
  const imagem = $derived(['.png', '.jpg', '.jpeg', '.webp'].includes(extensao))
  const texto = $derived(extensao === '.txt')
  const totalPaginas = $derived(fonte.paginas ?? null)
  const srcPagina = $derived(`${API_BASE}/api/materias/${encodeURIComponent(uid)}/fontes/${fonte.id}/pagina/${pagina}`)
</script>

{#if imagem}
  <div class="folha"><img class="pagina-img" src={urlArquivo(uid, fonte.caminho)} alt={fonte.titulo || fonte.caminho} /></div>
{:else if texto}
  <p class="suave">Texto colado ou enviado · <a class="acao-texto" href={urlArquivo(uid, fonte.caminho)} target="_blank" rel="noopener">abrir</a></p>
{:else}
<div class="pdf">
  <div class="barra-pdf">
    {#if secoes.length}
      <div class="sumario">
        <span class="rotulo">Seção</span>
        <Seletor rotulo="Seção do livro" valor={String(pagina)} onmudar={(v) => (pagina = Number(v))}
          opcoes={[{ valor: '1', rotulo: 'Início do livro' }, ...secoes.map((s) => ({ valor: String(s.pagina_pdf_ini), rotulo: `${' '.repeat(Math.max(0, s.nivel - 1))}${s.codigo} ${s.titulo}`, detalhe: `p. ${s.pagina_pdf_ini}` }))]} />
      </div>
    {/if}
    <div class="controles-pdf">
      <button class="acao-texto" onclick={() => (modoImagem = !modoImagem)}>
        {modoImagem ? 'Ver PDF nativo' : 'Ver como páginas'}
      </button>
      <a class="acao-texto" href={urlArquivo(uid, fonte.caminho, pagina)} target="_blank" rel="noopener">Abrir em outra aba ↗</a>
    </div>
  </div>

  {#if modoImagem}
    <div class="navegar-pagina">
      <button class="acao-suave" disabled={pagina <= 1} onclick={() => (pagina = Math.max(1, pagina - 1))}>‹ Anterior</button>
      <span class="suave">p. {pagina}{totalPaginas ? ` de ${totalPaginas}` : ''}</span>
      <button class="acao-suave" disabled={totalPaginas !== null && pagina >= totalPaginas} onclick={() => (pagina = pagina + 1)}>Próxima ›</button>
    </div>
    <div class="folha">
      <img class="pagina-img" src={srcPagina} alt={`${fonte.titulo || fonte.caminho}, página ${pagina}`} />
    </div>
  {:else}
    {#key pagina}
      <iframe title={`PDF: ${fonte.titulo || fonte.caminho}`} src={urlArquivo(uid, fonte.caminho, pagina)}></iframe>
    {/key}
  {/if}
</div>
{/if}

<style>
  .pdf { display: grid; gap: 0.6rem; }
  .barra-pdf { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem 1rem; }
  .sumario { display: flex; gap: 0.5rem; align-items: center; min-width: 0; flex: 1 1 16rem; }
  .controles-pdf { display: flex; flex-wrap: wrap; gap: 0.6rem 1.1rem; font-size: 0.88rem; }
  .navegar-pagina { display: flex; align-items: center; gap: 0.9rem; font-variant-numeric: tabular-nums; }
  .folha { background: #f7f1e6; border-radius: var(--raio); padding: 0.4rem; overflow-x: auto; }
  .pagina-img { display: block; max-width: 100%; height: auto; margin: 0 auto; mix-blend-mode: multiply; }
  :global([data-tema='editorial-escuro']) .folha { filter: brightness(0.94); }
  iframe { width: 100%; height: 78vh; border: 1px solid var(--borda); border-radius: var(--raio); background: #fff; }
</style>
