import { render, screen, waitFor } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { ImportacaoSaida } from '../api/tipos'
import LerComIA from './LerComIA.svelte'

const BASE = '/api/materias/calc2/importacoes'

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

const estimativa = (corpo: Record<string, unknown> = {}): Rota => (url) =>
  url.endsWith('/estimativa-ia') ? [200, { paginas: 4, custo_estimado_brl: 0.04, pode: true, motivo: null, ...corpo }] : undefined
const leituras = (chamadas: { url: string; init: RequestInit }[]) => chamadas.filter((c) => c.url.endsWith('/ler-com-ia'))

afterEach(() => vi.unstubAllGlobals())

test('destaque: principal sem rascunho, secundário no calendário, nenhum num livro', async () => {
  motor(estimativa())
  const { unmount } = render(LerComIA, { base: BASE, imp: imp('outro', VAZIO), onlida: vi.fn(), onabrir: vi.fn() })
  expect(await screen.findByRole('button', { name: /Ler com IA/ })).toHaveClass('principal')
  unmount()
  const outro = render(LerComIA, { base: BASE, imp: imp('calendario', CALENDARIO), onlida: vi.fn(), onabrir: vi.fn() })
  expect(await screen.findByRole('button', { name: /Ler com IA/ })).toHaveClass('secundario')
  outro.unmount()
  render(LerComIA, { base: BASE, imp: imp('livro', { secoes: [] }), onlida: vi.fn(), onabrir: vi.fn() })
  expect(screen.queryByRole('button', { name: /Ler com IA/ })).toBeNull()
})

test('mostra a estimativa; sem chave, avisa e desabilita', async () => {
  motor(estimativa())
  const { unmount } = render(LerComIA, { base: BASE, imp: imp('outro', VAZIO), onlida: vi.fn(), onabrir: vi.fn() })
  expect(await screen.findByText('≈ R$ 0,04 · 4 páginas')).toBeInTheDocument()
  unmount()
  vi.unstubAllGlobals()
  motor(estimativa({ pode: false, motivo: 'sem_chave' }))
  render(LerComIA, { base: BASE, imp: imp('outro', VAZIO), onlida: vi.fn(), onabrir: vi.fn() })
  expect(await screen.findByText('Configure a chave do Gemini')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Ler com IA/ })).toBeDisabled()
})

test('lendo: mostra o andamento e não lê duas vezes', async () => {
  let soltar: (v: [number, unknown]) => void = () => {}
  const chamadas = motor(estimativa(), (url) => (url.endsWith('/ler-com-ia') ? new Promise((r) => (soltar = r)) : undefined))
  render(LerComIA, { base: BASE, imp: imp('outro', VAZIO), onlida: vi.fn(), onabrir: vi.fn() })
  const botao = await screen.findByRole('button', { name: /Ler com IA/ })
  await userEvent.click(botao)
  expect(await screen.findByText('Lendo com a IA…')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Lendo com a IA/ }))
  expect(leituras(chamadas)).toHaveLength(1)
  soltar([200, { importacao: LIDA, irmas: [], custo_brl: 0.03, avisos: [], motivo: null, total_mes: null, teto: null }])
})

test('acima do teto pede para continuar e manda confirmado', async () => {
  let n = 0
  const chamadas = motor(estimativa(), (url) => {
    if (!url.endsWith('/ler-com-ia')) return undefined
    n++
    return n === 1
      ? [200, { importacao: null, irmas: [], custo_brl: 0, avisos: [], motivo: 'confirmar', total_mes: 19.95, teto: 20 }]
      : [200, { importacao: LIDA, irmas: [], custo_brl: 0.03, avisos: [], motivo: null, total_mes: null, teto: null }]
  })
  const onlida = vi.fn()
  render(LerComIA, { base: BASE, imp: imp('outro', VAZIO), onlida, onabrir: vi.fn() })
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(await screen.findByText('Esta leitura passaria do teto de R$ 20,00 no mês (já foram R$ 19,95).')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Continuar' }))
  await waitFor(() => expect(onlida).toHaveBeenCalled())
  expect(JSON.parse(String(leituras(chamadas)[1].init.body))).toMatchObject({ confirmado: true })
})

test('com rascunho já preenchido, pergunta antes de substituir', async () => {
  const chamadas = motor(estimativa())
  render(LerComIA, { base: BASE, imp: imp('calendario', CALENDARIO), onlida: vi.fn(), onabrir: vi.fn() })
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(screen.getByText('Substituir o rascunho atual pela leitura da IA?')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
  expect(leituras(chamadas)).toHaveLength(0)
})

test('depois de ler: selo, nota do modelo, avisos e os irmãos', async () => {
  motor(estimativa(), (url) => (url.endsWith('/ler-com-ia')
    ? [200, { importacao: LIDA, irmas: [{ id: 12, tipo: 'programa' }], custo_brl: 0.03, avisos: ['1 data fora do semestre'], motivo: null, total_mes: null, teto: null }]
    : undefined))
  const onlida = vi.fn()
  const onabrir = vi.fn()
  render(LerComIA, { base: BASE, imp: imp('outro', VAZIO), onlida, onabrir })
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  expect(await screen.findByText('lido pela IA · gemini-3.8-flash · R$ 0,03')).toBeInTheDocument()
  expect(screen.getByText('Documento da Área II.')).toBeInTheDocument()
  expect(screen.getByText('1 data fora do semestre')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Programa' }))
  expect(onabrir).toHaveBeenCalledWith(12)
  expect(onlida).toHaveBeenCalled()
})

test('a tela trocar o rascunho pelo lido (mesmo id) não apaga os irmãos', async () => {
  const chamadas = motor(estimativa(), (url) => (url.endsWith('/ler-com-ia')
    ? [200, { importacao: LIDA, irmas: [{ id: 12, tipo: 'programa' }], custo_brl: 0.03, avisos: [], motivo: null, total_mes: null, teto: null }]
    : undefined))
  const { rerender } = render(LerComIA, { base: BASE, imp: imp('outro', VAZIO), onlida: vi.fn(), onabrir: vi.fn() })
  await userEvent.click(await screen.findByRole('button', { name: /Ler com IA/ }))
  await screen.findByRole('button', { name: 'Programa' })
  await rerender({ imp: { ...LIDA } })
  expect(screen.getByRole('button', { name: 'Programa' })).toBeInTheDocument()
  expect(chamadas.filter((c) => c.url.endsWith('/estimativa-ia'))).toHaveLength(1)
})
