import { render, screen, waitFor, within } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { EstimativaProvasSaida, ProvasSaida } from '../api/tipos'
import { estadoMateria } from '../estado/materia.svelte'
import { painel, topico } from '../teste-dados'
import ProvasAntigas from './ProvasAntigas.svelte'

const secao11 = { secao_id: 10, codigo: '1.1', titulo: 'Vetores', fonte_id: 2, caminho: 'fontes/livros/ga.pdf', pagina_pdf_ini: 5 }

function dadosProvas(): ProvasSaida {
  return {
    provas: [
      {
        id: 101, codigo: 'EE1 26.1', titulo: 'EE1 26.1', semestre: '2026.1', fonte_id: 20,
        questoes: [
          {
            id: 501, rotulo: '1', ordem: 1, enunciado_md: 'Calcule u x v.', pagina_pdf: 1,
            topicos: [{ id: 1, titulo: 'Produto vetorial', unidade: 1, origem: 'agente', confianca: 0.9 }],
            fora_ementa: false, classificada: true,
          },
          {
            id: 502, rotulo: '2', ordem: 2, enunciado_md: 'Questão sem tópico.', pagina_pdf: 1,
            topicos: [], fora_ementa: false, classificada: false,
          },
        ],
      },
      {
        id: 102, codigo: 'Final 25.2', titulo: 'Final 25.2', semestre: '2025.2', fonte_id: 21,
        questoes: [
          {
            id: 503, rotulo: '1', ordem: 1, enunciado_md: 'Ache a elipse.', pagina_pdf: 1,
            topicos: [{ id: 2, titulo: 'Elipse', unidade: 2, origem: 'agente', confianca: 0.9 }],
            fora_ementa: false, classificada: true,
          },
          {
            id: 504, rotulo: '2', ordem: 2, enunciado_md: 'Resolva o sistema por matrizes.', pagina_pdf: 1,
            topicos: [], fora_ementa: true, classificada: true,
          },
        ],
      },
    ],
    topicos: [
      { id: 1, titulo: 'Produto vetorial', unidade: 1, secao: secao11 },
      { id: 2, titulo: 'Elipse', unidade: 2, secao: null },
    ],
    resolucoes: {},
    pendentes_classificacao: 1,
    total_questoes: 4,
  }
}

let respostaProvas: ProvasSaida
let respostaEst: EstimativaProvasSaida
let estadoIA: Record<string, unknown>

beforeEach(() => {
  respostaProvas = dadosProvas()
  respostaEst = { questoes: 1, lotes: 1, custo_estimado_brl: 0.12, pode: true, motivo: null }
  estadoIA = { estado: 'nenhuma', lote_atual: 0, total_lotes: 0, classificadas: 0, total_questoes: 0, custo_brl: 0, avisos: [], erro: null, motivo: null, total_mes: null, teto: null }
  const p = painel({
    unidade: 1,
    unidade_atual: 1,
    topicos: [topico(1, 'visto', { titulo: 'Produto vetorial' })],
    marcacoes: { '501': 'ok' },
  })
  Object.assign(estadoMateria, { uid: 'ab', unidade: 1, painel: p, carregando: false })
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const json = (d: unknown, status = 200) => new Response(JSON.stringify(d), { status, headers: { 'content-type': 'application/json' } })
    if (url.endsWith('/provas')) return json(respostaProvas)
    if (url.includes('/provas/classificacao/estimativa')) return json(respostaEst)
    if (url.endsWith('/provas/classificacao') && init?.method === 'POST') {
      estadoIA = { ...estadoIA, estado: 'classificando', total_lotes: 1, total_questoes: 1 }
      return json(estadoIA, 202)
    }
    if (url.endsWith('/provas/classificacao')) return json(estadoIA)
    if (url.includes('/provas/questoes/') && init?.method === 'PUT') {
      const corpo = JSON.parse(init.body as string) as { topico_ids: number[]; fora_ementa: boolean }
      return json({
        id: 501, rotulo: '1', ordem: 1, enunciado_md: 'Calcule u x v.', pagina_pdf: 1,
        topicos: corpo.topico_ids.map((id) => {
          const t = respostaProvas.topicos.find((x) => x.id === id)!
          return { id, titulo: t.titulo, unidade: t.unidade, origem: 'manual', confianca: 1 }
        }),
        fora_ementa: corpo.fora_ementa && corpo.topico_ids.length === 0,
        classificada: corpo.topico_ids.length > 0 || corpo.fora_ementa,
      })
    }
    if (url.includes('/agente/') || url.endsWith('/fontes') || url.includes('/exercicios/')) return json({}, 404)
    return json({})
  }))
})

