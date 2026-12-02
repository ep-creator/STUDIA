import { render, screen } from '@testing-library/svelte'
import { expect, test } from 'vitest'
import { painel } from '../teste-dados'
import Topo from './Topo.svelte'

test('em Provas antigas, trocar de unidade continua em Provas antigas', () => {
  render(Topo, { painel: painel(), area: 'listas', aba: 'provas' })
  expect(screen.getByRole('link', { name: '2ª' }).getAttribute('href')).toBe('#/m/ab/u/2/listas?aba=provas')
})

test('em Listas, trocar de unidade continua em Listas', () => {
  render(Topo, { painel: painel(), area: 'listas' })
  expect(screen.getByRole('link', { name: '2ª' }).getAttribute('href')).toBe('#/m/ab/u/2/listas')
})
