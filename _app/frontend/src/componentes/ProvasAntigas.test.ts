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
let simuladosFeitos: unknown[] = []
let marcacoesEnviadas: string[] = []

beforeEach(() => {
  sessionStorage.clear()
  simuladosFeitos = []
  marcacoesEnviadas = []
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
    if (url.endsWith('/provas/simulados') && (!init?.method || init.method === 'GET')) return json(simuladosFeitos)
    if (url.includes('/marcacoes/')) { marcacoesEnviadas.push(url); return json({ placar: null }) }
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

const grupoProvas = () => screen.getByRole('group', { name: 'Provas' })
const opcao = (nome: string) => screen.getByRole('button', { name: nome })
// a Final 25.2 #1 passa a cair na 1ª unidade (para ter duas provas no recorte padrão)
function finalNaPrimeiraUnidade() {
  respostaProvas.provas[1].questoes[0].topicos = [{ id: 1, titulo: 'Produto vetorial', unidade: 1, origem: 'agente', confianca: 0.9 }]
}

test('o filtro é por tipo de prova: Todas, EE1, Final (clicar de novo volta para Todas)', async () => {
  finalNaPrimeiraUnidade()
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  expect(await screen.findByRole('region', { name: 'Provas de 2026.1' })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()
  expect(opcao('Todas')).toHaveAttribute('aria-pressed', 'true')
  // sem os filtros antigos
  expect(screen.queryByRole('button', { name: 'Todas as unidades' })).toBeNull()
  expect(screen.queryByRole('button', { name: /^Tópico:/ })).toBeNull()

  await userEvent.click(opcao('Final'))
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Provas de 2026.1' })).toBeNull()
  await userEvent.click(opcao('Final'))
  expect(opcao('Todas')).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('region', { name: 'Provas de 2026.1' })).toBeInTheDocument()
})

test('"fora da ementa" pelo pé da lista, e o × volta para a unidade', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: '1 fora da ementa' }))
  expect(grupoProvas()).toHaveTextContent('Fora da ementa')
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Provas de 2026.1' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Voltar para a unidade' }))
  expect(opcao('Todas')).toHaveAttribute('aria-pressed', 'true')
})

test('a questão sem tópico aparece pelo link "sem tópico" da linha da IA', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: '1 questão sem tópico' }))
  expect(grupoProvas()).toHaveTextContent('Sem tópico')
  expect(screen.getByRole('button', { name: 'EE1 26.1 #2' })).toBeInTheDocument()
})

test('o começo é curto: título, o progresso (feitas/total) e os mais cobrados, que filtram ao clicar', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const inicio = await screen.findByRole('region', { name: 'Por onde começar' })
  expect(inicio).toHaveTextContent('1ª unidade')
  expect(inicio).toHaveTextContent('1/1')
  expect(inicio).toHaveTextContent('Mais cobrados')
  // sem os botões de começar/refazer: as questões se abrem pelos números
  expect(within(inicio).queryByRole('button', { name: /mais recente|Refazer/ })).toBeNull()
  const topico = within(inicio).getByRole('button', { name: /^Produto vetorial/ })
  await userEvent.click(topico)
  expect(topico).toHaveAttribute('aria-pressed', 'true')
  expect(grupoProvas()).toHaveTextContent('Produto vetorial')
  await userEvent.click(screen.getByRole('button', { name: 'Todos os tópicos' }))
  expect(topico).toHaveAttribute('aria-pressed', 'false')
})
test('um número fora do filtro abre a questão e diz de que assunto ela é', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const fora = await screen.findByRole('button', { name: 'EE1 26.1 #2, fora do filtro: Sem tópico' })
  expect(fora).toHaveAttribute('title', 'Sem tópico')
  await userEvent.click(fora)
  expect(await screen.findByRole('heading', { level: 2, name: 'EE1 26.1 #2' })).toBeInTheDocument()
})
test('da questão aberta dá para voltar ao começo', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  expect(screen.queryByRole('region', { name: 'Por onde começar' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: '← Voltar ao início' }))
  expect(screen.getByRole('region', { name: 'Por onde começar' })).toBeInTheDocument()
})

