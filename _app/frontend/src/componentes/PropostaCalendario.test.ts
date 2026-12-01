import { render, screen, within } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { EventoProposto, PropostaCalendario as Proposta } from '../api/proposta'
import PropostaCalendario from './PropostaCalendario.svelte'

const evento = (data: string, extra: Partial<EventoProposto> = {}): EventoProposto =>
  ({ tipo: 'aula', data, hora_inicio: null, hora_fim: null, descricao: 'Aula', revisar: false, ...extra })

function proposta(): Proposta {
  return {
    classificacao: { tipo: 'calendario', confianca: 1, sinais: {}, revisar: false },
    ano: 2026,
    unidades: [
      { numero: 1, aulas: [evento('2026-09-01'), evento('2026-09-03'), evento('2026-09-08')], prova: evento('2026-09-30', { tipo: 'prova' }) },
      { numero: 2, aulas: [], prova: null },
    ],
    eventos: [],
    revisar: false,
  }
}

function montar(p: Proposta) {
  const atual = structuredClone(p)
  const alterar = vi.fn((mudar: (x: Proposta) => void) => mudar(atual))
  render(PropostaCalendario, { proposta: p, alterar, unidades: [1, 2] })
  return { atual, alterar }
}

test('lista as datas ao expandir', async () => {
  montar(proposta())
  expect(screen.queryAllByRole('listitem')).toHaveLength(0)
  await userEvent.click(screen.getByRole('button', { name: '3 aulas ▸' }))
  expect(screen.getAllByRole('listitem')).toHaveLength(4)   // a prova e as 3 aulas
  expect(screen.getAllByLabelText('data').map((i) => (i as HTMLInputElement).value)).toEqual(
    ['2026-09-30', '2026-09-01', '2026-09-03', '2026-09-08'])
})

test('unidade com dúvida já abre, com conferir na linha', () => {
  const p = proposta()
  p.unidades[0].aulas[1].revisar = true
  montar(p)
  const linhas = screen.getAllByRole('listitem')
  expect(linhas).toHaveLength(4)
  expect(within(linhas[2]).getByText('conferir')).toBeInTheDocument()
})

test('editar a data de uma aula', async () => {
  const { atual } = montar(proposta())
  await userEvent.click(screen.getByRole('button', { name: '3 aulas ▸' }))
  const campo = screen.getAllByLabelText('data')[1] as HTMLInputElement
  await userEvent.clear(campo)
  await userEvent.type(campo, '2026-09-02')
  campo.dispatchEvent(new Event('change', { bubbles: true }))
  expect(atual.unidades[0].aulas[0]).toMatchObject({ data: '2026-09-02', revisar: false })
})

test('mover a aula para outra unidade', async () => {
  const { atual } = montar(proposta())
  await userEvent.click(screen.getByRole('button', { name: '3 aulas ▸' }))
  await userEvent.selectOptions(screen.getAllByLabelText('unidade')[0], '2')
  expect(atual.unidades[0].aulas.map((a) => a.data)).toEqual(['2026-09-03', '2026-09-08'])
  expect(atual.unidades[1].aulas.map((a) => a.data)).toEqual(['2026-09-01'])
})

test('remover uma aula e a prova', async () => {
  const { atual } = montar(proposta())
  await userEvent.click(screen.getByRole('button', { name: '3 aulas ▸' }))
  const linhas = screen.getAllByRole('listitem')
  await userEvent.click(within(linhas[1]).getByRole('button', { name: 'remover' }))
  expect(atual.unidades[0].aulas.map((a) => a.data)).toEqual(['2026-09-03', '2026-09-08'])
  await userEvent.click(within(linhas[0]).getByRole('button', { name: 'remover' }))
  expect(atual.unidades[0].prova).toBeNull()
})

test('duas linhas com a mesma data não quebram a lista', () => {
  const p = proposta()
  p.unidades[0].aulas = [evento('2026-09-01', { revisar: true }), evento('2026-09-01', { revisar: true })]
  montar(p)
  expect(screen.getAllByLabelText('data')).toHaveLength(3)
})

test('prova e eventos gerais com dúvida mostram conferir', () => {
  const p = proposta()
  p.unidades[0].prova!.revisar = true
  p.eventos = [evento('2026-12-01', { tipo: 'segunda_chamada', revisar: true })]
  montar(p)
  expect(screen.getAllByText('conferir')).toHaveLength(2)
  expect(screen.getByRole('heading', { name: 'Gerais' })).toBeInTheDocument()
})

test('unidade só com prova (calendário de provas): o botão diz "editar", não "0 aulas", e abre a prova', async () => {
  const p = proposta()
  p.unidades = [{ numero: 1, aulas: [], prova: evento('2026-09-11', { tipo: 'prova' }) }]
  render(PropostaCalendario, { proposta: p, alterar: vi.fn() })
  expect(screen.queryByRole('button', { name: /0 aulas/ })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: /editar/ }))
  expect(screen.getByLabelText('data')).toHaveValue('2026-09-11')
})

test('nova leitura que traz dúvida numa unidade fechada abre essa unidade', async () => {
  const p = proposta()
  const { rerender } = render(PropostaCalendario, { proposta: p, alterar: vi.fn() })
  expect(screen.queryAllByLabelText('data')).toHaveLength(0)
  const nova = proposta()
  nova.unidades[0].aulas[1].revisar = true
  await rerender({ proposta: nova })
  expect(screen.getAllByLabelText('data')).toHaveLength(4)
})
