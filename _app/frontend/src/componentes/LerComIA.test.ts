import { render, screen, waitFor } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { ImportacaoSaida } from '../api/tipos'
import LerComIA from './LerComIA.svelte'

const BASE = '/api/materias/calc2/importacoes'
const RAPIDO = 5   // ms entre as consultas nos testes (na tela, 2 s)

function imp(tipo: string, proposta: Record<string, unknown> = {}, extra: Partial<ImportacaoSaida> = {}): ImportacaoSaida {
  return { id: 5, fonte_id: 1, tipo, estado: 'proposta', proposta, criada_em: '2026-12-01T10:00:00', confirmada_em: null,
    pendencias: 1, leitura_ia: null, ...extra }
}

const VAZIO = { observacao: 'Use "Ler com IA" para extrair o planejamento.', revisar: true }
const CALENDARIO = { ano: 2026, unidades: [{ numero: 1, aulas: [{ data: '2026-09-01' }], prova: null }], eventos: [], revisar: false }
const LIDA = imp('calendario', CALENDARIO, {
  leitura_ia: { modelo: 'gemini-3.8-flash', custo_brl: 0.03, lida_em: '2026-12-01T10:01:00', observacoes: 'Documento da Área II.', avisos: ['1 data fora do semestre'] },
})

type Rota = (url: string, init: RequestInit) => [number, unknown] | Promise<[number, unknown]> | undefined

function motor(...rotas: Rota[]) {
  const chamadas: { url: string; init: RequestInit }[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    chamadas.push({ url, init })
    for (const r of rotas) {
      const resp = await r(url, init)
      if (resp) return new Response(JSON.stringify(resp[1]), { status: resp[0], headers: { 'content-type': 'application/json' } })
    }
    throw new Error(`rota não simulada: ${init.method ?? 'GET'} ${url}`)
  }))
  return chamadas
}

const estado = (e: string, resultado: unknown = null, erro: string | null = null, motivo: string | null = null) =>
  ({ estado: e, resultado, erro, motivo })
const saida = (extra: Record<string, unknown> = {}) =>
  ({ importacao: LIDA, irmas: [], custo_brl: 0.03, avisos: [], motivo: null, total_mes: null, teto: null, ...extra })

const estimativa = (corpo: Record<string, unknown> = {}): Rota => (url) =>
  url.endsWith('/estimativa-ia') ? [200, { paginas: 4, custo_estimado_brl: 0.04, pode: true, motivo: null, ...corpo }] : undefined
/** GET da leitura: sem nada lendo, a menos que a rota diga outra coisa. */
const semLeitura: Rota = (url, init) => (url.endsWith('/ler-com-ia') && (init.method ?? 'GET') === 'GET' ? [200, estado('nenhuma')] : undefined)
/** POST que já termina (os portões) ou começa a ler (202) e o GET seguinte traz o resultado. */
function lerQue(...respostas: [number, unknown][]): Rota {
  return (url, init) => (url.endsWith('/ler-com-ia') ? respostas.shift() ?? [200, estado('nenhuma')] : undefined)
}
const posts = (chamadas: { url: string; init: RequestInit }[]) => chamadas.filter((c) => c.url.endsWith('/ler-com-ia') && c.init.method === 'POST')

afterEach(() => vi.unstubAllGlobals())

function montar(i: ImportacaoSaida, extra: Record<string, unknown> = {}) {
  return render(LerComIA, { base: BASE, imp: i, onlida: vi.fn(), onabrir: vi.fn(), intervalo: RAPIDO, ...extra })
}

test('destaque: principal sem rascunho, secundário no calendário, nenhum num livro', async () => {
  motor(estimativa(), semLeitura)
  const { unmount } = montar(imp('outro', VAZIO))
  expect(await screen.findByRole('button', { name: /Ler com IA/ })).toHaveClass('principal')
  unmount()
  const outro = montar(imp('calendario', CALENDARIO))
  expect(await screen.findByRole('button', { name: /Ler com IA/ })).toHaveClass('secundario')
  outro.unmount()
  montar(imp('livro', { secoes: [] }))
  expect(screen.queryByRole('button', { name: /Ler com IA/ })).toBeNull()
})

test('mostra a estimativa; sem chave, avisa e desabilita', async () => {
  motor(estimativa(), semLeitura)
  const { unmount } = montar(imp('outro', VAZIO))
  expect(await screen.findByText('≈ R$ 0,04 · 4 páginas')).toBeInTheDocument()
  unmount()
  vi.unstubAllGlobals()
  motor(estimativa({ pode: false, motivo: 'sem_chave' }), semLeitura)
  montar(imp('outro', VAZIO))
  expect(await screen.findByText('Configure a chave do Gemini')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Ler com IA/ })).toBeDisabled()
})