test('a questão aberta diz em que ponto da lista está e "Próxima a fazer" pula as feitas', async () => {
  finalNaPrimeiraUnidade()
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  expect(screen.getByRole('region', { name: 'Tópicos da questão' })).toHaveTextContent('1 de 2')
  await userEvent.click(screen.getByRole('button', { name: 'Próxima a fazer ›' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Final 25.2 #1' })).toBeInTheDocument()
})

test('logo depois de importar (nada classificado) mostra as provas sem tópico, sem "Reclassificar"; ao classificar volta para a unidade', async () => {
  respostaProvas = dadosProvas()
  for (const p of respostaProvas.provas) for (const q of p.questoes) Object.assign(q, { topicos: [], fora_ementa: false, classificada: false })
  respostaProvas.pendentes_classificacao = respostaProvas.total_questoes
  render(ProvasAntigas, { painel: estadoMateria.painel!, intervalo: 5 })

  expect(await screen.findByRole('region', { name: 'Provas de 2026.1' })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Provas de 2025.2' })).toBeInTheDocument()
  expect(grupoProvas()).toHaveTextContent('Sem tópico')
  expect(screen.queryByRole('button', { name: 'Reclassificar todas' })).toBeNull()

  await userEvent.click(screen.getByRole('button', { name: /Classificar com IA/ }))
  respostaProvas = dadosProvas()
  estadoIA = { ...estadoIA, estado: 'pronto', lote_atual: 1, total_lotes: 1, classificadas: 4, custo_brl: 0.1 }
  expect(await screen.findByRole('button', { name: 'Reclassificar todas' })).toBeInTheDocument()
  expect(opcao('Todas')).toHaveAttribute('aria-pressed', 'true')
  expect(screen.queryByRole('region', { name: 'Provas de 2025.2' })).toBeNull()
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

test('o código da prova não se repete quando o título é igual a ele', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'EE1 26.1 #1, acerto' }))
  const cabeca = screen.getByRole('heading', { level: 2, name: 'EE1 26.1 #1' }).parentElement!
  expect(cabeca.textContent).not.toMatch(/#1\s*EE1 26\.1/)
})

test('"fora da ementa" explica que não deve cair na prova', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: '1 fora da ementa' }))
  expect(screen.getByRole('region', { name: 'Por onde começar' })).toHaveTextContent('não devem cair na prova')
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

test('"Mais cobrados" mostra também como você está no tópico', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const inicio = await screen.findByRole('region', { name: 'Por onde começar' })
  expect(within(inicio).getByRole('button', { name: /^Produto vetorial: em 1 de 1 provas; você acertou 1 de 1$/ })).toBeInTheDocument()
})

