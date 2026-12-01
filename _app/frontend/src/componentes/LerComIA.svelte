<script lang="ts">
  import { requisitar } from '../api/cliente'
  import { NOME_TIPO, propostaVazia } from '../api/proposta'
  import type { EstimativaIA, ImportacaoSaida, LeituraIASaida } from '../api/tipos'
  import { erro } from '../estado/avisos.svelte'

  let { base, imp, onlida, onabrir }: {
    base: string
    imp: ImportacaoSaida
    onlida: (r: LeituraIASaida) => void
    onabrir: (id: number) => void
  } = $props()

  // Livros, listas e slides têm leitores próprios; a IA lê planejamento (programa, calendário, turma) ou o que não tem tipo
  const TIPOS_IA = ['outro', 'programa', 'calendario', 'turma']
  const MOTIVO: Record<string, string> = {
    sem_chave: 'Configure a chave do Gemini',
    grande_demais: 'Arquivo grande demais para a IA',
    teto_atingido: 'O teto do mês foi atingido',
  }

  const reais = (v: number) => `R$ ${v.toFixed(2).replace('.', ',')}`

  let estimativa = $state<EstimativaIA | null>(null)
  let lendo = $state(false)
  let substituir = $state(false)
  let teto = $state<{ total: number; teto: number } | null>(null)
  let aviso = $state('')
  let resultado = $state<LeituraIASaida | null>(null)

  const mostra = $derived(TIPOS_IA.includes(imp.tipo))
  // Sem rascunho (ou sem tipo), a IA é o caminho principal; com rascunho, é uma segunda opinião
  const semRascunho = $derived(imp.tipo === 'outro' || propostaVazia(imp.tipo, imp.proposta) !== null)
  const leitura = $derived(resultado?.importacao?.leitura_ia ?? imp.leitura_ia)
  const avisosLeitura = $derived([...new Set([...(leitura?.avisos ?? []), ...(resultado?.avisos ?? [])])])

  // Outro arquivo da fila: zera o estado e pede a estimativa dele. Depende só do id (derivado): a tela troca o
  // rascunho pelo lido com o mesmo id, e isso não pode apagar os irmãos nem pedir a estimativa de novo.
  const urlEstimativa = $derived(mostra ? `${base}/${imp.id}/estimativa-ia` : null)
  $effect(() => {
    const url = urlEstimativa
    estimativa = null
    resultado = null
    substituir = false
    teto = null
    aviso = ''
    if (url) requisitar<EstimativaIA>('GET', url).then((e) => { if (urlEstimativa === url) estimativa = e }, () => {})
  })

  const pode = $derived(estimativa?.pode ?? true)

  function clicar() {
    if (lendo || !pode) return
    if (semRascunho) void ler(false)
    else substituir = true
  }

  async function ler(confirmado: boolean) {
    if (lendo) return
    const id = imp.id
    substituir = false
    teto = null
    aviso = ''
    lendo = true
    try {
      const r = await requisitar<LeituraIASaida>('POST', `${base}/${id}/ler-com-ia`, {
        tipo: imp.tipo === 'outro' ? null : imp.tipo, confirmado,
      })
      if (r.motivo === 'confirmar' && r.total_mes !== null && r.teto !== null) teto = { total: r.total_mes, teto: r.teto }
      else if (r.motivo) aviso = MOTIVO[r.motivo] ?? r.motivo
      else {
        resultado = r
        onlida(r)
      }
    } catch (e) {
      erro(e)
    } finally {
      lendo = false
    }
  }
</script>

{#if mostra}
  <div class="ler">
    <div class="linha">
      <button class={semRascunho ? 'acao-suave principal' : 'acao-texto secundario'} disabled={lendo || !pode} onclick={clicar}>
        {lendo ? 'Lendo com a IA…' : 'Ler com IA'}
      </button>
      {#if estimativa && !estimativa.pode}
        <span class="suave">{MOTIVO[estimativa.motivo ?? ''] ?? estimativa.motivo}</span>
      {:else if estimativa}
        <span class="suave">≈ {reais(estimativa.custo_estimado_brl)} · {estimativa.paginas} {estimativa.paginas === 1 ? 'página' : 'páginas'}</span>
      {/if}
    </div>

    {#if substituir}
      <div class="alerta" role="alert">
        <p>Substituir o rascunho atual pela leitura da IA?</p>
        <button class="acao-suave" onclick={() => void ler(false)}>Substituir</button>
        <button class="acao-texto" onclick={() => (substituir = false)}>Cancelar</button>
      </div>
    {/if}
    {#if teto}
      {@const t = teto}
      <div class="alerta" role="alert">
        <p>Esta leitura passaria do teto de {reais(t.teto)} no mês (já foram {reais(t.total)}).</p>
        <button class="acao-suave" onclick={() => void ler(true)}>Continuar</button>
        <button class="acao-texto" onclick={() => (teto = null)}>Cancelar</button>
      </div>
    {/if}
    {#if aviso}<p class="suave" role="status">{aviso}</p>{/if}

    {#if leitura}
      <p class="selo">lido pela IA · {leitura.modelo} · {reais(leitura.custo_brl)}</p>
      {#if leitura.observacoes}<p class="suave nota">{leitura.observacoes}</p>{/if}
      {#if avisosLeitura.length}
        <ul class="avisos">{#each avisosLeitura as a (a)}<li>{a}</li>{/each}</ul>
      {/if}
    {/if}
    {#if resultado?.irmas.length}
      <p class="irmas suave">Também criado:
        {#each resultado.irmas as irma (irma.id)}
          <button class="acao-texto" onclick={() => onabrir(irma.id)}>{NOME_TIPO[irma.tipo] ?? irma.tipo}</button>
        {/each}
      </p>
    {/if}
  </div>
{/if}

<style>
  .ler { display: grid; gap: 0.35rem; margin: 0.4rem 0 0.8rem; }
  .linha { display: flex; flex-wrap: wrap; gap: 0.4rem 0.9rem; align-items: baseline; }
  .linha .suave { font-size: 0.85rem; }
  p { margin: 0; }
  .selo { font-size: 0.78rem; color: var(--suave); letter-spacing: 0.02em; }
  .nota { font-size: 0.88rem; }
  .avisos { margin: 0; padding-left: 1.1rem; font-size: 0.85rem; color: var(--dub-texto); }
  .irmas { display: flex; flex-wrap: wrap; gap: 0.3rem 0.8rem; align-items: baseline; font-size: 0.88rem; }
  .alerta { padding: 0.5rem 0; border-top: 1px solid var(--fio); border-bottom: 1px solid var(--fio); display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; align-items: center; }
  .alerta p { flex-basis: 100%; }
</style>
