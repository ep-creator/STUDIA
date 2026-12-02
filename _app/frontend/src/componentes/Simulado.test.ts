import { render, screen, waitFor, within } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { estadoMateria } from '../estado/materia.svelte'
import { painel } from '../teste-dados'
import Simulado, { type ItemSimulado } from './Simulado.svelte'

const itens: ItemSimulado[] = [
  { id: 601, rotulo: '1', codigo: 'EE3 26.1', pontos: 2, topico: 'Cônicas' },
  { id: 602, rotulo: '2', codigo: 'EE3 26.1', pontos: 3, topico: 'Retas' },
]
const props = (extra: Record<string, unknown> = {}) =>
  ({ uid: 'ab', titulo: 'EE3 26.1', itens, chave: 'teste.simulado', onsair: () => {}, onabrir: () => {}, ...extra })

let marcados: unknown[]
let registrados: Record<string, unknown>[]
beforeEach(() => {
  marcados = []
  registrados = []
  sessionStorage.clear()
  Object.assign(estadoMateria, { uid: 'ab', unidade: 3, painel: painel({ marcacoes: {} }), carregando: false })
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const json = (d: unknown) => new Response(JSON.stringify(d), { status: 200, headers: { 'content-type': 'application/json' } })
    if (init?.method === 'PUT') { marcados.push(JSON.parse(init.body as string)); return json({ placar: null }) }
    if (url.endsWith('/provas/simulados') && init?.method === 'POST') {
      const corpo = JSON.parse(init.body as string)
      registrados.push(corpo)
      return json({ id: 1, feito_em: '2026-12-02T10:00:00', questoes: corpo.questao_ids.length, ...corpo })
    }
    return json({})
  }))
})
afterEach(() => vi.unstubAllGlobals())

test('simulado: uma questão por vez com o relógio, sem marcas até corrigir', async () => {
  render(Simulado, props())
  const sim = screen.getByRole('region', { name: 'Simulado EE3 26.1' })
  expect(within(sim).getByRole('timer')).toBeInTheDocument()
  expect(within(sim).getByRole('img', { name: 'Questão 1 da EE3 26.1' })).toBeInTheDocument()
  expect(within(sim).queryByRole('group', { name: /Correção/ })).toBeNull()
  await userEvent.click(within(sim).getByRole('button', { name: 'Próxima ›' }))
  expect(within(sim).getByRole('img', { name: 'Questão 2 da EE3 26.1' })).toBeInTheDocument()
})

test('na correção, 1 2 3 marcam e avançam; salvar grava as marcas, registra o simulado e dá a nota estimada', async () => {
  const onregistrado = vi.fn()
  render(Simulado, props({ onregistrado }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar' }))
  await userEvent.keyboard('1')   // questão 1 ✓ (2 pontos) e vai para a 2
  expect(screen.getByRole('img', { name: 'Questão 2 da EE3 26.1' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '? Dúvida' }))   // 3 pontos, meia
  await userEvent.click(screen.getByRole('button', { name: 'Salvar correção (2/2)' }))

  await waitFor(() => expect(registrados).toHaveLength(1))
  expect(marcados).toEqual([{ estado: 'ok' }, { estado: 'dub' }])
  // (2 + 1,5) / 5 = 7,0
  expect(registrados[0]).toMatchObject({ titulo: 'EE3 26.1', questao_ids: [601, 602], acertos: 1, erros: 0, duvidas: 1, nota: 7 })
  expect(onregistrado).toHaveBeenCalled()
  expect(screen.getByText('7')).toBeInTheDocument()
  expect(screen.getByText('Para refazer, por tópico')).toBeInTheDocument()
  expect(screen.getByText('Retas')).toBeInTheDocument()
})

test('do resultado, abrir uma questão para refazer não perde o resultado (fica na sessão)', async () => {
  const onabrir = vi.fn()
  const { unmount } = render(Simulado, props({ onabrir }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar' }))
  await userEvent.keyboard('2')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar correção (1/2)' }))
  await userEvent.click(await screen.findByRole('button', { name: 'EE3 26.1 #1 ✗' }))
  expect(onabrir).toHaveBeenCalledWith(601)
  unmount()
  render(Simulado, props())
  expect(screen.getByText('Para refazer, por tópico')).toBeInTheDocument()
})

test('recarregar no meio continua o simulado de onde estava', async () => {
  const { unmount } = render(Simulado, props())
  await userEvent.click(screen.getByRole('button', { name: 'Próxima ›' }))
  unmount()
  render(Simulado, props())
  expect(screen.getByRole('img', { name: 'Questão 2 da EE3 26.1' })).toBeInTheDocument()
})

test('sair com correção feita pede confirmação; "Continuar a correção" fica', async () => {
  const onsair = vi.fn()
  render(Simulado, props({ onsair }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar' }))
  await userEvent.keyboard('1')
  await userEvent.click(screen.getByRole('button', { name: 'Sair' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Sair e perder este simulado e a correção?')
  await userEvent.click(screen.getByRole('button', { name: 'Continuar a correção' }))
  expect(onsair).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Sair' }))
  await userEvent.click(screen.getByRole('button', { name: 'Sair sem salvar' }))
  expect(onsair).toHaveBeenCalled()
  expect(sessionStorage.getItem('teste.simulado')).toBeNull()
})

test('montado de várias provas: numera 1..N e mostra de que prova é cada questão', async () => {
  const mistos = [{ id: 601, rotulo: '4', codigo: 'EE2 25.2' }, { id: 602, rotulo: '2', codigo: 'Final 24.1' }]
  render(Simulado, props({ titulo: 'Montado · 2 questões', itens: mistos }))
  expect(screen.getByRole('button', { name: 'Questão 1' })).toBeInTheDocument()
  expect(screen.getByText('EE2 25.2 · questão 4')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Questão 2' }))
  expect(screen.getByText('Final 24.1 · questão 2')).toBeInTheDocument()
})

test('terminar com questões não vistas pede confirmação', async () => {
  render(Simulado, props())
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Falta 1 questão que você não viu')
  await userEvent.click(screen.getByRole('button', { name: 'Continuar o simulado' }))
  await userEvent.click(screen.getByRole('button', { name: 'Próxima ›' }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByRole('group', { name: /Correção/ })).toBeInTheDocument()
})

test('questão sem correção entra no "para refazer" e o resultado diz quantas ficaram sem', async () => {
  render(Simulado, props())
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar' }))
  await userEvent.keyboard('1')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar correção (1/2)' }))
  expect(await screen.findByText('1 sem correção (contam como erradas)')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'EE3 26.1 #2 — sem correção' })).toBeInTheDocument()
})

test('Z amplia a questão e a página inteira fica a um clique; a nota anterior aparece no resultado', async () => {
  const comPagina = itens.map((x) => ({ ...x, fonte_id: 20, pagina: 1 }))
  render(Simulado, props({ itens: comPagina, notaAnterior: 4.5 }))
  await userEvent.keyboard('z')
  expect(screen.getByRole('button', { name: 'tamanho normal' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('link', { name: 'página inteira ↗' })).toHaveAttribute('href', expect.stringContaining('/fontes/20/pagina/1'))
  await userEvent.click(screen.getByRole('button', { name: 'Próxima ›' }))
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  await userEvent.keyboard('1')
  await userEvent.keyboard('1')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar correção (2/2)' }))
  expect(await screen.findByText(/antes 4,5/)).toBeInTheDocument()
})
