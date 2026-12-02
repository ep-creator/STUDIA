import { render, screen, within } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { alternarSegredo, tema } from '../estado/tema.svelte'
import SeletorTema from './SeletorTema.svelte'

beforeEach(() => {
  localStorage.clear()
  Object.assign(tema, { modo: 'sistema', secreto: null, desbloqueado: false })
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
})

test('três opções em texto, a ativa marcada, e clicar troca o modo', async () => {
  render(SeletorTema)
  const grupo = screen.getByRole('group', { name: 'Tema' })
  expect(within(grupo).getAllByRole('button').map((b) => b.textContent?.trim())).toEqual(['Claro', 'Escuro', 'Sistema'])
  await userEvent.click(within(grupo).getByRole('button', { name: 'Escuro' }))
  expect(within(grupo).getByRole('button', { name: 'Escuro' })).toHaveAttribute('aria-pressed', 'true')
  expect(within(grupo).getByRole('button', { name: 'Sistema' })).toHaveAttribute('aria-pressed', 'false')
  expect(document.documentElement.dataset.tema).toBe('editorial-escuro')
})

test('as bolinhas dos temas secretos só aparecem depois do segredo e trocam o tema', async () => {
  render(SeletorTema)
  expect(screen.queryByRole('group', { name: 'Temas secretos' })).toBeNull()
  alternarSegredo()
  const secretos = await screen.findByRole('group', { name: 'Temas secretos' })
  const nomes = within(secretos).getAllByRole('button').map((b) => b.getAttribute('aria-label'))
  expect(nomes).toHaveLength(20)
  expect([nomes[0], nomes[10], nomes[19]]).toEqual(['Indigo hour', 'Low tide', 'Red horizon'])
  await userEvent.click(within(secretos).getByRole('button', { name: 'Plum ember' }))
  expect(document.documentElement.dataset.tema).toBe('plum-escuro')
  expect(within(secretos).getByRole('button', { name: 'Plum ember' })).toHaveAttribute('aria-pressed', 'true')
  // com um tema secreto ativo, nenhum dos três modos aparece marcado
  const modos = screen.getByRole('group', { name: 'Tema' })
  expect(within(modos).getAllByRole('button').every((b) => b.getAttribute('aria-pressed') === 'false')).toBe(true)
})
