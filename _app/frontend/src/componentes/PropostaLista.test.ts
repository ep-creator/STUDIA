import { fireEvent, render, screen } from '@testing-library/svelte'
import { expect, test, vi } from 'vitest'
import type { PropostaLista as Proposta } from '../api/proposta'
import PropostaLista from './PropostaLista.svelte'

function proposta(): Proposta {
  return {
    classificacao: { tipo: 'lista', confianca: 1, sinais: {}, revisar: false },
    formato: 'numerada', modo: 'mesclar', titulo: 'Lista 3', unidade: { numero: null, confianca: 0 },
    referencia_livro: null, conteudos: [], avisos: [], revisar: false,
    listas: [{ codigo: 'L3', titulo: 'Lista 3', secao_livro: null, questoes: [], revisar: false,
      unidade: { numero: 3, confianca: 1, revisar: false }, topicos: [], existente: null }],
  } as unknown as Proposta
}

function montar(p: Proposta) {
  const atual = structuredClone(p)
  const alterar = vi.fn((mudar: (x: Proposta) => void) => mudar(atual))
  render(PropostaLista, { proposta: p, unidades: [1, 2, 3], alterar })
  return { atual, alterar }
}

test('corrigir o título e o código da lista antes de confirmar', async () => {
  const { atual } = montar(proposta())
  await fireEvent.change(screen.getByRole('textbox', { name: 'Título da lista 1' }), { target: { value: ' Terceira lista ' } })
  await fireEvent.change(screen.getByRole('textbox', { name: 'Código da lista 1' }), { target: { value: 'GA3' } })
  expect(atual.listas[0]).toMatchObject({ titulo: 'Terceira lista', codigo: 'GA3' })
})

test('apagar o título ou o código não grava: o campo volta ao que era', async () => {
  const { alterar } = montar(proposta())
  const titulo = screen.getByRole('textbox', { name: 'Título da lista 1' }) as HTMLInputElement
  await fireEvent.change(titulo, { target: { value: '   ' } })
  expect(alterar).not.toHaveBeenCalled()
  expect(titulo.value).toBe('Lista 3')
})
