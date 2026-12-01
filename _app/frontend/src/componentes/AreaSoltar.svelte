<script lang="ts">
  let { onarquivos, ocupado = false, progresso = '' }: {
    onarquivos: (arquivos: File[]) => void
    ocupado?: boolean
    progresso?: string
  } = $props()

  let sobre = $state(false)
  let colando = $state(false)
  let textoColado = $state('')

  const MIN_TEXTO = 20   // menos que isso é colagem sem querer, não um planejamento
  const EXTENSAO: Record<string, string> = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp' }

  function soltar(e: DragEvent) {
    e.preventDefault()
    sobre = false
    const arquivos = [...(e.dataTransfer?.files ?? [])]
    if (arquivos.length && !ocupado) onarquivos(arquivos)
  }

  function nomeColado(extensao: string): string {
    const d = new Date()
    const p = (n: number) => String(n).padStart(2, '0')
    return `colado-${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}.${extensao}`
  }

  function comoTexto(texto: string): File {
    return new File([texto], nomeColado('txt'), { type: 'text/plain' })
  }

  // Ctrl+V em qualquer ponto da tela: print vira PNG, texto vira .txt. Colar dentro de um campo é edição, não envio.
  function colar(e: ClipboardEvent) {
    const alvo = e.target as HTMLElement | null
    if (ocupado || alvo?.closest?.('input, textarea, select, [contenteditable="true"]')) return
    const imagens = [...(e.clipboardData?.files ?? [])].filter((f) => f.type.startsWith('image/'))
    if (imagens.length) {
      e.preventDefault()
      onarquivos(imagens.map((f) => new File([f], nomeColado(EXTENSAO[f.type] ?? 'png'), { type: f.type })))
      return
    }
    const texto = e.clipboardData?.getData('text/plain')?.trim() ?? ''
    if (texto.length >= MIN_TEXTO) {
      e.preventDefault()
      onarquivos([comoTexto(texto)])
    }
  }

  function enviarTexto() {
    const texto = textoColado.trim()
    if (!texto) return
    onarquivos([comoTexto(texto)])
    textoColado = ''
    colando = false
  }
</script>

<svelte:window onpaste={colar} />

<div
  class="area"
  class:sobre
  role="region"
  aria-label="Soltar arquivos para importar"
  aria-busy={ocupado}
  ondragover={(e) => { e.preventDefault(); sobre = true }}
  ondragleave={() => (sobre = false)}
  ondrop={soltar}
>
  {#if ocupado}<p>{progresso || 'Enviando…'}</p>{/if}
  <!-- o campo fica sempre montado (só desabilitado durante o envio), para não perder a referência entre envios -->
  <p class:oculto={ocupado}>Solte PDFs, fotos ou textos aqui ou <label class="escolher" class:desabilitado={ocupado}>
    escolha arquivos
    <input
      aria-label="Escolher arquivos"
      type="file"
      accept="application/pdf,.pdf,image/jpeg,image/png,image/webp,.txt,text/plain"
      multiple
      disabled={ocupado}
      onchange={(e) => {
        const arquivos = [...(e.currentTarget.files ?? [])]
        e.currentTarget.value = ''
        if (arquivos.length) onarquivos(arquivos)
      }}
    />
  </label></p>
  <p class="suave dica" class:oculto={ocupado}>
    ou cole um print ou um texto (Ctrl+V) ·
    <button class="acao-texto" disabled={ocupado} onclick={() => (colando = !colando)}>Colar texto</button>
  </p>
  {#if colando}
    <div class="colar">
      <label for="texto-colado" class="suave">Texto para importar</label>
      <textarea id="texto-colado" rows="5" bind:value={textoColado} placeholder="Cole aqui o cronograma, o calendário de provas…"></textarea>
      <button class="acao-suave" disabled={!textoColado.trim()} onclick={enviarTexto}>Enviar</button>
    </div>
  {/if}
</div>

<style>
  /* área grande: é o alvo principal da tela */
  .area {
    min-height: 14rem; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.4rem;
    border: 1px dashed color-mix(in srgb, var(--texto) 25%, transparent); border-radius: 6px; padding: 1.4rem; text-align: center; color: var(--suave);
  }
  .area.sobre { border-color: var(--destaque); background: var(--realce); }
  p { margin: 0; }
  .oculto { display: none; }
  .escolher { position: relative; color: var(--texto); text-decoration: underline; text-decoration-color: var(--destaque); text-underline-offset: 3px; cursor: pointer; }
  .desabilitado { opacity: 0.5; }
  input { position: absolute; inset: 0; opacity: 0; cursor: pointer; width: 100%; }
  .dica { font-size: 0.88rem; }
  .colar { display: grid; gap: 0.4rem; width: min(100%, 34rem); text-align: left; }
  textarea { font: inherit; color: var(--texto); background: transparent; border: 1px solid var(--borda); border-radius: 4px; padding: 0.5rem; resize: vertical; }
</style>
