import { render, screen, waitFor } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import Materias from './Materias.svelte'

const M = { uid: 'u1', nome: 'Sistemas Digitais', periodo: null, unidades: 0, proxima_prova: null, importacoes_pendentes: 0, sessao: null }
afterEach(() => vi.unstubAllGlobals())

test('apagar matéria pede confirmação, move para a lixeira e recarrega a lista', async () => {
  const chamadas: { url: string; metodo: string }[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    chamadas.push({ url, metodo: init.method ?? 'GET' })
    return new Response(JSON.stringify({ movida_para: '_lixeira/Sistemas Digitais (x)' }), { status: 200, headers: { 'content-type': 'application/json' } })
  }))
  const confirmar = vi.fn((_texto: string) => true)
  vi.stubGlobal('confirm', confirmar)
  const onmudou = vi.fn()
  render(Materias, { materias: [M], onmudou })
  await userEvent.click(screen.getByRole('button', { name: 'Mais ações de Sistemas Digitais' }))
  await userEvent.click(screen.getByRole('menuitem', { name: 'Apagar matéria' }))
  expect(confirmar.mock.calls[0][0]).toMatch(/Sistemas Digitais.*_lixeira/s)
  await waitFor(() => expect(chamadas).toContainEqual({ url: expect.stringMatching(/\/api\/materias\/u1$/), metodo: 'DELETE' }))
  await waitFor(() => expect(onmudou).toHaveBeenCalled())
})

test('cancelar a confirmação não apaga nada', async () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  vi.stubGlobal('confirm', vi.fn(() => false))
  render(Materias, { materias: [M], onmudou: vi.fn() })
  await userEvent.click(screen.getByRole('button', { name: 'Mais ações de Sistemas Digitais' }))
  await userEvent.click(screen.getByRole('menuitem', { name: 'Apagar matéria' }))
  expect(fetch).not.toHaveBeenCalled()
})

test('a tela inicial diz o que estudar hoje, entre as matérias; sem sessão hoje, a próxima', () => {
  const hoje = new Date()
  const iso = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, '0')}-${String(hoje.getDate()).padStart(2, '0')}`
  const sessao = (data: string) => ({ id: 29, codigo: 'S6', titulo: 'Aplicações + desenhar sólidos', data, unidade: 3, total: 3, trabalhadas: 0 })
  const calc = { ...M, uid: 'c2', nome: 'Cálculo 2', unidades: 3, sessao: sessao(iso) }
  const ga = { ...M, uid: 'ga', nome: 'Geometria Analítica', unidades: 2, sessao: { ...sessao('2999-01-05'), codigo: 'S1', titulo: 'Retas' } }
  const { unmount } = render(Materias, { materias: [calc, ga, M], onmudou: vi.fn() })
  const link = screen.getByRole('link', { name: /Cálculo 2 · S6 Aplicações \+ desenhar sólidos/ })
  expect(link).toHaveAttribute('href', '#/m/c2/u/3/painel')
  expect(link.closest('p')).toHaveTextContent('Hoje:')
  expect(link.closest('p')).toHaveTextContent('3 questões')
  expect(screen.queryByRole('link', { name: /Geometria Analítica · S1/ })).toBeNull()   // só as de hoje, quando há
  unmount()
  render(Materias, { materias: [ga, M], onmudou: vi.fn() })
  expect(screen.getByRole('link', { name: /Geometria Analítica · S1 Retas/ }).closest('p')).toHaveTextContent('Próxima sessão')
})
