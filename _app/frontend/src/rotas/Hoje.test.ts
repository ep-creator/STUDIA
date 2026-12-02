import { render, screen, waitFor, within } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Hoje as DadosHoje } from '../api/tipos'
import { pedido } from '../estado/pedido.svelte'
import { painel, painelVazio } from '../teste-dados'
import Hoje from './Hoje.svelte'

const secao = { secao_id: 5, codigo: '15.5', titulo: 'Aplicações', fonte_id: 2, caminho: 'fontes/livros/s.pdf', pagina_pdf_ini: 1012 }

function dados(extra: Partial<DadosHoje> = {}): DadosHoje {
  return {
    data: '2026-11-05', unidade: 3, reta_final: false, tem_datas: true, prova_passada: null, unidade_atual: 3,
    prova: { data: '2026-11-30', hora_inicio: null, unidade: 3, dias: 25 },
    sessao: {
      id: 1, codigo: 'S3', data: '2026-11-05', unidade: 3, titulo: '15.5 Aplicações', detalhe: 'massa, centro de massa',
      estado: 'hoje', trabalhadas: 2, total: 3, secoes: [secao],
      resumos: [{ id: 40, titulo: '15.5 Aplicações de Integrais Duplas' }],
      formulas: [{ id: 7, titulo: 'Massa de uma lâmina (15.5)' }, { id: 8, titulo: 'Momentos (15.5)' }],
      questoes: [
        { id: 159, rotulo: '11', lista_id: 12, lista_codigo: '15.5', unidade: 3, estado: null, resolucao_id: 52, trabalhada: true },
        { id: 160, rotulo: '18', lista_id: 12, lista_codigo: '15.5', unidade: 3, estado: null, resolucao_id: null, trabalhada: false },
        { id: 201, rotulo: '8', lista_id: 19, lista_codigo: 'L5', unidade: 3, estado: 'err', resolucao_id: null, trabalhada: true },
      ],
    },
    atrasadas: [],
    proximos: [
      { tipo: 'sessao', data: '2026-11-05', hora_inicio: null, codigo: 'S3', titulo: '15.5 Aplicações', estado: 'hoje', unidade: 3, trabalhadas: 2, total: 3 },
      { tipo: 'sessao', data: '2026-11-07', hora_inicio: null, codigo: 'S4', titulo: 'Triplas', estado: 'futura', unidade: 3, trabalhadas: 0, total: 4 },
      { tipo: 'prova', data: '2026-11-12', hora_inicio: '14:00', codigo: null, titulo: '', estado: null, unidade: 3, trabalhadas: 0, total: 0 },
    ],
    revisar: [
      { lista_id: 1, lista_codigo: '14.1', lista_titulo: 'Funções', unidade: 1, eh_prova: false, questoes: [{ id: 4, rotulo: '46', estado: 'err', enunciado: '' }] },
    ],
    topicos: [
      { id: 13, titulo: 'Integrais em polares', estado: 'falta praticar', secoes: ['15.4'], total: 13, trabalhadas: 4, ok: 0, err: 1, dub: 0, ultima_aula: '2026-11-01' },
      { id: 14, titulo: 'Aplicações', estado: 'hoje', secoes: ['15.5'], total: 4, trabalhadas: 0, ok: 0, err: 0, dub: 0, ultima_aula: null },
      { id: 19, titulo: 'Aula extra', estado: 'a seguir', secoes: [], total: 0, trabalhadas: 0, ok: 0, err: 0, dub: 0, ultima_aula: null },
    ],
    ...extra,
  }
}

let resposta: DadosHoje
beforeEach(() => {
  resposta = dados()
  pedido.questao = null
  pedido.documento = null
  pedido.fonte = null
  location.hash = '#/m/ab/u/3/painel'
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(resposta), { headers: { 'content-type': 'application/json' } })))
})
afterEach(() => vi.unstubAllGlobals())

