import { render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import VisualizadorPdf from './VisualizadorPdf.svelte'

afterEach(() => vi.unstubAllGlobals())

test('modo páginas exibe PNG por página e navega entre páginas', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
  render(VisualizadorPdf, {
    uid: 'calc2',
    fonte: { id: 7, tipo: 'lista', titulo: 'Lista 1', caminho: 'fontes/listas/l1.pdf', paginas: 3 },
    paginaInicial: 1,
  })
  await userEvent.click(screen.getByRole('button', { name: 'Ver como páginas' }))
  const img = screen.getByAltText(/página 1/) as HTMLImageElement
  expect(img.getAttribute('src')).toContain('/api/materias/calc2/fontes/7/pagina/1')
  expect(screen.getByText('p. 1 de 3')).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Próxima ›' }))
  expect(screen.getByText('p. 2 de 3')).toBeInTheDocument()
  expect(screen.getByAltText(/página 2/).getAttribute('src')).toContain('/api/materias/calc2/fontes/7/pagina/2')
})

test('fonte de imagem aparece como imagem', () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
  render(VisualizadorPdf, { uid: 'calc2', fonte: { id: 8, tipo: 'outro', titulo: 'print', caminho: 'fontes/documentos/print.png', paginas: 1 } })
  const img = screen.getByAltText('print') as HTMLImageElement
  expect(img.getAttribute('src')).toContain('/arquivos/calc2/fontes/documentos/print.png')
  expect(screen.queryByRole('button', { name: 'Ver como páginas' })).toBeNull()
})

test('fonte de texto tem link para abrir', () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
  render(VisualizadorPdf, { uid: 'calc2', fonte: { id: 9, tipo: 'outro', titulo: 'colado', caminho: 'fontes/documentos/colado.txt', paginas: 1 } })
  const link = screen.getByRole('link', { name: 'abrir' }) as HTMLAnchorElement
  expect(link.getAttribute('href')).toContain('/arquivos/calc2/fontes/documentos/colado.txt')
})
