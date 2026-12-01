import { fireEvent, render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import AreaSoltar from './AreaSoltar.svelte'

function colar(alvo: Node, dados: { arquivos?: File[]; texto?: string }) {
  return fireEvent.paste(alvo, {
    clipboardData: { files: dados.arquivos ?? [], getData: (tipo: string) => (tipo === 'text/plain' ? dados.texto ?? '' : '') },
  })
}

test('aceita PDF, fotos e texto', () => {
  render(AreaSoltar, { onarquivos: vi.fn() })
  expect(screen.getByLabelText('Escolher arquivos').getAttribute('accept'))
    .toBe('application/pdf,.pdf,image/jpeg,image/png,image/webp,.txt,text/plain')
})

test('Ctrl+V de um print vira um PNG', async () => {
  const onarquivos = vi.fn()
  render(AreaSoltar, { onarquivos })
  await colar(document.body, { arquivos: [new File(['x'], 'image.png', { type: 'image/png' })] })
  const [[arquivos]] = onarquivos.mock.calls
  expect(arquivos).toHaveLength(1)
  expect(arquivos[0].name).toMatch(/^colado-\d{4}-\d{2}-\d{2}-\d{4}\.png$/)
})

test('Ctrl+V de texto vira um .txt', async () => {
  const onarquivos = vi.fn()
  render(AreaSoltar, { onarquivos })
  await colar(document.body, { texto: 'Prova 1: 30/09 às 8h — sala E2' })
  const [[[arquivo]]] = onarquivos.mock.calls
  expect(arquivo.name).toMatch(/^colado-.*\.txt$/)
  expect(await arquivo.text()).toBe('Prova 1: 30/09 às 8h — sala E2')
})

test('texto curto ou colado dentro de um campo não envia', async () => {
  const onarquivos = vi.fn()
  render(AreaSoltar, { onarquivos })
  await colar(document.body, { texto: '19 caracteres aqui.' })
  const campo = document.createElement('input')
  document.body.appendChild(campo)
  await colar(campo, { texto: 'Um texto bem comprido colado num campo de edição' })
  expect(onarquivos).not.toHaveBeenCalled()
  campo.remove()
})

test('Colar texto abre uma caixa e envia o conteúdo', async () => {
  const onarquivos = vi.fn()
  render(AreaSoltar, { onarquivos })
  await userEvent.click(screen.getByRole('button', { name: 'Colar texto' }))
  await userEvent.type(screen.getByLabelText('Texto para importar'), 'Aula 1: vetores no plano')
  await userEvent.click(screen.getByRole('button', { name: 'Enviar' }))
  const [[[arquivo]]] = onarquivos.mock.calls
  expect(arquivo.name).toMatch(/\.txt$/)
  expect(await arquivo.text()).toBe('Aula 1: vetores no plano')
})
