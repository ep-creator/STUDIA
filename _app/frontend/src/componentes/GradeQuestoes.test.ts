import { render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { lista, questao } from '../teste-dados'
import GradeQuestoes from './GradeQuestoes.svelte'

const lista154 = lista(1, '15.4', [questao(11, '7'), questao(12, '8'), questao(13, '9', { linha: 2 })])

// as listas começam fechadas; nos testes de teclado e clique, a 15.4 já foi aberta antes neste navegador
beforeEach(() => localStorage.setItem('studia.listas.abertas', JSON.stringify(['1'])))

test('teclado: setas navegam e 1/2/3 marcam', async () => {
  const onmarcar = vi.fn()
  const user = userEvent.setup()
  render(GradeQuestoes, { listas: [lista154], marcacoes: {}, selecionada: null, onmarcar, onselecionar: vi.fn() })
  await user.click(screen.getByRole('button', { name: /Questão 15\.4 #7/ }))
  onmarcar.mockClear()
  await user.keyboard('{ArrowRight}2')
  expect(onmarcar).toHaveBeenCalledWith(12, 'err')
  await user.keyboard('3')
  expect(onmarcar).toHaveBeenLastCalledWith(12, 'dub')
})

test('clique só seleciona a questão, sem mexer na marca', async () => {
  const onmarcar = vi.fn()
  const onselecionar = vi.fn()
  render(GradeQuestoes, { listas: [lista154], marcacoes: { '11': 'ok' }, selecionada: null, onmarcar, onselecionar })
  await userEvent.click(screen.getByRole('button', { name: /Questão 15\.4 #7/ }))
  expect(onselecionar).toHaveBeenCalledWith(11)
  expect(onmarcar).not.toHaveBeenCalled()
})

test('lista por seção separa linha 1 e linha 2, com placar', () => {
  render(GradeQuestoes, { listas: [lista154], marcacoes: { '11': 'ok', '12': 'err' }, selecionada: null, onmarcar: vi.fn(), onselecionar: vi.fn() })
  expect(screen.getByText('Principais')).toBeInTheDocument()
  expect(screen.getByText('Reforço')).toBeInTheDocument()
  expect(screen.getByText('2/3')).toBeInTheDocument()
})

test('cada assunto abre e fecha pela setinha, com as linhas 1 e 2 dentro dele', async () => {
  render(GradeQuestoes, { listas: [lista154], marcacoes: {}, selecionada: null, onmarcar: vi.fn(), onselecionar: vi.fn() })
  const assunto = screen.getByRole('button', { name: /Lista 15\.4/ })
  expect(assunto).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(assunto)
  expect(assunto).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('button', { name: /Questão 15\.4 #7/ })).toBeNull()
  expect(screen.queryByText('Reforço')).toBeNull()
  expect(screen.getByText('0/3')).toBeInTheDocument() // o placar continua à vista
})

test('as listas começam fechadas; a que você abre fica lembrada', async () => {
  localStorage.clear()
  const outra = lista(2, '15.5', [questao(21, '1')])
  const { unmount } = render(GradeQuestoes, { listas: [lista154, outra], marcacoes: {}, selecionada: null, onmarcar: vi.fn(), onselecionar: vi.fn() })
  expect(screen.getByRole('button', { name: /Lista 15\.4/ })).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByRole('button', { name: /Lista 15\.5/ })).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('button', { name: /Questão/ })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: /Lista 15\.5/ }))
  unmount()
  render(GradeQuestoes, { listas: [lista154, outra], marcacoes: {}, selecionada: null, onmarcar: vi.fn(), onselecionar: vi.fn() })
  expect(screen.getByRole('button', { name: /Lista 15\.5/ })).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('button', { name: /Lista 15\.4/ })).toHaveAttribute('aria-expanded', 'false')
})

test('a lista da questão aberta aparece aberta, sem ficar lembrada', () => {
  localStorage.clear()
  const { unmount } = render(GradeQuestoes, { listas: [lista154], marcacoes: {}, selecionada: 12, onmarcar: vi.fn(), onselecionar: vi.fn() })
  expect(screen.getByRole('button', { name: /Questão 15\.4 #8/ })).toBeInTheDocument()
  unmount()
  render(GradeQuestoes, { listas: [lista154], marcacoes: {}, selecionada: null, onmarcar: vi.fn(), onselecionar: vi.fn() })
  expect(screen.getByRole('button', { name: /Lista 15\.4/ })).toHaveAttribute('aria-expanded', 'false')
})

test('a questão aberta de fora (endereço, Hoje) é a que o Tab alcança: 2 marca ela, não a primeira', async () => {
  const onmarcar = vi.fn()
  const user = userEvent.setup()
  render(GradeQuestoes, { listas: [lista154], marcacoes: {}, selecionada: 13, onmarcar, onselecionar: vi.fn() })
  expect(screen.getByRole('button', { name: /Questão 15\.4 #9/ })).toHaveAttribute('tabindex', '0')
  expect(screen.getByRole('button', { name: /Questão 15\.4 #7/ })).toHaveAttribute('tabindex', '-1')
  await user.tab()
  await user.tab()
  await user.keyboard('2')
  expect(onmarcar).toHaveBeenCalledWith(13, 'err')
})