afterEach(() => vi.unstubAllGlobals())

const grupoEscopo = () => screen.getByRole('group', { name: 'Questões de' })
const opcao = (nome: string) => screen.getByRole('button', { name: nome })

test('escopo de estudo: a unidade por padrão, todas as unidades, e "fora da ementa" pelo pé da lista', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  expect(await screen.findByRole('region', { name: 'Provas de 2026.1' })).toBeInTheDocument()
  // na 1ª unidade, Q1 (#501) aparece; a Final 25.2 (2ª unidade + fora da ementa) não
  expect(screen.queryByRole('region', { name: 'Provas de 2025.2' })).toBeNull()
  expect(opcao('1ª unidade')).toHaveAttribute('aria-pressed', 'true')

  await userEvent.click(opcao('Todas as unidades'))
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: '1 fora da ementa' }))
  expect(grupoEscopo()).toHaveTextContent('Fora da ementa')
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Provas de 2026.1' })).toBeNull()

  await userEvent.click(screen.getByRole('button', { name: 'Voltar para a unidade' }))
  expect(opcao('1ª unidade')).toHaveAttribute('aria-pressed', 'true')
})

test('a questão sem tópico some da unidade e aparece pelo link "sem tópico" da linha da IA', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: '1 questão sem tópico' }))
  expect(grupoEscopo()).toHaveTextContent('Sem tópico')
  expect(screen.getByRole('button', { name: 'EE1 26.1 #2' })).toBeInTheDocument()
})

test('o começo mostra quantas questões, feitas e para revisar, e abre a próxima não feita da mais recente', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const inicio = await screen.findByRole('region', { name: 'Por onde começar' })
  // 1ª unidade: só a #501, já feita
  expect(inicio).toHaveTextContent('1ª unidade')
  expect(inicio).toHaveTextContent('1 questão')
  expect(inicio).toHaveTextContent('1 feita')
  expect(inicio).toHaveTextContent('Todas feitas e revisadas.')

  await userEvent.click(opcao('Todas as unidades'))
  expect(inicio).toHaveTextContent('2 questões')
  await userEvent.click(within(inicio).getByRole('button', { name: 'Continuar pela mais recente' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Final 25.2 #1' })).toBeInTheDocument()
})

test('"Não feitas" esconde as feitas, mas a questão aberta continua na lista depois de marcada', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Só não feitas' }))
  expect(screen.getByText('Todas as questões daqui já foram feitas.')).toBeInTheDocument()

  await userEvent.click(opcao('Todas as unidades'))
  await userEvent.click(screen.getByRole('button', { name: 'Final 25.2 #1' }))
  estadoMateria.painel!.marcacoes['503'] = 'ok'
  expect(await screen.findByRole('button', { name: 'Final 25.2 #1, acerto' })).toBeInTheDocument()
})

test('quantas foram feitas fica no título da prova (não como nota ao lado)', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await screen.findByRole('region', { name: 'Provas de 2026.1' })
  const codigo = screen.getByRole('region', { name: 'Provas de 2026.1' }).querySelector('.codigo')!
  expect(codigo.getAttribute('title')).toBe('EE1 26.1 · 1 de 1 feitas')
  expect(screen.getByRole('region', { name: 'Provas de 2026.1' }).querySelector('.placar')).toBeNull()
})

test('classifica pendentes com IA em segundo plano, acompanha polling e recarrega', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel!, intervalo: 5 })
  const botao = await screen.findByRole('button', { name: /Classificar com IA/ })
  expect(screen.getByText(/1 questão sem tópico/)).toBeInTheDocument()

  await userEvent.click(botao)
  respostaProvas = { ...respostaProvas, pendentes_classificacao: 0 }
  estadoIA = { ...estadoIA, estado: 'pronto', lote_atual: 1, total_lotes: 1, classificadas: 1, custo_brl: 0.1 }

  expect(await screen.findByRole('button', { name: 'Reclassificar todas' })).toBeInTheDocument()
  expect(screen.queryByText(/questão sem tópico/)).toBeNull()
})

