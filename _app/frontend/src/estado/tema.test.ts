import { beforeEach, expect, test, vi } from 'vitest'

beforeEach(() => {
  vi.resetModules()
  localStorage.clear()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
})

test('tema padrão segue o sistema, no Editorial', async () => {
  const { tema, aplicarTema } = await import('./tema.svelte')
  expect(tema.modo).toBe('sistema')
  aplicarTema()
  expect(document.documentElement.dataset.tema).toBe('editorial-claro')
})

test('sistema escuro escolhe a versão escura', async () => {
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
  const { aplicarTema } = await import('./tema.svelte')
  aplicarTema()
  expect(document.documentElement.dataset.tema).toBe('editorial-escuro')
})

test('escolherModo salva só o modo e é relido', async () => {
  const primeiro = await import('./tema.svelte')
  primeiro.escolherModo('claro')
  expect(JSON.parse(localStorage.getItem('estudos.tema')!)).toEqual({ modo: 'claro' })
  expect(document.documentElement.dataset.tema).toBe('editorial-claro')
  vi.resetModules()
  const segundo = await import('./tema.svelte')
  expect(segundo.tema.modo).toBe('claro')
})

test('preferência antiga com identidade padrão vira editorial', async () => {
  localStorage.setItem('estudos.tema', JSON.stringify({ identidade: 'padrao', modo: 'escuro' }))
  const { tema, temaEfetivo } = await import('./tema.svelte')
  expect(tema.modo).toBe('escuro')
  expect(temaEfetivo()).toBe('editorial-escuro')
})

test('localStorage indisponível não quebra o tema', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('bloqueado') })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('bloqueado') })
  const { aplicarTema, escolherModo } = await import('./tema.svelte')
  expect(() => aplicarTema()).not.toThrow()
  expect(() => escolherModo('claro')).not.toThrow()
})

const tecla = (key: string, extra: Partial<KeyboardEvent> = {}) => ({ key, ctrlKey: false, altKey: false, metaKey: false, ...extra })

test('G cinco vezes seguidas libera os temas secretos e cinco de novo esconde', async () => {
  const { tema, contarTecla } = await import('./tema.svelte')
  const resultados = [0, 300, 600, 900, 1200].map((t) => contarTecla(tecla('g'), t))
  expect(resultados).toEqual([false, false, false, false, true])
  expect(tema.desbloqueado).toBe(true)
  expect(localStorage.getItem('estudos.temas-secretos')).toBe('1')
  for (const t of [5000, 5100, 5200, 5300]) contarTecla(tecla('G'), t)
  expect(contarTecla(tecla('G'), 5400)).toBe(true)
  expect(tema.desbloqueado).toBe(false)
  expect(localStorage.getItem('estudos.temas-secretos')).toBeNull()
})

test('pausa longa, outra tecla ou atalho com Ctrl zeram a contagem', async () => {
  const { tema, contarTecla } = await import('./tema.svelte')
  for (const t of [0, 100, 200, 300]) contarTecla(tecla('g'), t)
  expect(contarTecla(tecla('g'), 3000)).toBe(false)   // pausa: recomeça do 1
  for (const t of [3100, 3200]) contarTecla(tecla('g'), t)
  contarTecla(tecla('h'), 3300)
  for (const t of [3400, 3500, 3600]) contarTecla(tecla('g'), t)
  expect(contarTecla(tecla('g', { ctrlKey: true }), 3700)).toBe(false)
  expect(tema.desbloqueado).toBe(false)
})

test('tema secreto vale por cima do modo, é relido e só com o segredo liberado', async () => {
  const primeiro = await import('./tema.svelte')
  primeiro.escolherSecreto('plum')   // ainda escondido: nada muda
  expect(primeiro.tema.secreto).toBeNull()
  primeiro.alternarSegredo()
  primeiro.escolherSecreto('low-tide')
  expect(document.documentElement.dataset.tema).toBe('low-tide-claro')
  primeiro.escolherSecreto('shrine')
  expect(document.documentElement.dataset.tema).toBe('shrine-escuro')
  primeiro.escolherSecreto('persimmon')
  expect(document.documentElement.dataset.tema).toBe('persimmon-claro')
  primeiro.escolherSecreto('shrine')
  vi.resetModules()
  const segundo = await import('./tema.svelte')
  expect(segundo.tema.secreto).toBe('shrine')
  expect(segundo.temaEfetivo()).toBe('shrine-escuro')
})

test('escolher claro/escuro/sistema sai do tema secreto; esconder o segredo também', async () => {
  const { tema, alternarSegredo, escolherModo, escolherSecreto, temaEfetivo } = await import('./tema.svelte')
  alternarSegredo()
  escolherSecreto('indigo')
  escolherModo('escuro')
  expect(tema.secreto).toBeNull()
  expect(temaEfetivo()).toBe('editorial-escuro')
  escolherSecreto('harbor')
  alternarSegredo()
  expect(tema.secreto).toBeNull()
  expect(temaEfetivo()).toBe('editorial-escuro')
})

test('tema secreto salvo sem o segredo liberado é ignorado', async () => {
  localStorage.setItem('estudos.tema', JSON.stringify({ modo: 'claro', secreto: 'plum' }))
  const { tema, temaEfetivo } = await import('./tema.svelte')
  expect(tema.secreto).toBeNull()
  expect(temaEfetivo()).toBe('editorial-claro')
})
