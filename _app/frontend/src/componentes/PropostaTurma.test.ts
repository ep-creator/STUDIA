import { fireEvent, render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { PropostaTurma as Proposta } from '../api/proposta'
import PropostaTurma from './PropostaTurma.svelte'

function proposta(): Proposta {
  return {
    classificacao: { tipo: 'turma', confianca: 1, sinais: {}, revisar: false },
    professor: 'Ana', email: 'ana@ufpe.br',
    horarios: [[0, '08:00', '10:00'], [2, '08:00', '10:00']],
    referencias: [{ texto: 'Stewart', papel: 'principal', fonte_id: null, confianca: 0, revisar: false }],
    criterios: ['Clareza', 'Contas'],
    revisar: false,
  }
}

function montar(p: Proposta) {
  const atual = structuredClone(p)
  const alterar = vi.fn((mudar: (x: Proposta) => void) => mudar(atual))
  render(PropostaTurma, { proposta: p, alterar })
  return atual
}

test('editar professor e e-mail', async () => {
  const atual = montar(proposta())
  await fireEvent.change(screen.getByLabelText('Professor'), { target: { value: 'Ana Lima' } })
  await fireEvent.change(screen.getByLabelText('E-mail'), { target: { value: 'ana.lima@ufpe.br' } })
  expect(atual.professor).toBe('Ana Lima')
  expect(atual.email).toBe('ana.lima@ufpe.br')
})

test('remover um horário, uma referência e um critério', async () => {
  const atual = montar(proposta())
  await userEvent.click(screen.getByRole('button', { name: 'Remover segunda 08:00–10:00' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remover Stewart' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remover critério 1' }))
  expect(atual.horarios).toEqual([[2, '08:00', '10:00']])
  expect(atual.referencias).toEqual([])
  expect(atual.criterios).toEqual(['Contas'])
})

test('editar o texto de um critério', async () => {
  const atual = montar(proposta())
  await fireEvent.change(screen.getByDisplayValue('Contas'), { target: { value: 'Contas certas' } })
  expect(atual.criterios).toEqual(['Clareza', 'Contas certas'])
})