test('"Reclassificar todas" mostra quantas questões e o custo antes de gastar', async () => {
  respostaProvas = { ...dadosProvas(), pendentes_classificacao: 0 }
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Reclassificar todas' }))
  const alerta = await screen.findByRole('alert')
  expect(alerta).toHaveTextContent('Reclassificar 1 questões com IA, ≈ R$ 0,12?')
  const posts = () => (fetch as unknown as { mock: { calls: [string, RequestInit?][] } }).mock.calls.filter(([, i]) => i?.method === 'POST')
  expect(posts()).toHaveLength(0)
  await userEvent.click(within(alerta).getByRole('button', { name: 'Cancelar' }))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('chips de tópico no detalhe editam tópicos à mão via PUT', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))

  const detalhe = screen.getByRole('region', { name: 'Tópicos da questão' })
  // em repouso, os tópicos são uma linha de texto sob o título; os controles aparecem em "editar"
  expect(detalhe).toHaveTextContent('Produto vetorial')
  expect(detalhe).toHaveTextContent('pela IA')
  expect(within(detalhe).queryByRole('button', { name: /^Adicionar tópico/ })).toBeNull()
  await userEvent.click(within(detalhe).getByRole('button', { name: 'editar' }))

  await userEvent.click(within(detalhe).getByRole('button', { name: /^Adicionar tópico/ }))
  await userEvent.click(within(detalhe).getByRole('option', { name: /^Elipse/ }))
  expect(await within(detalhe).findByText('Elipse')).toBeInTheDocument()
})

test('link profundo de Hoje abre questão fora do filtro padrão ajustando o filtro', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel!, questao: 504 })
  expect(await screen.findByRole('heading', { level: 2, name: 'Final 25.2 #2' })).toBeInTheDocument()
})

test('logo depois de importar (nada classificado) mostra as provas sem tópico, sem "Reclassificar"; ao classificar volta para a unidade', async () => {
  respostaProvas = dadosProvas()
  for (const p of respostaProvas.provas) for (const q of p.questoes) Object.assign(q, { topicos: [], fora_ementa: false, classificada: false })
  respostaProvas.pendentes_classificacao = respostaProvas.total_questoes
  render(ProvasAntigas, { painel: estadoMateria.painel!, intervalo: 5 })

  expect(await screen.findByRole('region', { name: 'Provas de 2026.1' })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()
  expect(grupoEscopo()).toHaveTextContent('Sem tópico')
  expect(screen.queryByRole('button', { name: 'Reclassificar todas' })).toBeNull()

  await userEvent.click(screen.getByRole('button', { name: /Classificar com IA/ }))
  respostaProvas = dadosProvas()
  estadoIA = { ...estadoIA, estado: 'pronto', lote_atual: 1, total_lotes: 1, classificadas: 4, custo_brl: 0.1 }
  expect(await screen.findByRole('button', { name: 'Reclassificar todas' })).toBeInTheDocument()
  expect(opcao('1ª unidade')).toHaveAttribute('aria-pressed', 'true')
  expect(screen.queryByRole('region', { name: 'Provas de 2025.2' })).toBeNull()
})

test('o código da prova não se repete quando o título é igual a ele', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  const cabeca = screen.getByRole('heading', { level: 2, name: 'EE1 26.1 #1' }).parentElement!
  expect(cabeca.textContent).not.toMatch(/#1\s*EE1 26\.1/)
})

test('a situação liga e desliga no mesmo botão', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const so = await screen.findByRole('button', { name: 'Só não feitas' })
  await userEvent.click(so)
  expect(so).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(so)
  expect(so).toHaveAttribute('aria-pressed', 'false')
})

test('"fora da ementa" não ganha o botão de começar: só "Ver mesmo assim"', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: '1 fora da ementa' }))
  const inicio = screen.getByRole('region', { name: 'Por onde começar' })
  expect(within(inicio).queryByRole('button', { name: /pela mais recente/ })).toBeNull()
  expect(within(inicio).getByRole('button', { name: 'Ver mesmo assim' })).toBeInTheDocument()
})