const p3 = painel({ unidade: 3, unidade_atual: 3 })

test('a sessão de hoje é o foco, com o material a um clique', async () => {
  render(Hoje, { painel: p3 })
  const sessao = await screen.findByRole('region', { name: /Sessão de hoje/ })
  expect(within(sessao).getByRole('heading', { name: '15.5 Aplicações' })).toBeInTheDocument()
  expect(sessao).toHaveTextContent('massa, centro de massa')
  await userEvent.click(within(sessao).getByRole('button', { name: /15\.5 no livro/ }))
  expect(pedido.fonte).toEqual({ id: 2, pagina: 1012 })
  expect(location.hash).toBe('#/m/ab/u/3/documentos')
  await userEvent.click(within(sessao).getByRole('button', { name: /Resumo/ }))
  expect(pedido.documento).toBe(40)
  expect(within(sessao).getByRole('link', { name: /2 fórmulas/ })).toHaveAttribute('href', '#/m/ab/u/3/formulario')
})

test('questões da sessão por lista; clicar abre Praticar dentro da sessão', async () => {
  render(Hoje, { painel: p3 })
  const sessao = await screen.findByRole('region', { name: /Sessão de hoje/ })
  const q18 = within(sessao).getByRole('button', { name: '15.5 #18' })
  await userEvent.click(q18)
  expect(location.hash).toBe('#/m/ab/u/3/listas/160?sessao=1')
  expect(within(sessao).getByRole('button', { name: /L5 #8, errei/ })).toBeInTheDocument()
  expect(within(sessao).getByRole('button', { name: /15\.5 #11, resolvida/ })).toBeInTheDocument()
})

test('a sessão começada mostra quantas faltam; a ação continua pela primeira não trabalhada', async () => {
  render(Hoje, { painel: p3 })
  const sessao = await screen.findByRole('region', { name: /Sessão de hoje/ })
  expect(sessao).toHaveTextContent('2 de 3')
  expect(screen.getByRole('region', { name: 'Próximos 7 dias' })).toHaveTextContent('2/3')
  await userEvent.click(screen.getByRole('button', { name: 'Continuar pelas questões' }))
  expect(location.hash).toBe('#/m/ab/u/3/listas/160?sessao=1')
})

test('sessão feita: a ação forte passa a ser revisar o que ficou marcado', async () => {
  const base = dados()
  resposta = dados({
    sessao: { ...base.sessao!, estado: 'feita', trabalhadas: 3, total: 3, questoes: base.sessao!.questoes.map((q) => ({ ...q, estado: 'ok', trabalhada: true })) },
  })
  render(Hoje, { painel: p3 })
  await userEvent.click(await screen.findByRole('button', { name: 'Revisar 1 questão marcada' }))
  expect(location.hash).toBe('#/m/ab/u/1/listas/4')
})

test('na reta final a ação forte é revisar, mesmo com a sessão por fazer', async () => {
  resposta = dados({ reta_final: true, prova: { data: '2026-11-08', hora_inicio: null, unidade: 3, dias: 3 } })
  render(Hoje, { painel: p3 })
  expect(await screen.findByRole('button', { name: 'Revisar 1 questão marcada' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /pelas questões/ })).toBeNull()
})

test('para revisar: a unidade da aba; as outras recolhidas, e abrem na unidade certa', async () => {
  render(Hoje, { painel: p3 })
  const revisar = await screen.findByRole('region', { name: 'Para revisar' })
  expect(revisar).toHaveTextContent('Nada para revisar nesta unidade.')
  expect(within(revisar).queryByRole('button', { name: '14.1 #46, errei' })).toBeNull()
  await userEvent.click(within(revisar).getByRole('button', { name: 'De outras unidades (1)' }))
  expect(revisar).toHaveTextContent('1ª unidade')
  await userEvent.click(within(revisar).getByRole('button', { name: '14.1 #46, errei' }))
  expect(location.hash).toBe('#/m/ab/u/1/listas/4')
})

test('próximos 7 dias e tópicos com estado derivado', async () => {
  render(Hoje, { painel: p3 })
  const proximos = await screen.findByRole('region', { name: 'Próximos 7 dias' })
  expect(proximos).toHaveTextContent('S4')
  expect(proximos).toHaveTextContent('Prova')
  expect(within(proximos).getByRole('link', { name: /Plano completo/ })).toHaveAttribute('href', '#/m/ab/u/3/cronograma')
  // só os tópicos que pedem algo agora (o de hoje e os de pouca prática); o mapa inteiro fica em Tópicos
  const topicos = screen.getByRole('region', { name: 'Tópicos para cuidar' })
  expect(topicos).toHaveTextContent('Integrais em polares')
  expect(topicos).not.toHaveTextContent('falta praticar')   // o título da seção já diz; a linha mostra só o placar
  expect(topicos).toHaveTextContent('4/13')
  expect(within(topicos).getByText('hoje')).toBeInTheDocument()
  expect(topicos).not.toHaveTextContent('Aula extra')
  expect(within(topicos).getByRole('link', { name: /Todos os tópicos/ })).toHaveAttribute('href', '#/m/ab/u/3/topicos')
})

test('prova da unidade no cabeçalho; reta final só com 7 dias ou menos', async () => {
  render(Hoje, { painel: p3 })
  expect(await screen.findByText(/Prova da 3ª unidade em 25 dias/)).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: /Reta final/ })).toBeNull()
})

test('reta final: dias, o que revisar e a folha de fórmulas', async () => {
  resposta = dados({ reta_final: true, prova: { data: '2026-11-08', hora_inicio: null, unidade: 3, dias: 3 } })
  render(Hoje, { painel: p3 })
  const reta = await screen.findByRole('region', { name: /Reta final/ })
  expect(reta).toHaveTextContent('3 dias')
  expect(reta).toHaveTextContent('1 questão para revisar')
  expect(within(reta).getByRole('link', { name: /Folha de fórmulas/ })).toBeInTheDocument()
  const { ia } = await import('../estado/ia.svelte')
  await userEvent.click(within(reta).getByRole('button', { name: 'Plano de revisão com a IA' }))
  expect([ia.aberta, ia.papel, ia.pendente]).toEqual([true, 'estrategista', null])   // abre a gaveta, não gasta
})

test('sem sessão no plano: frase curta e o caminho para o plano', async () => {
  resposta = dados({ sessao: null, proximos: [] })
  render(Hoje, { painel: p3 })
  expect(await screen.findByText(/Nenhuma sessão marcada/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Abrir o plano' })).toHaveAttribute('href', '#/m/ab/u/3/cronograma')
})

test('matéria vazia leva a adicionar material', async () => {
  resposta = dados({ unidade: null, prova: null, sessao: null, proximos: [], revisar: [], topicos: [] })
  render(Hoje, { painel: painelVazio })
  await waitFor(() => expect(screen.getByRole('region', { name: 'Primeiros passos' })).toBeInTheDocument())
  expect(screen.getByRole('link', { name: /Adicionar material/ })).toHaveAttribute('href', '#/m/ab/importar')
})

test('o que ficou para trás é um número com um primeiro passo (a sessão mais antiga), não uma fila de códigos', async () => {
  resposta = dados({ atrasadas: [{ id: 7, codigo: 'S1', titulo: 'Polares', faltam: 4 }, { id: 8, codigo: 'S2', titulo: 'Áreas', faltam: 1 }] })
  render(Hoje, { painel: p3 })
  const resumo = await screen.findByText('5 questões ficaram de 2 sessões passadas:')
  expect(resumo).toHaveAttribute('title', 'S1 Polares (4) · S2 Áreas (1)')
  expect(screen.getByRole('link', { name: 'recuperar pela S1 →' })).toHaveAttribute('href', '#/m/ab/u/3/listas?sessao=7')
  expect(screen.getByRole('link', { name: 'ver no plano' })).toHaveAttribute('href', '#/m/ab/u/3/cronograma')
})

test('trocar de unidade não deixa a tela da anterior à vista, e a resposta não dispara outro pedido', async () => {
  const pedidos = vi.fn(async () => new Response(JSON.stringify(resposta), { headers: { 'content-type': 'application/json' } }))
  vi.stubGlobal('fetch', pedidos)
  const { rerender } = render(Hoje, { painel: p3 })
  await screen.findByRole('region', { name: /Sessão de hoje/ })
  expect(pedidos).toHaveBeenCalledTimes(1)                       // a resposta chegou e não pediu de novo
  await rerender({ painel: painel({ unidade: 1, unidade_atual: 3 }) })
  expect(screen.queryByRole('region', { name: /Sessão de hoje/ })).toBeNull()   // some até a da 1ª chegar
})

test('para revisar com provas antigas: suporta mesma prova em várias unidades e sem unidade, abrindo ?aba=provas', async () => {
  resposta = dados({
    revisar: [
      { lista_id: 50, lista_codigo: 'Final 26.1', lista_titulo: 'Final 26.1', unidade: 3, eh_prova: true, questoes: [{ id: 801, rotulo: '2', estado: 'err', enunciado: '' }] },
      { lista_id: 50, lista_codigo: 'Final 26.1', lista_titulo: 'Final 26.1', unidade: 1, eh_prova: true, questoes: [{ id: 800, rotulo: '1', estado: 'dub', enunciado: '' }] },
      { lista_id: 51, lista_codigo: 'EE1 23.1', lista_titulo: 'EE1 23.1', unidade: null, eh_prova: true, questoes: [{ id: 802, rotulo: '4', estado: 'err', enunciado: '' }] },
    ],
  })
  render(Hoje, { painel: p3 })
  const revisar = await screen.findByRole('region', { name: 'Para revisar' })
  // unidade 3 e unidade null (sem tópico) aparecem logo no bloco visível
  expect(revisar).toHaveTextContent('Final 26.1')
  expect(revisar).toHaveTextContent('EE1 23.1')
  expect(revisar.textContent).not.toMatch(/EE1 23\.1\s*EE1 23\.1/)   // código igual ao título aparece uma vez só
  await userEvent.click(within(revisar).getByRole('button', { name: 'EE1 23.1 #4, errei' }))
  expect(location.hash).toBe('#/m/ab/u/3/listas/802?aba=provas')

  await userEvent.click(within(revisar).getByRole('button', { name: 'De outras unidades (1)' }))
  await userEvent.click(within(revisar).getByRole('button', { name: 'Final 26.1 #1, dúvida' }))
  expect(location.hash).toBe('#/m/ab/u/1/listas/800?aba=provas')
})


test('para revisar junta numa linha a mesma prova com questões desta unidade e sem tópico', async () => {
  resposta = dados({
    revisar: [
      { lista_id: 50, lista_codigo: 'Final 26.1', lista_titulo: 'Final 26.1', unidade: 3, eh_prova: true, questoes: [{ id: 803, rotulo: '4', estado: 'err', enunciado: '' }] },
      { lista_id: 50, lista_codigo: 'Final 26.1', lista_titulo: 'Final 26.1', unidade: null, eh_prova: true, questoes: [{ id: 801, rotulo: '2', estado: 'dub', enunciado: '' }] },
    ],
  })
  render(Hoje, { painel: p3 })
  const revisar = await screen.findByRole('region', { name: 'Para revisar' })
  expect(within(revisar).getAllByText('Final 26.1')).toHaveLength(1)
  const numeros = within(revisar).getAllByRole('button', { name: /^Final 26\.1 #/ }).map((b) => b.textContent)
  expect(numeros).toEqual(['2', '4'])
})
