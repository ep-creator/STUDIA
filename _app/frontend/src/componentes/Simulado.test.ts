import { render, screen, waitFor, within } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProvaSaida } from '../api/tipos'
import { estadoMateria } from '../estado/materia.svelte'
import { painel } from '../teste-dados'
import Simulado from './Simulado.svelte'

const prova: ProvaSaida = {
  id: 101, codigo: 'EE3 26.1', titulo: 'EE3 26.1', semestre: '2026.1', fonte_id: 20,
  questoes: [
    { id: 601, rotulo: '1', ordem: 1, enunciado_md: 'Q1', pagina_pdf: 1, topicos: [], fora_ementa: false, classificada: false },
    { id: 602, rotulo: '2', ordem: 2, enunciado_md: 'Q2', pagina_pdf: 1, topicos: [], fora_ementa: false, classificada: false },
  ],
}

const itensDa = (p: ProvaSaida) => p.questoes.map((q) => ({ id: q.id, rotulo: q.rotulo, codigo: p.codigo }))

let marcados: { url: string; corpo: unknown }[]
beforeEach(() => {
  marcados = []
  Object.assign(estadoMateria, { uid: 'ab', unidade: 3, painel: painel({ marcacoes: {} }), carregando: false })
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'PUT') marcados.push({ url, corpo: JSON.parse(init.body as string) })
    return new Response(JSON.stringify({ placar: null }), { status: 200, headers: { 'content-type': 'application/json' } })
  }))
})
afterEach(() => vi.unstubAllGlobals())

test('simulado: uma questão por vez com o relógio, sem marcas até corrigir', async () => {
  render(Simulado, { uid: 'ab', titulo: prova.codigo, itens: itensDa(prova), onsair: () => {}, onabrir: () => {} })
  const sim = screen.getByRole('region', { name: 'Simulado EE3 26.1' })
  expect(within(sim).getByRole('timer')).toBeInTheDocument()
  expect(within(sim).getByRole('img', { name: 'Questão 1 da EE3 26.1' })).toBeInTheDocument()
  expect(within(sim).queryByRole('group', { name: /Correção/ })).toBeNull()
  await userEvent.click(within(sim).getByRole('button', { name: 'Próxima ›' }))
  expect(within(sim).getByRole('img', { name: 'Questão 2 da EE3 26.1' })).toBeInTheDocument()
})

test('na correção, 1 2 3 marcam e avançam; salvar grava as marcas e mostra o que refazer', async () => {
  const onabrir = vi.fn()
  render(Simulado, { uid: 'ab', titulo: prova.codigo, itens: itensDa(prova), onsair: () => {}, onabrir })
  await userEvent.click(screen.getByRole('button', { name: 'Terminar e corrigir' }))
  await userEvent.keyboard('1')   // questão 1 ✓ e vai para a 2
  expect(screen.getByRole('img', { name: 'Questão 2 da EE3 26.1' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '✗ Errei' }))
  await userEvent.click(screen.getByRole('button', { name: 'Salvar correção (2/2)' }))

  await waitFor(() => expect(marcados).toHaveLength(2))
  expect(marcados.map((m) => m.corpo)).toEqual([{ estado: 'ok' }, { estado: 'err' }])
  expect(screen.getByText('Para refazer')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'EE3 26.1 #2 ✗' }))
  expect(onabrir).toHaveBeenCalledWith(602)
})

test('montado de várias provas: numera 1..N e mostra de que prova é cada questão', async () => {
  const itens = [{ id: 601, rotulo: '4', codigo: 'EE2 25.2' }, { id: 602, rotulo: '2', codigo: 'Final 24.1' }]
  render(Simulado, { uid: 'ab', titulo: 'Montado · 2 questões', itens, onsair: () => {}, onabrir: () => {} })
  expect(screen.getByRole('button', { name: 'Questão 1' })).toBeInTheDocument()
  expect(screen.getByText('EE2 25.2 · questão 4')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Questão 2' }))
  expect(screen.getByText('Final 24.1 · questão 2')).toBeInTheDocument()
})