test('"Para revisar" junta as ✗ e ? por tópico; abrir uma entra no modo revisão', async () => {
  finalNaPrimeiraUnidade()
  estadoMateria.painel!.marcacoes['503'] = 'err'
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const inicio = await screen.findByRole('region', { name: 'Por onde começar' })
  expect(inicio).toHaveTextContent('Para revisar')
  await userEvent.click(within(inicio).getByRole('button', { name: 'Final 25.2 #1, erro' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Final 25.2 #1' })).toBeInTheDocument()
  expect(grupoProvas()).toHaveTextContent('Revisando ✗ e ?')
  await userEvent.click(screen.getByRole('button', { name: 'Parar de revisar' }))
  expect(grupoProvas()).not.toHaveTextContent('Revisando')
})

test('o simulado começa pelo bloco do começo ou pelo código da prova no índice', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Fazer EE1 26.1 como simulado' }))
  expect(screen.getByRole('region', { name: 'Simulado EE1 26.1' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Sair' }))
  const inicio = screen.getByRole('region', { name: 'Por onde começar' })
  await userEvent.click(within(inicio).getByRole('button', { name: /^EE1 26\.1/ }))
  expect(screen.getByRole('region', { name: 'Simulado EE1 26.1' })).toBeInTheDocument()
})

test('simulado montado com os tópicos escolhidos (inclusive de outra unidade)', async () => {
  localStorage.clear()
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Montar com tópicos…' }))
  const montar = screen.getByRole('group', { name: 'Montar simulado com tópicos' })
  // começa com os tópicos da unidade marcados
  expect(within(montar).getByRole('checkbox', { name: /Produto vetorial/ })).toBeChecked()
  expect(within(montar).getByRole('button', { name: 'Começar com 1' })).toBeInTheDocument()
  // este semestre a 1ª unidade também cobra Elipse (da 2ª no programa)
  await userEvent.click(within(montar).getByRole('checkbox', { name: /Elipse/ }))
  await userEvent.click(within(montar).getByRole('button', { name: 'Começar com 2' }))
  expect(screen.getByRole('region', { name: 'Simulado Montado · 2 questões' })).toBeInTheDocument()
  // as não feitas vêm primeiro: a da Final 25.2 (a da EE1 já está marcada)
  expect(screen.getByText('Final 25.2 · questão 1')).toBeInTheDocument()
})

test('com o simulado aberto, as teclas do Praticar não mexem em nada escondido', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  await userEvent.click(await screen.findByRole('button', { name: 'Fazer EE1 26.1 como simulado' }))
  await userEvent.keyboard('n')
  await userEvent.keyboard('2')
  expect(marcacoesEnviadas).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Sair' }))
  expect(screen.queryByRole('heading', { level: 2, name: /#\d/ })).toBeNull()
})

test('"Todas" limpa o tópico escolhido e o título diz o tipo de prova', async () => {
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const inicio = await screen.findByRole('region', { name: 'Por onde começar' })
  await userEvent.click(within(inicio).getByRole('button', { name: /^Produto vetorial/ }))
  expect(opcao('Todas')).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(opcao('Todas'))
  expect(opcao('Todas')).toHaveAttribute('aria-pressed', 'true')
  expect(grupoProvas()).not.toHaveTextContent('Produto vetorial')
  await userEvent.click(opcao('EE1'))
  expect(within(screen.getByRole('region', { name: 'Por onde começar' })).getByRole('heading', { level: 2 })).toHaveTextContent('· EE1')
})

test('os simulados feitos aparecem com a data, a nota e o tempo', async () => {
  simuladosFeitos = [{ id: 1, titulo: 'EE3 26.1', feito_em: '2026-12-01T20:00:00', duracao_s: 3120, questoes: 5,
    acertos: 3, erros: 1, duvidas: 1, nota: 6.5, questao_ids: [501] }]
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const feitos = await screen.findByRole('list', { name: 'Simulados feitos' })
  expect(feitos).toHaveTextContent('01/12')
  expect(feitos).toHaveTextContent('6,5')
  expect(feitos).toHaveTextContent('3 ✓ de 5 · 52 min')
  // a linha abre as questões daquele simulado
  await userEvent.click(within(feitos).getByRole('button', { name: /EE3 26\.1/ }))
  expect(within(feitos).getByRole('button', { name: 'EE1 26.1 #1, acerto' })).toBeInTheDocument()
})

test('a prova já feita em simulado vai para o fim das sugestões, com a nota', async () => {
  respostaProvas = dadosProvas()
  respostaProvas.provas[1].questoes[0].topicos = [{ id: 1, titulo: 'Produto vetorial', unidade: 1, origem: 'agente', confianca: 0.9 }]
  simuladosFeitos = [{ id: 1, titulo: 'EE1 26.1', feito_em: '2026-12-01T20:00:00', duracao_s: 40, questoes: 2,
    acertos: 1, erros: 1, duvidas: 0, nota: 3.4, questao_ids: [501] }]
  render(ProvasAntigas, { painel: estadoMateria.painel! })
  const inicio = await screen.findByRole('region', { name: 'Por onde começar' })
  await within(inicio).findByText(/feito, 3,4/)
  const sugestoes = within(inicio).getAllByRole('button', { name: /^(EE1 26\.1|Final 25\.2) ·/ }).map((b) => b.textContent)
  expect(sugestoes[0]).toMatch(/^Final 25\.2/)
  expect(sugestoes[1]).toMatch(/^EE1 26\.1.*feito, 3,4/)
  expect(within(inicio).getByRole('list', { name: 'Simulados feitos' })).toHaveTextContent('40 s')
})
