// Conversa com o assistente: a resposta chega aos pedaços (uma linha JSON por evento). É o único lugar, além do
// cliente.ts, que chama fetch direto — o cliente comum lê a resposta inteira de uma vez.
import { exigirLogin } from '../estado/auth.svelte'
import { API_BASE, ErroApi, MotorDesligado, requisitar } from './cliente'
import type { AnexoEnviado, PedidoAgente } from './tipos'

export type EventoAgente =
  | { tipo: 'texto'; dados: { texto: string } }
  | { tipo: 'ferramenta'; dados: { nome: string; aviso: string } }
  | { tipo: 'gravado'; dados: { tipo: string; id: number; titulo: string; grupo_id: number } }
  | { tipo: 'confirmar'; dados: { total_mes: number; teto: number } }
  | { tipo: 'erro'; dados: { motivo: string; detalhe: string } }
  | { tipo: 'fim'; dados: { custo_brl: number; total_mes: number } }

export async function enviarAnexo(uid: string, arquivo: File): Promise<AnexoEnviado> {
  const form = new FormData()
  form.append('arquivo', arquivo)
  return requisitar<AnexoEnviado>('POST', `/api/materias/${encodeURIComponent(uid)}/agente/anexos`, form)
}

export async function conversar(uid: string, pedido: PedidoAgente, aoEvento: (e: EventoAgente) => void, sinal?: AbortSignal): Promise<void> {
  let resposta: Response
  try {
    resposta = await fetch(`${API_BASE}/api/materias/${encodeURIComponent(uid)}/agente/mensagem`, {
      method: 'POST', body: JSON.stringify(pedido), headers: { 'content-type': 'application/json' }, signal: sinal,
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') return
    throw new MotorDesligado()
  }
  if (!resposta.ok || !resposta.body) {
    if (resposta.status === 401) exigirLogin()
    let mensagem = `Erro no motor (${resposta.status})`
    try { mensagem = (await resposta.json()).erro ?? mensagem } catch { /* corpo sem JSON */ }
    throw new ErroApi(mensagem, resposta.status)
  }
  const leitor = resposta.body.getReader()
  const decodificador = new TextDecoder()
  let resto = ''
  for (;;) {
    if (sinal?.aborted) {
      void leitor.cancel().catch(() => {})
      return
    }
    let lido: ReadableStreamReadResult<Uint8Array>
    try {
      lido = await leitor.read()
    } catch (e) {
      if (sinal?.aborted) return   // a tela trocou de conversa no meio
      throw e
    }
    const { value, done } = lido
    resto += decodificador.decode(value ?? new Uint8Array(), { stream: !done })
    const linhas = resto.split('\n')
    resto = linhas.pop() ?? ''
    for (const linha of linhas) if (linha.trim()) aoEvento(JSON.parse(linha) as EventoAgente)
    if (done) break
  }
  if (resto.trim()) aoEvento(JSON.parse(resto) as EventoAgente)
}