test('a questão aberta diz em que ponto da lista está', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Todas as unidades' }))
  await userEvent.click(screen.getByRole('button', { name: 'Final 25.2 #1' }))
  expect(screen.getByRole('region', { name: 'Tópicos da questão' })).toHaveTextContent('2 de 2')
})

test('o começo mostra os tópicos que mais caem e um clique filtra por eles', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const inicio = await screen.findByRole('region', { name: 'Por onde começar' })
  expect(inicio).toHaveTextContent('Mais cobrados')
  await userEvent.click(within(inicio).getByRole('button', { name: /^Produto vetorial/ }))
  expect(screen.getByRole('button', { name: /^Tópico: Produto vetorial/ })).toBeInTheDocument()
})

test('o menu de tópico diz quantas questões cada tópico tem', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: /^Tópico:/ }))
  expect(screen.getByRole('option', { name: /Produto vetorial/ })).toHaveTextContent('em 1 prova')
})

test('a questão da prova amplia dentro do app e fecha com Esc', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  await userEvent.click(screen.getByTitle('Ampliar'))
  const caixa = screen.getByRole('dialog', { name: /ampliada/ })
  expect(caixa).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: /ampliada/ })).toBeNull()
  // o Esc fechou só a ampliação: a questão continua aberta
  expect(screen.getByRole('heading', { level: 2, name: 'EE1 26.1 #1' })).toBeInTheDocument()
})

test('"Só 2025–26" recorta as provas dos dois últimos anos e desliga no mesmo botão', async () => {
  respostaProvas = dadosProvas()
  respostaProvas.provas[1].semestre = '2023.2'
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Todas as unidades' }))
  expect(screen.getByRole('region', { name: 'Provas de 2023.2' })).toBeInTheDocument()
  const recentes = screen.getByRole('button', { name: 'Só 2025–26' })
  await userEvent.click(recentes)
  expect(recentes).toHaveAttribute('aria-pressed', 'true')
  expect(screen.queryByRole('region', { name: 'Provas de 2023.2' })).toBeNull()
  await userEvent.click(recentes)
  expect(screen.getByRole('region', { name: 'Provas de 2023.2' })).toBeInTheDocument()
})

test('trocar de unidade fecha a questão aberta (ela era da outra unidade)', async () => {
  const { rerender } = render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  expect(screen.getByRole('heading', { level: 2, name: 'EE1 26.1 #1' })).toBeInTheDocument()
  await rerender({ painel: { ...estadoMateria.painel!, unidade: 2 } })
  expect(screen.queryByRole('heading', { level: 2, name: 'EE1 26.1 #1' })).toBeNull()
  expect(screen.getByRole('region', { name: 'Por onde começar' })).toBeInTheDocument()
})

test('com a questão ampliada, 1 2 3 marcam sem fechar', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  await userEvent.click(screen.getByTitle('Ampliar'))
  const caixa = screen.getByRole('dialog', { name: /ampliada/ })
  await userEvent.keyboard('2')
  await waitFor(() => expect(within(caixa).getByTitle('Errei')).toHaveAttribute('aria-pressed', 'true'))
  expect(caixa).toBeInTheDocument()
  expect(within(caixa).getByRole('group', { name: 'Marcar' })).toBeInTheDocument()
})

test('"fora da ementa" vale todos os anos, mesmo com "Só 2025–26" ligado (bate com a contagem do pé)', async () => {
  respostaProvas = dadosProvas()
  respostaProvas.provas[1].semestre = '2022.2'
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: /^Só \d{4}/ }))
  await userEvent.click(screen.getByRole('button', { name: '1 fora da ementa' }))
  expect(screen.getByRole('region', { name: 'Provas de 2022.2' })).toBeInTheDocument()
})

test('questão já marcada: o "Próxima" do cabeçalho vira "Próxima a fazer" (no toque não há N)', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Todas as unidades' }))
  await userEvent.click(screen.getByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  await userEvent.click(screen.getByRole('button', { name: 'Próxima a fazer ›' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Final 25.2 #1' })).toBeInTheDocument()
})
