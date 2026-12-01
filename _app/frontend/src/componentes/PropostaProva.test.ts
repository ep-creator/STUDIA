import { render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'
import { propostaVazia, type PropostaProva } from '../api/proposta'
import PropostaProvaView from './PropostaProva.svelte'

const classificacao = { tipo: 'prova', confianca: 0.9, sinais: {}, revisar: false }

test('propostaVazia detecta prova escaneada sem questões', () => {
  expect(propostaVazia('prova', { classificacao, codigo: 'EE1', titulo: 'EE1', semestre: null, questoes: [], avisos: [], revisar: true }))
    .toBe('Não achei questões nesta prova.')
  expect(propostaVazia('prova', { classificacao, codigo: 'EE1 26.1', titulo: 'EE1 26.1', semestre: '2026.1', questoes: [{ rotulo: '1', pagina_pdf: 1, enunciado_md: 'Calcule' }], avisos: [], revisar: false }))
    .toBeNull()
})

test('permite editar código, semestre e remover questão falsa positiva', async () => {
  const proposta: PropostaProva = {
    classificacao,
    codigo: 'EE1',
    titulo: 'EE1',
    semestre: null,
    questoes: [
      { rotulo: '1', pagina_pdf: 1, enunciado_md: 'Calcule o produto vetorial.' },
      { rotulo: '2', pagina_pdf: 1, enunciado_md: 'Ruído falso.' },
    ],
    avisos: ['Semestre ausente'],
    revisar: true,
  }
  const alterar = (mudar: (p: PropostaProva) => void) => {
    mudar(proposta)
    void rerender({
      proposta: { ...proposta, questoes: [...proposta.questoes] },
      alterar,
    })
  }
  const { rerender } = render(PropostaProvaView, { proposta, alterar })

  expect(screen.getByText('conferir')).toBeInTheDocument()

  const inputCodigo = screen.getByLabelText('Código da prova') as HTMLInputElement
  await userEvent.clear(inputCodigo)
  await userEvent.type(inputCodigo, 'EE1 26.1')
  inputCodigo.blur()
  expect(proposta.codigo).toBe('EE1 26.1')

  const inputSem = screen.getByLabelText('Semestre da prova') as HTMLInputElement
  await userEvent.type(inputSem, '2026.1')
  inputSem.blur()
  expect(proposta.semestre).toBe('2026.1')
  expect(proposta.revisar).toBe(false)

  await userEvent.click(screen.getByRole('button', { name: 'Remover questão 2' }))
  expect(proposta.questoes.map((q) => q.rotulo)).toEqual(['1'])
})
