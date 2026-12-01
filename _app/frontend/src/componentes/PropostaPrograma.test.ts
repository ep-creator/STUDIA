import { fireEvent, render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { PropostaPrograma as Proposta, TopicoProposto } from '../api/proposta'
import PropostaPrograma from './PropostaPrograma.svelte'

const topico = (titulo: string, extra: Partial<TopicoProposto> = {}): TopicoProposto =>
  ({ titulo, existente_id: null, secoes: [], filhos: [], ...extra })

function proposta(): Proposta {
  return {
    classificacao: { tipo: 'programa', confianca: 1, sinais: {}, revisar: false },
    unidades: [{ numero: 1, titulo: 'Vetores', existente_id: null,
      topicos: [topico('Produto escalar', { filhos: [topico('Ângulo')] }), topico('Retas', { revisar: true })] }],
    revisar: false,
  }
}

function montar(p: Proposta) {
  const atual = structuredClone(p)
  const alterar = vi.fn((mudar: (x: Proposta) => void) => mudar(atual))
  render(PropostaPrograma, { proposta: p, alterar })
  return atual
}

test('renomear um tópico', async () => {
  const atual = montar(proposta())
  const campo = screen.getByDisplayValue('Retas')
  await fireEvent.change(campo, { target: { value: 'Retas no espaço' } })
  expect(atual.unidades[0].topicos[1]).toMatchObject({ titulo: 'Retas no espaço', revisar: false })
})

test('remover um tópico leva os subtópicos junto', async () => {
  const atual = montar(proposta())
  await userEvent.click(screen.getByRole('button', { name: 'Remover Produto escalar' }))
  expect(atual.unidades[0].topicos.map((t) => t.titulo)).toEqual(['Retas'])
})

test('renomear a unidade', async () => {
  const atual = montar(proposta())
  await fireEvent.change(screen.getByLabelText('Título da 1ª unidade'), { target: { value: 'Vetores no plano' } })
  expect(atual.unidades[0].titulo).toBe('Vetores no plano')
})

test('tópico com dúvida mostra conferir', () => {
  montar(proposta())
  expect(screen.getAllByText('conferir')).toHaveLength(1)
})