test('lendo em segundo plano: mostra o andamento, consulta até ficar pronto e não lê duas vezes', async () => {
  const onlida = vi.fn()
  const chamadas = motor(estimativa(), lerQue([200, estado('nenhuma')], [202, estado('lendo')], [200, estado('lendo')],
    [200, estado('lendo')], [200, estado('pronto', saida())]))
  montar(imp('outro', VAZIO), { onlida })
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(await screen.findByText('Lendo com a IA…')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Lendo com a IA/ }))
  await waitFor(() => expect(onlida).toHaveBeenCalled())
  expect(posts(chamadas)).toHaveLength(1)
  expect(await screen.findByText('lido pela IA · gemini-3.8-flash · R$ 0,03')).toBeInTheDocument()
})

test('ao abrir com uma leitura em andamento (recarregou a página, desbloqueou o celular), retoma', async () => {
  const onlida = vi.fn()
  motor(estimativa(), lerQue([200, estado('lendo')], [200, estado('pronto', saida())]))
  montar(imp('outro', VAZIO), { onlida })
  expect(await screen.findByText('Lendo com a IA…')).toBeInTheDocument()
  await waitFor(() => expect(onlida).toHaveBeenCalled())
})

test('erro da leitura vira um aviso na tela', async () => {
  motor(estimativa(), lerQue([200, estado('nenhuma')], [202, estado('lendo')],
    [200, estado('erro', null, 'The read operation timed out', 'tempo_esgotado')]))
  montar(imp('outro', VAZIO))
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(await screen.findByText('A IA demorou demais para responder. Tente de novo.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Ler com IA/ })).toBeEnabled()
})

test('acima do teto pede para continuar e manda confirmado', async () => {
  const onlida = vi.fn()
  const chamadas = motor(estimativa(), lerQue([200, estado('nenhuma')],
    [200, estado('pronto', saida({ importacao: null, custo_brl: 0, motivo: 'confirmar', total_mes: 19.95, teto: 20 }))],
    [202, estado('lendo')], [200, estado('pronto', saida())]))
  montar(imp('outro', VAZIO), { onlida })
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(await screen.findByText('Esta leitura passaria do teto de R$ 20,00 no mês (já foram R$ 19,95).')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Continuar' }))
  await waitFor(() => expect(onlida).toHaveBeenCalled())
  expect(JSON.parse(String(posts(chamadas)[1].init.body))).toMatchObject({ confirmado: true })
})

test('com rascunho já preenchido, pergunta antes de substituir', async () => {
  const chamadas = motor(estimativa(), semLeitura)
  montar(imp('calendario', CALENDARIO))
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(screen.getByText('Substituir o rascunho atual pela leitura da IA?')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
  expect(posts(chamadas)).toHaveLength(0)
})

test('depois de ler: selo, nota do modelo, avisos e os irmãos', async () => {
  motor(estimativa(), lerQue([200, estado('nenhuma')], [202, estado('lendo')],
    [200, estado('pronto', saida({ irmas: [{ id: 12, tipo: 'programa' }], avisos: ['1 data fora do semestre'] }))]))
  const onlida = vi.fn()
  const onabrir = vi.fn()
  montar(imp('outro', VAZIO), { onlida, onabrir })
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(await screen.findByText('lido pela IA · gemini-3.8-flash · R$ 0,03')).toBeInTheDocument()
  expect(screen.getByText('Documento da Área II.')).toBeInTheDocument()
  expect(screen.getByText('1 data fora do semestre')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Programa' }))
  expect(onabrir).toHaveBeenCalledWith(12)
  expect(onlida).toHaveBeenCalled()
})

test('a tela trocar o rascunho pelo lido (mesmo id) não apaga os irmãos', async () => {
  const chamadas = motor(estimativa(), lerQue([200, estado('nenhuma')], [202, estado('lendo')],
    [200, estado('pronto', saida({ irmas: [{ id: 12, tipo: 'programa' }] }))]))
  const { rerender } = montar(imp('outro', VAZIO))
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  await screen.findByRole('button', { name: 'Programa' })
  await rerender({ imp: { ...LIDA } })
  expect(screen.getByRole('button', { name: 'Programa' })).toBeInTheDocument()
  expect(chamadas.filter((c) => c.url.endsWith('/estimativa-ia'))).toHaveLength(1)
})
