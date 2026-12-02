import { render, screen, within } from '@testing-library/svelte'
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

// o filtro é o Seletor do app (a lista nativa abre branca no tema escuro)
const gatilhoFiltro = () => screen.getByRole('button', { name: /^Filtrar questões por tópico:/ })
async function filtrar(opcao: string) {
  await userEvent.click(gatilhoFiltro())
  await userEvent.click(screen.getByRole('option', { name: opcao }))
}

test('filtra por unidade ativa por padrão, permite Sem tópico / Fora da ementa e Só não feitas', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  expect(await screen.findByRole('region', { name: 'Provas de 2026.1' })).toBeInTheDocument()
  // No filtro da 1ª unidade, Q1 (#501) aparece, e Final 25.2 (U2 + fora da ementa) fica escondida
  expect(screen.queryByRole('region', { name: 'Provas de 2025.2' })).toBeNull()

  await filtrar('Todas as unidades')
  expect(await screen.findByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()

  await filtrar('Fora da ementa')
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Provas de 2026.1' })).toBeNull()

  await filtrar('Sem tópico')
  expect(screen.getByRole('region', { name: 'Provas de 2026.1' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Provas de 2025.2' })).toBeNull()

  // Todas + Só não feitas esconde Q1 marcada ('ok')
  await filtrar('Todos os tópicos da 1ª unidade')
  await userEvent.click(screen.getByLabelText('Só não feitas'))
  expect(screen.getByText('Nenhuma questão encontrada neste filtro.')).toBeInTheDocument()
})

test('classifica pendentes com IA em segundo plano, acompanha polling e recarrega', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel!, intervalo: 5 })
  const botao = await screen.findByRole('button', { name: /Classificar com IA/ })
  expect(screen.getByText(/1 questão sem tópico/)).toBeInTheDocument()

  await userEvent.click(botao)
  // Simula término no próximo poll
  respostaProvas = { ...respostaProvas, pendentes_classificacao: 0 }
  estadoIA = { ...estadoIA, estado: 'pronto', lote_atual: 1, total_lotes: 1, classificadas: 1, custo_brl: 0.1 }

  expect(await screen.findByRole('button', { name: 'Reclassificar todas' })).toBeInTheDocument()
  expect(screen.queryByText(/questão sem tópico/)).toBeNull()
})

test('chips de tópico no detalhe editam tópicos à mão via PUT', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))

  const detalhe = screen.getByRole('region', { name: 'Tópicos da questão' })
  // em repouso, os tópicos são uma linha de texto sob o título; os controles aparecem em "editar"
  expect(detalhe).toHaveTextContent('Produto vetorial')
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
  expect(gatilhoFiltro()).toHaveTextContent('Sem tópico')
  expect(screen.queryByRole('button', { name: 'Reclassificar todas' })).toBeNull()

  await userEvent.click(screen.getByRole('button', { name: /Classificar com IA/ }))
  respostaProvas = dadosProvas()
  estadoIA = { ...estadoIA, estado: 'pronto', lote_atual: 1, total_lotes: 1, classificadas: 4, custo_brl: 0.1 }
  expect(await screen.findByRole('button', { name: 'Reclassificar todas' })).toBeInTheDocument()
  expect(gatilhoFiltro()).toHaveTextContent('Todos os tópicos da 1ª unidade')
  expect(screen.queryByRole('region', { name: 'Provas de 2025.2' })).toBeNull()
})

test('o código da prova não se repete quando o título é igual a ele', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  const cabeca = screen.getByRole('heading', { level: 2, name: 'EE1 26.1 #1' }).parentElement!
  expect(cabeca.textContent).not.toMatch(/#1\s*EE1 26\.1/)
})
